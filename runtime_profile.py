"""One bounded diagnostics run per window. Device access always uses the existing Shell grant."""
import re
import copy
import csv
import io
import json
import os
from pathlib import Path
import secrets
import shutil
import subprocess
import tempfile
import threading
import time

import run_extras
import comparison
import regression
import diagnostics
import parallel
import profile_report
import runtime_metrics


def scheduling(path, package, stable_pid=None):
    # No queries or executable paths are accepted from a tool caller.
    processor = os.environ.get('MIRROR_TRACE_PROCESSOR') or shutil.which('trace_processor_shell')
    if not processor:
        return {'analysis': 'trace_processor_shell unavailable'}
    match = f"process.name='{diagnostics.package_name(package)}'"
    if type(stable_pid) is int and stable_pid > 0:
        match += f" OR (process.name IS NULL AND pid={stable_pid})"
    sql = f"""SELECT pid, state, count(*) AS spans, round(sum(dur)/1e6,3) AS total_ms,
              round(max(dur)/1e6,3) AS longest_ms
              FROM thread_state JOIN thread USING(utid) JOIN process USING(upid)
              WHERE ({match}) AND tid=pid AND dur>0
              GROUP BY pid, state ORDER BY pid, total_ms DESC LIMIT 64"""
    result = subprocess.run([processor, '-Q', sql, str(path)], capture_output=True, text=True, timeout=15, check=True)
    rows = [dict(pid=int(r['pid']), state=r['state'], spans=int(r['spans']),
                 total_ms=float(r['total_ms']), longest_ms=float(r['longest_ms']))
            for r in csv.DictReader(io.StringIO(result.stdout))]
    return {'analysis': 'ok' if rows else 'no main thread data', 'main_thread': rows}


