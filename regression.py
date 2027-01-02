"""Opt-in operation capture and bounded replay on the active mirrored window."""
import hashlib
import json
import re
import time

import run_extras
import case_lab
import diagnostics
import mirror_mcp
import vision
from tool_catalog import NAV


def integer(value, low, high, label):
    if type(value) is not int or not low <= value <= high:
        raise ValueError(f'{label}: {low}–{high}')
    return value


def prepare(plan):
    if not isinstance(plan, dict) or plan.keys()-{'title','steps','package'}:
        raise ValueError('Expected a package, title and steps')
    diagnostics.package_name(plan.get('package'))
    title = plan.get('title','')
    if not isinstance(title,str) or len(title)>80 or any(not c.isprintable() for c in title):
        raise ValueError('Invalid case title')
    steps = plan.get('steps')
    if not isinstance(steps,list) or not 1<=len(steps)<=100:
        raise ValueError('Expected 1–100 steps')
    checks = []
    for step in steps:
        if not isinstance(step, dict):
            raise ValueError('Invalid step')
        action = step.get('action')
        allowed = {'action','delay_ms','expect'}
        integer(step.get('delay_ms',300),0,10000,'delay_ms')
        if 'target' in step or 'relative' in step:
            # platform_plan validates these separately from pixel coordinates.
            allowed.update(('target','relative','wait_ms','duration_ms'))
        elif action == 'key':
            allowed.add('key')
            if type(step.get('key')) is not int or step['key'] not in NAV['enum']:
                raise ValueError('Navigation keys only')
        elif action in ('tap','swipe'):
            allowed.update(('width','height','x','y','duration_ms'))
            integer(step.get('duration_ms',0),0,3000,'duration_ms')
            for axis, size in [('x','width'),('y','height')]:
                limit = integer(step.get(size),1,65535,size)
                integer(step.get(axis),0,limit-1,axis)
                if action=='swipe':
                    allowed.add('end_'+axis)
                    integer(step.get('end_'+axis),0,limit-1,'end_'+axis)
        else:
            raise ValueError('Only key, tap and swipe are supported')
        if step.keys()-allowed:
            raise ValueError('Unexpected step fields')
        checks.append(vision.prepare(step['expect']) if 'expect' in step else None)
    return checks


def generate(package, records):
    """Convert confirmed control events only. Never infer an action from a partial gesture."""
    steps = []
    down = held = None
    last = None
    for row in records:
        if row['kind'] in ('link','text','adb-shell','python-script','start_app','stop_app','clear_app_data',
                           'install_apk','uninstall_apk','rejected'):
            raise ValueError('Recording contains an unsupported action. Record navigation and gestures only.')
        if row['kind'] not in ('key','touch'):
            continue
        if row['status']!='sent':
            raise ValueError('Incomplete input. Record again.')
        d = row['detail']
        now = row['received_ms']
        if row['kind']=='key':
            action = d.get('action','tap')
            if not down and not held and action=='down':
                held = (d['key'],now)
                continue
            if held and action=='up' and held[0]==d['key'] and now-held[1]<500:
                now,held = held[1],None
            elif down or held or action!='tap':
                raise ValueError('Held or overlapping keys cannot be replayed')
            step = dict(action='key',key=d['key'])
        elif held:
            raise ValueError('Overlapping key and gesture')
        elif 'action' not in d:
            step = {k:d[k] for k in ('x','y','width','height','end_x','end_y','duration_ms') if k in d}
            step['action'] = 'swipe' if 'end_x' in step else 'tap'
        elif d['action']==0 and not down:
            down = (d,now)
            continue
        elif down and d['action'] in (1,2):
            start, began = down
            if any(start[k]!=d[k] for k in ('width','height')):
                raise ValueError('Screen changed during gesture')
            if d['action']==2:
                continue
            step = {k:start[k] for k in ('x','y','width','height')}
            step.update(action='tap',duration_ms=now-began)
            if (start['x'],start['y'])!=(d['x'],d['y']):
                step.update(action='swipe',end_x=d['x'],end_y=d['y'])
            down, now = None, began
        else:
            raise ValueError('Interrupted touch. Record again.')
        if last is not None:
            steps[-1]['delay_ms'] = min(10000,max(0,now-last))
        steps.append(step)
        last = row['finished_ms']
    if down or held:
        raise ValueError('Unfinished input')
    plan = dict(package=package, title=package, steps=steps)
    prepare(plan)
    return plan


