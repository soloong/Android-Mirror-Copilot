"""Opt-in device inspection; ownership and audit stay on the host computer."""
import copy
from datetime import datetime
from collections import deque
import hashlib
from pathlib import Path
import queue
import re
import secrets
import shlex
import struct
import subprocess
import tempfile
import threading
import time
import zipfile


def epoch_ms():
    return time.time_ns() // 1000000


def package_name(value):
    if not isinstance(value, str) or len(value)>255 or not re.fullmatch(r'[A-Za-z_][A-Za-z0-9_]*(\.[A-Za-z_][A-Za-z0-9_]*)+', value):
        raise ValueError('请输入有效的包名')
    return value


def dex_build_fields(data, package):
    """Read named static strings from the app's BuildConfig class."""
    if not data.startswith(b'dex\n') or len(data) < 112:
        return {}
    descriptor='L'+package_name(package).replace('.','/')+'/BuildConfig;'
    if descriptor.encode() not in data: return {}
    def u32(offset): return struct.unpack_from('<I', data, offset)[0]
    def leb(offset):
        value = 0
        for shift in range(0, 35, 7):
            byte = data[offset]; offset += 1; value |= (byte & 127) << shift
            if byte < 128: return value, offset
        raise ValueError('invalid DEX LEB128')
    string_count, string_off = u32(56), u32(60)
    type_count, type_off = u32(64), u32(68)
    field_count, field_off = u32(80), u32(84)
    class_count, class_off = u32(96), u32(100)
    def string(index):
        if index >= string_count: raise ValueError('invalid DEX string index')
        _, offset = leb(u32(string_off + index * 4))
        end = data.index(b'\0', offset, offset+4096)
        return data[offset:end].decode('utf-8', 'replace')
    def encoded(offset, depth=0):
        if depth > 16: raise ValueError('nested DEX value')
        header = data[offset]; offset += 1; kind, arg = header & 31, header >> 5
        if kind in (30, 31): return None, offset
        if kind == 28:
            count, offset = leb(offset)
            for _ in range(count): _, offset = encoded(offset, depth + 1)
            return None, offset
        if kind == 29:
            _, offset = leb(offset); count, offset = leb(offset)
            for _ in range(count):
                _, offset = leb(offset); _, offset = encoded(offset, depth + 1)
            return None, offset
        value = int.from_bytes(data[offset:offset + arg + 1], 'little')
        offset += arg + 1
        return string(value) if kind == 23 else None, offset
    for index in range(class_count):
        offset = class_off + index * 32; type_index = u32(offset)
        if type_index >= type_count: raise ValueError('invalid DEX type index')
        if string(u32(type_off + type_index * 4)) != descriptor: continue
        class_data, values = u32(offset + 24), u32(offset + 28)
        if not class_data or not values: continue
        count, cursor = leb(class_data)
        for _ in range(3): _, cursor = leb(cursor)
        fields = []; field_index = 0
        for _ in range(count):
            delta, cursor = leb(cursor); _, cursor = leb(cursor); field_index += delta
            if field_index >= field_count: raise ValueError('invalid DEX field index')
            fields.append(string(u32(field_off + field_index * 8 + 4)))
        value_count, cursor = leb(values)
        result = {}
        for name in fields[:value_count]:
            value, cursor = encoded(cursor)
            if name == 'GIT_COMMIT' and isinstance(value, str) and re.fullmatch(r'[0-9a-fA-F]{7,64}', value):
                result['commit'] = value
            elif name == 'BUILD_DATETIME' and isinstance(value, str) and is_build_time(value):
                result['build_time'] = value
        return result
    return {}


def is_build_time(value):
    if not re.fullmatch(r'[0-9]{4}_[0-9]{2}_[0-9]{2} [0-9]{2}:[0-9]{2}:[0-9]{2}', value):
        return False
    try:
        datetime.strptime(value, '%Y_%m_%d %H:%M:%S')
    except ValueError:
        return False
    return True


def dex_build_time_candidates(data):
    # Gradle's 19-character timestamp can survive as an inlined DEX string.
    values = re.finditer(rb'\x13([0-9]{4}_[0-9]{2}_[0-9]{2} [0-9]{2}:[0-9]{2}:[0-9]{2})\x00', data)
    result=set()
    for match in values:
        value=match.group(1).decode('ascii')
        if is_build_time(value):
            result.add(value)
            if len(result)>1: break
    return result