class Profile:
    def __init__(self, app, event, package):
        self.app = app
        self.event = event
        self.session = app.session
        self.package = diagnostics.package_name(package)
        self.extras={}
        self.record_path=None
        self.grant = app.grants.entries.get('shell')
        self.id = secrets.token_hex(8)
        self.stop = threading.Event()
        self.lock = threading.Lock()
        self.started = diagnostics.epoch_ms()
        self.data = dict(run_id=self.id, package=self.package, started_ms=self.started,
                         state='running', samples=[], incidents=[], trace={}, operations=[])

    def check(self):
        app = self.app
        with app.diagnostics.input_lock:
            app.diagnostics.require_owner(self.event)
            session = app.session
            if (app.closing or not session or session.closed or session.id != self.event['session']
                    or session.serial != self.event['serial'] or app.diagnostics.owner['mode'] != 'test'):
                raise PermissionError('Profile session changed')
            for key,entry in self.extras.items():
                app.grants.require(key)
                if app.grants.entries.get(key)!=entry:
                    raise PermissionError('Regression authorization changed')
            app.grants.require('shell')
            if self.grant != app.grants.entries.get('shell'):
                raise PermissionError('Shell grant changed')

    def capture(self, cmd, output, timeout):
        self.check()
        if self.stop.is_set():
            raise InterruptedError()
        argv = [self.app.adb, '-s', self.event['serial'], 'shell', '-T', cmd]
        deadline = time.monotonic() + timeout
        with self.app.start_device_command(self.event, argv, capability='shell',
                                           stdout=output, stderr=subprocess.DEVNULL) as proc:
            try:
                while proc.poll() is None:
                    self.check()
                    parallel.checkpoint()
                    if self.stop.wait(.1):
                        raise InterruptedError()
                    if time.monotonic() >= deadline:
                        raise ValueError('ADB capture timeout')
                if proc.returncode:
                    raise ValueError('ADB capture failed')
                self.check()
            finally:
                if proc.poll() is None:
                    proc.kill()

    def read(self, command):
        with tempfile.TemporaryFile() as output:
            self.capture(command,output,6)
            output.seek(0)
            return output.read(8192).decode('utf-8','replace')

    def sample(self, previous=None):
        with tempfile.TemporaryFile() as output:
            self.capture(runtime_metrics.commands(self.package), output, 10)
            output.seek(0)
            return runtime_metrics.parse(output.read(512*1024).decode('utf-8','replace'), self.package, previous)

    def process_identity(self):
        with tempfile.TemporaryFile() as output:
            self.capture(f'p=$(pidof {self.package} | cut -d" " -f1); if [ -n "$p" ]; then cat /proc/$p/stat; fi', output, 4)
            output.seek(0)
            stat = output.read(4096).decode('utf-8','replace')
        fields = stat.rsplit(')',1)[-1].split()
        if len(fields)>=20 and stat.split()[0].isdigit() and fields[19].isdigit():
            return int(stat.split()[0]), int(fields[19])
        return None

    def trace(self, folder, seconds):
        path = folder / 'system.pftrace'
        result = dict(requested_s=seconds, started_ms=diagnostics.epoch_ms())
        try:
            before = self.process_identity()
            result['started_ms'] = diagnostics.epoch_ms()
            with path.open('xb') as stream:
                self.capture(f'perfetto -o - -t {seconds}s -b 32mb sched gfx view am wm', stream, seconds+10)
            if path.stat().st_size < 16:
                raise ValueError('empty trace')
            result.update(file=path.name, bytes=path.stat().st_size, finished_ms=diagnostics.epoch_ms())
            self.check()
            stable_pid = before[0] if before and before == self.process_identity() else None
            result.update(scheduling(path, self.package, stable_pid))
        except (OSError, ValueError, KeyError, subprocess.SubprocessError) as exc:
            if 'file' not in result:
                path.unlink(missing_ok=True)
            result['analysis'] = 'failed: ' + type(exc).__name__
        with self.lock:
            self.data['trace'] = result

    def record(self, row, seen):
        rows = self.data['samples']
        problems = []
        for event in row['recent_events']:
            key = (event['device_epoch'], event['event'])
            if rows and key not in seen:
                problems.append(event['event'])
            seen.add(key)
        if row['changed_during_sample']:
            problems.append('process changed during sample')
        elif rows and rows[-1]['pid'] and rows[-1]['pid'] != row['pid']:
            problems.append('process changed' if row['pid'] else 'process missing')
        if rows and row['pid'] and rows[-1]['pid']==row['pid'] and row.get('start_ticks') is not None:
            if rows[-1].get('start_ticks',row['start_ticks']) != row['start_ticks']:
                problems.append('process restarted')
        if row.get('jank_delta',0) > 0:
            problems.append('jank')
        rows.append(row)
        if problems:
            self.data['incidents'].append(dict(sample=len(rows), at_ms=row['at_ms'], reasons=problems))

    def recent_frames(self):
        # Metadata only. Do not switch history on or pull screenshots into the report.
        try:
            self.check()
            lane = self.session.snapshots.lanes['timeline']
            history = lane.read(None,time.monotonic()+1,external={'limit':5})['timeline']
            self.check()
            if not history.get('enabled'):
                return dict(reason='not enabled')
            return dict(capture_ids=[item['capture_id'] for item in history['captures']])
        except (AttributeError, KeyError, OSError, ValueError, RuntimeError):
            return dict(reason='unavailable')

    def snapshot(self, compact=False):
        self.check()
        with self.lock:
            rows = self.data['samples']
            result = copy.deepcopy({k:v for k,v in self.data.items() if k!='samples'})
            if compact:
                result.update(count=len(rows),latest=rows[-1] if rows else None)
            else:
                result['samples'] = list(rows)
            result['summary'] = profile_report.summary(rows)
        return result

    def monitor(self, seconds, interval):
        deadline = time.monotonic() + seconds
        previous, seen = None, set()
        interval = min(interval,seconds/2)
        for _ in range(121):
            start = time.monotonic()
            if previous and start>=deadline:
                break
            row = self.sample(previous)
            with self.lock:
                self.record(row, seen)
            previous = row
            if time.monotonic() >= deadline:
                break
            next_sample = min(deadline,start+interval)
            while time.monotonic() < next_sample:
                if self.stop.wait(min(.25, max(0, next_sample-time.monotonic()))):
                    raise InterruptedError()
                self.check()

    def run(self, seconds, interval, trace_seconds, archive, audit, options=None, reference=None):
        trace = folder = None
        state = 'failed'
        try:
            self.check()
            if archive:
                folder = Path.home() / 'MirrorCopilotReports' / self.id
                folder.mkdir(mode=0o700, parents=True)
                with self.lock:
                    self.data['archive'] = str(folder)
            if trace_seconds:
                trace = threading.Thread(target=self.trace, args=(folder, trace_seconds), daemon=True)
                trace.start()
            if options:
                build = regression.metadata(self)
                if reference and reference['build']['device']!=build['device']:
                    raise ValueError('Device model or Android SDK differs from the baseline')
                with self.lock:
                    self.data['build'] = build
                regression.focused(self)
                if 'record' in self.extras:
                    with self.app.diagnostics.input_lock:
                        self.check()
                        self.record_path=self.session.recorder.start('regression')['path']
                def run_once():
                    details=self.data['regression']
                    details.pop('checkpoint_round',None)
                    details.pop('checkpoints',None)
                    regression.execute(self,options)
                if 'matrix' in self.extras:
                    read,apply=display_settings(self)
                    run_extras.matrix(self.data,read,apply,self.check,run_once)
                else:
                    run_once()
            else:
                self.monitor(seconds,interval)
            self.check()
            state = 'completed'
        except InterruptedError:
            state = 'stopped'
        except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as exc:
            if options and self.data['regression']['sent'] and not self.stop.is_set():
                try:
                    row = self.sample(self.data['samples'][-1])
                    with self.lock:
                        seen={(e['device_epoch'],e['event']) for s in self.data['samples'] for e in s['recent_events']}
                        self.record(row,seen)
                except (OSError,ValueError,subprocess.SubprocessError):
                    pass
            if options:
                self.data['timeline'] = self.recent_frames()
            self.stop.set()
            state = 'failed'
            with self.lock:
                self.data['error'] = str(exc)[:180]
        finally:
            if options:
                with self.session.frame_lock:
                    self.session.running_cases.pop(self.id,None)
            if self.record_path:
                try:
                    rec=self.session.recorder
                    with rec.lock:
                        status=rec.status()
                        if not status['active'] or status['path']!=self.record_path:
                            raise ValueError('Video stopped or interrupted')
                        result=rec.stop()
                    if not result['frames'] or result['error']:
                        raise ValueError(result['error'] or 'Missing keyframe')
                    report=copy.deepcopy(self.data)
                    report['state']=state
                    report['regression']['verdict']='passed' if state=='completed' else state
                    self.data['evidence_zip']=run_extras.bundle(report,self.record_path,self.check)
                except (OSError,ValueError,RuntimeError) as exc:
                    self.data['evidence_error']=str(exc)
                    state='failed'
            self.session = None
            if trace:
                trace.join()
            if self.stop.is_set() and state == 'completed':
                state = 'stopped'
            diag = self.app.diagnostics
            with diag.lock:
                operations = [{k:r[k] for k in ('id','kind','received_ms','status')}
                              for r in diag.records if r['session']==self.event['session']
                              and r['received_ms']>=self.started and r is not audit][-100:]
            with self.lock:
                self.data.update(state=state, finished_ms=diagnostics.epoch_ms(), operations=operations)
                if options:
                    comparison.finish(self.data,reference)
                if folder and (state=='completed' or (options and state=='failed')):
                    try:
                        self.check()
                        report = dict(self.data, summary=profile_report.summary(self.data['samples']))
                        (folder/'report.json').write_text(json.dumps(report, indent=2), encoding='utf-8')
                        (folder/'report.html').write_text(profile_report.render(report), encoding='utf-8')
                    except OSError as exc:
                        self.data['archive_error'] = str(exc)[:180]
            diag.finish(audit, state, 'Runtime profile', enqueue=False)