def record(app, event, name, args):
    diag = app.diagnostics
    with diag.input_lock, diag.lock:
        scope = (event['session'],event['owner_revision'],app.grants.entries['shell'])
        current = app.capture_case
        if name=='mirror_case_record_start':
            if current and current[0]==scope:
                raise ValueError('Already recording')
            package = diagnostics.package_name(args['package'])
            if type(args.get('semantic',False)) is not bool:
                raise ValueError('Invalid semantic flag')
            app.capture_case = (scope,diag.sequence,package,[] if args.get('semantic') else None)
            return dict(recording=True,package=package)
        if not current or current[0]!=scope:
            raise ValueError('No recording in this session')
        app.capture_case = None
        _, start, package, targets = current
        if diag.records and diag.records[0]['sequence']>start+1:
            raise ValueError('Operation history expired')
        rows = [r for r in diag.records if r['sequence']>start and r['session']==event['session']]
    plan=generate(package,rows)
    if targets is not None:
        if len(targets)!=sum(s['action']!='key' for s in plan['steps']):
            raise ValueError('Interrupted recording. Review operations before repeating.')
        pending=iter(targets)
        plan['steps']=[s if s['action']=='key' else run_extras.recorded(s,next(pending)) for s in plan['steps']]
    return dict(recording=False,plan=plan)


def metadata(profile):
    pkg = profile.package
    lines = profile.read(f'getprop ro.product.model; getprop ro.build.version.sdk; '
                         f'dumpsys package {pkg} | grep -E "versionName=|versionCode=" | head -2')
    code = re.search(r'versionCode=(\d+)',lines)
    name = re.search(r'versionName=([^\n]+)',lines)
    if not code:
        raise ValueError('Cannot identify installed package version')
    return dict(version_code=code[1], version_name=name[1][:100] if name else code[1],
                device=' / '.join(lines.splitlines()[:2])[:120])


def focused(profile):
    output = profile.read('dumpsys window | grep "mCurrentFocus=Window" | head -2')
    windows = output.splitlines()
    if len(windows)!=1 or not re.search(r'\s'+re.escape(profile.package)+r'(?=[/}\s])',windows[0]):
        raise ValueError('Target no longer has exclusive foreground focus')


def execute(profile, options):
    plan, rounds, checks = options
    app, event = profile.app, profile.event
    session = app.session
    state = profile.data['regression']
    deadline = time.monotonic()+600
    version = session.geometry_version
    seen = set()
    rows = profile.data['samples']

    def guard():
        profile.check()
        if profile.stop.is_set():
            raise InterruptedError()
        if time.monotonic()>=deadline:
            raise ValueError('Replay time limit reached')
        if session.geometry_version!=version:
            raise ValueError('Screen geometry changed')

    def sample():
        guard()
        row = profile.sample(rows[-1] if rows else None)
        with profile.lock:
            profile.record(row,seen)
        if (not row['pid'] or row['changed_during_sample'] or row['pid']!=rows[0]['pid']
                or row.get('start_ticks')!=rows[0].get('start_ticks')):
            raise ValueError('Target process missing or changed')
        if any(e['event'] in ('am_anr','am_crash') and e not in rows[0]['recent_events']
               for e in row['recent_events']):
            raise ValueError('Crash or ANR observed')

    if any(checks) or any(s['action']!='key' for s in plan['steps']):
        frame = session.screenshots.read(None,time.monotonic()+4,engine='preview')
        version = frame['geometry_version']
        if any((s['width'],s['height'])!=(frame['width'],frame['height'])
               for s in plan['steps'] if 'width' in s):
            raise ValueError('Recorded frame dimensions do not match')
        with session.frame_lock:
            session.geometry_version = max(session.geometry_version,version)
    sample()
    next_sample = time.monotonic()+2
    for cycle in range(1,rounds+1):
        for index,(step,check) in enumerate(zip(plan['steps'],checks),1):
            with profile.lock:
                state.update(cycle=cycle,step=index)
            with session.frame_lock:
                session.running_cases[profile.id] = dict(title=state['title'] or profile.package,
                    index=(cycle-1)*len(checks)+index,total=rounds*len(checks),state='执行中')
            guard()
            focused(profile)
            guard()
            if step['action']=='key':
                result = mirror_mcp.press_keys(app,session,event,dict(keys=[step['key']]),'regression',guard=guard)
            else:
                if 'relative' in step:
                    coords = case_lab.swipe(step,frame['width'],frame['height'])
                elif 'target' in step:
                    coords = case_lab.resolve(step,lambda t,end: locate(profile,t,end),guard)
                    focused(profile)
                    coords['duration_ms'] = step.get('duration_ms',0)
                else:
                    coords = {k:v for k,v in step.items() if k not in ('action','delay_ms','expect')}
                result = mirror_mcp.gesture(app,session,event,coords,step['action']=='swipe',guard=guard)
            if result.get('isError'):
                raise ValueError('Input interrupted. Check operation history before retrying.')
            sent = diagnostics.epoch_ms()
            with profile.lock:
                state['sent']+=1
                state['last_input_ms']=sent
            if check:
                outcome = vision.wait_step(app,session,check,[version],tree=mirror_mcp.assertion_tree,
                                           min_capture_ms=sent,guard=guard)
                with profile.lock:
                    case_lab.mark(state,cycle,index,outcome['matched'],outcome['elapsed_ms'],sent)
                    state['last_assertion'] = {key:outcome[key] for key in ('matched','attempts','elapsed_ms')}
                if not outcome['matched']:
                    raise ValueError(f'Assertion failed at round {cycle}, step {index}')
            until = time.monotonic()+step.get('delay_ms',300)/1000
            while time.monotonic()<until:
                profile.stop.wait(min(.2,max(0,until-time.monotonic())))
                guard()
            if time.monotonic()>=next_sample:
                sample()
                next_sample = time.monotonic()+2
        guard()
        focused(profile)
        with profile.lock:
            state['completed_rounds']=cycle
    sample()
    if metadata(profile)!=profile.data['build']:
        raise ValueError('Installed version changed during replay')