class Diagnostics:
    def __init__(self, app):
        self.app = app
        self.lock = threading.RLock()
        self.input_lock = threading.RLock()
        self.records = deque(maxlen=1500)
        self.sequence = self.revision = 0
        self.prefix = secrets.token_hex(3)
        self.owner = dict(mode='user', client_id=None, revision=0)
        self.sync_log = False
        self.log_serial = None
        self.sync_generation = 0
        self.markers = queue.Queue(maxsize=300)
        self.shutdown = threading.Event()
        self.info_cache = {}
        threading.Thread(target=self._marker_worker, daemon=True).start()

    def adb(self, serial, *args, timeout=12, **kwargs):
        return subprocess.run([self.app.adb, '-s', serial, *args], capture_output=True,
                              check=True, timeout=timeout, **kwargs)

    def require_owner(self, event, readonly=False):
        owner = self.owner
        if event.get('client_id') != owner['client_id'] or event.get('owner_revision') != owner['revision'] or not owner['client_id']:
            raise PermissionError('控制权已变化，请先明确接管；旧操作已拒绝')
        if owner['mode'] == 'readonly' and not readonly:
            raise PermissionError('当前为观看模式，请先接管为手动操作或自动测试')

    def ownership(self, event):
        client = event.get('client_id')
        mode = event.get('mode')
        if not isinstance(client, str) or not re.fullmatch(r'[A-Za-z0-9_-]{8,80}', client) or mode not in ('user', 'test', 'readonly'):
            raise ValueError('无效控制权请求')
        with self.input_lock:
            if event.get('owner_revision') != self.owner['revision']:
                raise PermissionError('控制权已变化，请等待状态刷新后重试')
            if self.owner['client_id'] not in (None, client) and not event.get('takeover'):
                raise PermissionError('已有其他窗口控制，需要明确点击接管')
            session = self.app.session
            before = self.owner.copy()
            stopped = False
            if session and not session.closed:
                session.release_inputs()
                session.recorder.stop()
                if before['client_id'] not in (None, client):
                    session.close()
                    self.app.last_stream = session.telemetry()
                    with self.app.window_lock,self.app.lock:
                        if self.app.session is session:
                            self.app.session = None
                            self.app.release_selection()
                    stopped = True
            self.stop_sync()
            self.app.grants.entries.clear()
            self.owner = dict(mode=mode, client_id=client, revision=before['revision'] + 1)
            record = self.begin(event, session.serial if session else None, 'ownership', dict(before=before, after=self.owner.copy()))
            self.finish(record, 'changed', '控制权已切换；仅约束应用和 API，不能阻止实体触屏或遥控器')
            return {**self.owner, 'stream_stopped': stopped}

    def begin(self, event, serial, kind, detail):
        with self.lock:
            self.sequence += 1
            self.revision += 1
            if kind=='link':
                detail={k:detail[k] for k in ('source','package') if isinstance(detail.get(k),str) and len(detail[k])<=255}
            record = dict(id=f'WM-{self.prefix}-{self.sequence:06d}', sequence=self.sequence, serial=serial,
                          session=event.get('session'), kind=kind, detail=copy.deepcopy(detail), client_id=event.get('client_id'),
                          mode=self.owner['mode'], client_sent_ms=event.get('client_sent_ms'),
                          client_enqueued_ms=event.get('client_enqueued_ms'), received_ms=epoch_ms(),
                          started=time.monotonic(), status='pending', result='', marker='off')
            self.records.append(record)
            return record

    def finish(self, record, status, result, enqueue=True):
        with self.lock:
            self.revision += 1
            if record['kind']=='link':
                result='ADB 已返回' if status=='adb_returned' else '外链未成功执行'
            record.update(status=status, result=str(result)[:1200], finished_ms=epoch_ms(),
                          duration_ms=round((time.monotonic() - record['started']) * 1000, 1))
            if enqueue and self.sync_log and record['serial'] == self.log_serial:
                record['marker'] = 'queued'
                try: self.markers.put_nowait((self.sync_generation, record))
                except queue.Full: record['marker'] = 'dropped: marker queue full'
            return self.public_record(record)

    @staticmethod
    def public_record(record):
        return {k: copy.deepcopy(v) for k, v in record.items() if k != 'started'}

    def snapshot(self, limit=100, since=None):
        with self.lock:
            session = self.app.session
            return dict(server_time_ms=epoch_ms(), owner=self.owner.copy(), sync_log=self.sync_log,
                        log_serial=self.log_serial,
                        stream=session.telemetry() if session else getattr(self.app, 'last_stream', None),
                        revision=self.revision,
                        operations=[] if since==str(self.revision) else
                            [self.public_record(r) for r in list(self.records)[-limit:]])

    def completed_input(self, session, operation):
        with self.lock:
            for row in reversed(self.records):
                if row['id'] == operation:
                    if (row['session'] == session.id and row['serial'] == session.serial
                            and row['status'] == 'sent' and row['kind'] in ('key', 'touch')):
                        return row['finished_ms']
                    break
        raise ValueError('请提供当前会话内已发送的按键或触控操作编号')

    def stop_sync(self):
        with self.lock:
            self.sync_generation += 1
            self.sync_log, self.log_serial = False, None

    def configure(self, event):
        serial = self.validate_serial(event.get('serial'))
        enabled = event.get('enabled')
        if not isinstance(enabled, bool): raise ValueError('enabled 必须是布尔值')
        with self.input_lock:
            self.require_owner(event)
            if event.get('session') and (not self.app.session or self.app.session.closed
                    or event['session'] != self.app.session.id):
                raise ValueError('投屏会话已变化')
            with self.lock:
                self.sync_generation += 1
                self.sync_log, self.log_serial = enabled, serial if enabled else None
        return dict(sync_log=self.sync_log, log_serial=self.log_serial)

    def validate_serial(self, serial):
        self.app.check_device(serial)
        session = self.app.session
        if session and not session.closed:
            if serial != session.serial:
                raise ValueError('采集目标必须是当前投屏设备')
            if session.control is not None:
                return serial
        if serial not in [d['serial'] for d in self.app.devices() if d['state'] == 'device']:
            raise ValueError('设备未连接或未授权')
        return serial

    def _write_markers(self, serial, records):
        # Original operation times stay in the payload; logcat's write time may be later.
        lines = [f"{r['id']} host_ms={r['received_ms']} kind={r['kind']} result={r['status']}" + (' note=' + str(r['detail'].get('label', '')).replace('\n', ' ')[:120] if r['kind'] == 'mark' else '') for r in records]
        try:
            self.adb(serial, 'shell', 'log -p i -t WebMirror ' + shlex.quote('\n'.join(lines)), timeout=5)
            status = 'written'
        except (OSError, subprocess.SubprocessError) as exc: status = 'failed: ' + str(exc)[:200]
        with self.lock:
            self.revision += 1
            for record in records: record['marker'] = status
        return status

    def _marker_worker(self):
        while not self.shutdown.is_set():
            try: first = self.markers.get(timeout=.5)
            except queue.Empty: continue
            if self.shutdown.wait(1): break
            batch = [first]
            while len(batch) < 20:
                try: batch.append(self.markers.get_nowait())
                except queue.Empty: break
            selected = []
            with self.lock:
                for generation, record in batch:
                    if self.sync_log and generation == self.sync_generation and record['serial'] == self.log_serial:
                        selected.append(record)
                    else:
                        self.revision += 1
                        record['marker'] = 'cancelled'
            if selected: self._write_markers(selected[0]['serial'], selected)

    def marker(self, event):
        serial = self.validate_serial(event.get('serial'))
        label = event.get('label', '人工标记')
        if not isinstance(label, str) or len(label) > 200: raise ValueError('标记须为 200 字以内')
        with self.input_lock:
            self.require_owner(event)
            record = self.begin(event, serial, 'mark', dict(label=label))
            self.finish(record, 'marked', label, enqueue=False)
        status = self._write_markers(serial, [record])
        return dict(operation=self.public_record(record), marker=status)

    def read_marks(self, event):
        serial = self.validate_serial(event.get('serial'))
        result = self.adb(serial, 'shell', "logcat -d -v threadtime -t 200 WebMirror:I '*:S'", timeout=10)
        return dict(output=result.stdout.decode('utf-8', 'replace')[-65536:])

    def remember(self,key,scope,info):
        with self.lock:
            if key not in self.info_cache and len(self.info_cache)>=32:
                del self.info_cache[next(iter(self.info_cache))]
            self.info_cache[key]=(scope,info)

    def inspect(self, event):
        serial = self.validate_serial(event.get('serial'))
        package = package_name(event.get('package')) if event.get('package') not in ('',None) else None
        key = (serial, package)
        session = self.app.session
        scope = session.id if session and not session.closed else None
        cached_scope, cached = self.info_cache.get(key, (None, None))
        if not event.get('refresh') and cached and cached_scope == scope:
            return copy.deepcopy(cached)
        props = self.adb(serial, 'shell', 'getprop').stdout.decode('utf-8', 'replace')
        all_props = dict(re.findall(r'^\[([^\]]+)\]: \[(.*)\]$', props, re.MULTILINE))
        text = self.adb(serial, 'shell', 'dumpsys package ' + shlex.quote(package)).stdout.decode('utf-8', 'replace') if package else ''
        def find(pattern):
            match = re.search(pattern, text)
            return match.group(1).strip() if match else None
        code_path = find(r'\bcodePath=([^\r\n]+)')
        info = dict(serial=serial, package=package, sampled_ms=epoch_ms(),
                    model=all_props.get('ro.product.model'), manufacturer=all_props.get('ro.product.manufacturer'),
                    android=all_props.get('ro.build.version.release'), sdk=all_props.get('ro.build.version.sdk'),
                    version_name=find(r'\bversionName=([^\r\n]+)'), version_code=find(r'\bversionCode=(\d+)'),
                    first_install=find(r'\bfirstInstallTime=([^\r\n]+)'), last_update=find(r'\blastUpdateTime=([^\r\n]+)'),
                    code_path=code_path, installed=bool(code_path), channel=None, commit=None, build_time=None, build_time_candidate=None,
                    build_source='尚未深度读取 APK，渠道、构建时间和 commit 未知')
        self.remember(key,scope,info)
        return copy.deepcopy(info)

    def inspect_apk(self, event):
        serial, package = event.get('serial'), package_name(event.get('package'))
        session = self.app.session
        scope = session.id if session and not session.closed else None
        key = (serial, package)
        cached_scope, cached = self.info_cache.get(key, (None, None)) if isinstance(serial, str) else (None, None)
        info = self.inspect({**event, 'refresh': True})
        # Recheck installation metadata before reusing expensive APK analysis.
        identity = ('last_update', 'code_path', 'version_code', 'version_name')
        if (not event.get('refresh') and scope and scope == cached_scope and cached and cached.get('apk_sha256')
                and all(info.get(k) and info[k] == cached.get(k) for k in identity)):
            self.remember(key,scope,cached)
            return dict(copy.deepcopy(cached), cached=True)
        paths = self.adb(serial, 'shell', 'pm path ' + shlex.quote(package)).stdout.decode('utf-8', 'replace')
        apks = [line[8:].strip() for line in paths.splitlines() if line.startswith('package:')]
        if not apks: raise ValueError('无法读取已安装 APK 路径')
        remote = next((p for p in apks if p.endswith('/base.apk')), apks[0])
        if not remote.startswith('/') or '\n' in remote: raise ValueError('无效 APK 路径')
        with tempfile.TemporaryDirectory(prefix='webmirror-apk-') as directory:
            apk = Path(directory) / 'base.apk'
            self.adb(serial, 'pull', remote, str(apk), timeout=120)
            digest = hashlib.sha256()
            with apk.open('rb') as source:
                for chunk in iter(lambda: source.read(1024 * 1024), b''):
                    digest.update(chunk)
            info['apk_sha256'] = digest.hexdigest()
            warnings = []
            with zipfile.ZipFile(apk) as archive:
                if 'assets/channel.ini' in archive.namelist() and archive.getinfo('assets/channel.ini').file_size<=65536:
                    channel = re.search(r'^\s*CHANNEL\s*=\s*(.*?)\s*$', archive.read('assets/channel.ini').decode('utf-8-sig', 'replace'), re.MULTILINE)
                    if channel: info['channel'] = channel.group(1)
                candidates = set()
                for name in archive.namelist():
                    if not re.fullmatch(r'classes\d*\.dex', name):
                        continue
                    if archive.getinfo(name).file_size>64*1024*1024:
                        warnings.append(name+' 超过 64 MiB，跳过解析')
                        continue
                    data = archive.read(name)
                    if not info.get('build_time'):
                        candidates.update(dex_build_time_candidates(data))
                    try:
                        info.update(dex_build_fields(data, package))
                    except (ValueError, IndexError, struct.error) as exc:
                        warnings.append(name + ': ' + str(exc))
                    del data
                    if info.get('commit') and info.get('build_time'):
                        break
                if not info.get('build_time') and len(candidates) == 1:
                    info['build_time_candidate'] = candidates.pop()
            info['build_source'] = '已安装 APK：assets/channel.ini / BuildConfig.GIT_COMMIT / BuildConfig.BUILD_DATETIME'
            info['warnings'] = warnings
        self.remember(key,scope,info)
        return copy.deepcopy(info)