def call(app, event, name, args):
    diag = app.diagnostics
    with diag.input_lock:
        diag.require_owner(event)
        app.grants.require('shell')
        profile = app.profile
        if name in ('mirror_case_record_start','mirror_case_record_stop'):
            parallel.allow_input(app)
            return regression.record(app,event,name,args)
        if name=='mirror_regression_compare':
            return comparison.series(args['baselines'])
        if name in ('mirror_runtime','mirror_profile_start','mirror_regression_start'):
            if profile and profile.data['state'] == 'running':
                raise ValueError('A profile is already running in this window')
            if name=='mirror_regression_start':
                if not isinstance(args['plan'],dict) or type(args.get('archive',False)) is not bool:
                    raise ValueError('Invalid plan or archive flag')
                if app.capture_case and app.capture_case[0]==(event['session'],event['owner_revision'],app.grants.entries['shell']):
                    raise ValueError('Stop recording before replay')
                import case_lab
                package = case_lab.platform_plan(args['plan'], 'android')['package']
                profile = Profile(app,event,package)
                profile.check()
                options = regression.configure(profile,args)
                for flag,key in [('matrix','matrix'),('video','record')]:
                    if type(args.get(flag,False)) is not bool:
                        raise ValueError('Expected boolean flags')
                    if args.get(flag):
                        app.grants.require(key)
                        profile.extras[key]=app.grants.entries[key]
                if args.get('matrix') and (options[1]!=1 or 'baseline' in args or
                    any('target' not in step and 'relative' not in step for step in options[0]['steps'])):
                    raise ValueError('Matrix expects a single portable round without baseline')
                reference = comparison.validate(args['baseline']) if 'baseline' in args else None
                if reference and (reference['case_id']!=profile.data['regression']['case_id'] or reference['package']!=profile.package):
                    raise ValueError('Baseline does not match the case')
                audit = diag.begin(event,event['serial'],'regression',dict(rounds=options[1]))
                app.profile = profile
                threading.Thread(target=profile.run,args=(0,0,0,args.get('archive',False),audit,options,reference),daemon=True).start()
                return dict(run_id=profile.id,state='running')
            profile = Profile(app, event, args['package'])
            profile.check()
            if name == 'mirror_profile_start':
                seconds, interval = args.get('seconds', 15), args.get('interval_s', 2)
                trace, archive = args.get('trace_seconds', 0), args.get('archive', False)
                if (any(type(n) is not int for n in (seconds,interval,trace)) or type(archive) is not bool
                        or not 2 <= seconds <= 120 or not 1 <= interval <= 10 or not 0 <= trace <= min(seconds,15)):
                    raise ValueError('Invalid sampling interval, duration or trace options')
                if trace and not archive:
                    raise ValueError('Perfetto requires archive=true')
                audit = diag.begin(event, event['serial'], 'profile', dict(seconds=seconds, trace_seconds=trace))
                app.profile = profile
                threading.Thread(target=profile.run, args=(seconds,interval,trace,archive,audit), daemon=True).start()
                return dict(run_id=profile.id, state='running')
        elif not profile or profile.id != args['run_id']:
            raise ValueError('Unknown profile in this window')
        profile.check()
        if name == 'mirror_profile_stop':
            profile.stop.set()
    if name == 'mirror_runtime':
        audit = diag.begin(event, event['serial'], 'runtime', {})
        try:
            value = profile.sample()
        except (OSError, ValueError, subprocess.SubprocessError):
            diag.finish(audit, 'failed', 'Runtime snapshot', enqueue=False)
            raise
        diag.finish(audit, 'completed', 'Runtime snapshot', enqueue=False)
        return value
    result = profile.snapshot(compact=name!='mirror_profile_report')
    if name == 'mirror_profile_report':
        if result['state']=='running':
            raise ValueError('Profile still running')
        fmt = args.get('format','json')
        if fmt not in ('html','json'):
            raise ValueError('Expected html or json')
        return {'html':profile_report.render(result)} if fmt=='html' else result
    return result