def configure(profile,args):
    if args.get('confirm') is not True:
        raise ValueError('Review the plan and set confirm=true')
    plan = case_lab.platform_plan(args['plan'], 'android')
    checks = prepare(plan)
    rounds = integer(args.get('rounds',1),1,1000,'rounds')
    signature = json.dumps([plan['steps'],rounds],sort_keys=True,allow_nan=False)
    profile.data['regression'] = dict(case_id=hashlib.sha256(signature.encode()).hexdigest(),
        title=plan.get('title',''), rounds=rounds, steps=len(checks), assertions=sum(map(bool,checks)),
        completed_rounds=0, sent=0, checkpoint_keys=case_lab.checkpoint_keys(args["plan"]))
    return plan,rounds,checks


def locate(profile, target, deadline):
    session = profile.app.session
    if not {'id','role','parent'}.intersection(target):
        frame = session.ocr.read(None,deadline,engine='auto')
        hits = [r for r in frame['lines'] if r['text'].strip()==target['text']
                and case_lab.in_region(target,r['box'],frame['width'],frame['height'])]
        if len(hits)==1 and hits[0]['score'] < .6:
            return None
        point = case_lab.unique_box([r['box'] for r in hits],frame['width'],frame['height'])
        if point:
            proof = session.ocr.read(hits[0]['box'],deadline,engine='guard',
                external=dict(frame=frame['frame'],version=frame['geometry_version']))
            if not proof.get('unchanged'):
                return None
        return point

    nodes = mirror_mcp.read_ui_state(session,'','uiautomator',deadline=deadline)
    frame = session.screenshots.read(None,deadline,engine='preview')
    width,height = frame['width'],frame['height']
    sizes = re.findall(r'(\d+)x(\d+)', profile.read('wm size'))
    if not sizes:
        raise ValueError('Unknown display geometry')
    w,h = map(int,sizes[-1])
    if (w>h)!=(width>height):
        w,h = h,w
    if abs(w/h-width/height) > .01:
        raise ValueError('Unexpected display geometry')
    boxes = []
    for node in nodes:
        if node['package']!=profile.package or node['enabled']!='true':
            continue
        if node['clickable']!='true' or node['password']=='true':
            continue
        if 'parent' in target and node['parent']!=target['parent']:
            continue
        if 'role' in target and node['class']!=target['role']:
            continue
        if 'id' in target:
            if node['resource-id']!=target['id']:
                continue
        elif node['text']!=target['text']:
            continue
        x,y,r,b = map(int,re.findall(r'-?\d+',node['bounds']))
        box = [round(x*width/w),round(y*height/h),round((r-x)*width/w),round((b-y)*height/h)]
        if case_lab.in_region(target,box,width,height):
            boxes.append(box)
    return case_lab.unique_box(boxes,width,height)


def capture_target(app, session, event, point):
    scope,_,package,targets=app.capture_case
    if targets is None or scope!=(event['session'],event['owner_revision'],app.grants.entries.get('shell')):
        return
    if len(targets)>=100:
        raise ValueError('Stop recording after 100 gestures')
    app.grants.require('shell')
    def foreground():
        out=session.adb('shell','dumpsys window | grep mCurrentFocus=Window',timeout=3).stdout.decode()
        if not re.search(r'\s'+re.escape(package)+r'(?=[/} ])',out):
            raise ValueError('Wrong foreground while recording')
    foreground()
    nodes=mirror_mcp.read_ui_state(session,'','uiautomator',deadline=time.monotonic()+6)
    size=session.adb('shell','wm size',timeout=2).stdout.decode()
    w,h=map(int,re.findall(r'(\d+)x(\d+)',size)[-1])
    if (w>h)!=(point['width']>point['height']):
        w,h=h,w
    if abs(w/h-point['width']/point['height'])>.01:
        raise ValueError('Recording geometry changed')
    buttons=[]
    for n in nodes:
        if (n['package']==package and n['class']=='android.widget.Button' and n['enabled']=='true'
            and n['clickable']=='true' and n['password']!='true'):
            left,top,right,bottom=map(int,re.findall(r'-?\d+',n['bounds']))
            buttons.append(dict(box=(left,top,right-left,bottom-top),id=n['resource-id'],text=n['text']))
    foreground()
    app.grants.require('shell')
    targets.append(run_extras.button_at(buttons,point['x']*w/point['width'],point['y']*h/point['height']))