def display_settings(profile):
    """Use only the bound transport for restoration, even after cancellation."""
    session = profile.session

    def shell(command):
        return session.adb('shell', command, timeout=5).stdout.decode().strip()

    def read():
        mode = shell('cmd uimode night').split()[-1]
        size = shell('settings get system font_scale')
        if mode not in ('yes','no','auto') or (size!='null' and not re.fullmatch(r'\d+(?:\.\d+)?',size)):
            raise ValueError('Cannot restore this display configuration')
        return mode,size

    locked = "mNightModeLocked=true" in shell("dumpsys uimode")
    original = read()
    def apply(preset):
        restoring = isinstance(preset,tuple)
        mode,size = preset if restoring else {'light-default':('no','1.0'),'dark-large':('yes','1.25')}[preset]
        commands = ['cmd uimode night '+mode, 'settings delete system font_scale' if size=='null'
                    else 'settings put system font_scale '+size]
        if locked:
            mode=original[0]
            commands=commands[1:]
        for command in commands:
            if not restoring:
                profile.check()
                if profile.stop.is_set():
                    raise InterruptedError()
            shell(command)
        for _ in range(8):
            if read()==(mode,size):
                return dict(actual_night=mode,font_scale=size,theme_locked=locked,
                            preset=('system-'+('default' if size=='1.0' else 'large')) if locked else preset)
            time.sleep(.2)
        raise ValueError('Device rejected requested display configuration')

    return read,apply
