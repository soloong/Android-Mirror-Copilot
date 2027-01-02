#!/usr/bin/env python3
"""Local-only scrcpy → browser bridge, Python standard library only."""
import argparse
from contextlib import ExitStack
import zipfile
import lan
import localization
from access_policy import Grants, public_report
from device_lease import DeviceLease
import link_import
from packets import packets
import agent_access
import parallel
from frame_bus import FrameQueue, SnapshotBus
import mirror_mcp
import hashlib
import json
import os
import re
import shlex
from collections import deque
from concurrent.futures import Future
from pathlib import Path
import secrets
import shutil
import signal
import socket
import struct
import subprocess
import sys
import tempfile
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlsplit
from diagnostics import Diagnostics, epoch_ms, package_name
from mirror_mcp import PROTOCOL_VERSIONS, dispatch as dispatch_mcp
import ocr_mcp
from recording import Recorder
from mcp_stdio import MCP_DIRECTORY
from test_sequence import TestScriptRunner

VERSION = '3.3.1'
ROOT = Path(__file__).resolve().parent
WEB = ROOT / 'web'
OCR_FILES = {
    '/ocr/index.html': 'text/html; charset=utf-8',
    '/ocr/worker.js': 'text/javascript',
    '/ocr/assets/ort.wasm.min.js': 'text/javascript',
    '/ocr/assets/ort-wasm-simd-threaded.mjs': 'text/javascript',
    '/ocr/assets/ort-wasm-simd-threaded.wasm': 'application/wasm',
    '/ocr/assets/keys.txt': 'text/plain; charset=utf-8',
    '/ocr/assets/det.onnx': 'application/octet-stream',
    '/ocr/assets/rec.onnx': 'application/octet-stream',
}
BUNDLED_SERVER = ROOT / 'vendor/scrcpy/scrcpy-server-v3.3.1'
PYTHON_ENTRYPOINT = ('import pathlib, sys; sys.argv.pop(0); path = sys.argv[0]; '
                     'sys.path.insert(0, str(pathlib.Path(path).parent)); '
                     'exec(compile(sys.stdin.buffer.read(), path, "exec"), '
                     '{"__name__": "__main__", "__file__": path})')


def publish_mcp_connection(port, token):
    MCP_DIRECTORY.mkdir(mode=0o700, exist_ok=True)
    files = {name: (ROOT / name).read_bytes() for name in ('mcp_stdio.py', 'mirror_mcp.py', 'tool_catalog.py', 'parallel.py', 'vision.py')}
    files['connection.json'] = json.dumps({'port': port, 'token': token}).encode('ascii')
    for name, data in files.items():
        with tempfile.NamedTemporaryFile(dir=MCP_DIRECTORY, delete=False) as file:
            temp = Path(file.name)
            try:
                file.write(data)
                file.close()
                temp.replace(MCP_DIRECTORY / name)
            finally:
                temp.unlink(missing_ok=True)
    return {'command': sys.executable, 'args': ['-B', str(MCP_DIRECTORY / 'mcp_stdio.py')]}


def resolve_scrcpy(installation=None, server_override=None, version_override=None):
    """Use a selected installation as a pair; never infer its version from a folder name."""
    if installation:
        path = Path(installation).expanduser()
        if path.is_dir():
            candidates = [path / name for name in ('scrcpy', 'scrcpy.exe', 'bin/scrcpy', 'bin/scrcpy.exe')]
            binary = next((p for p in candidates if p.is_file()), None)
        else:
            binary = path if path.is_file() else None
        if binary is None:
            raise ValueError('未找到 scrcpy 可执行文件：' + str(path))
        result = subprocess.run([str(binary), '--version'], capture_output=True, text=True,
                                errors='replace', check=True, timeout=5)
        match = re.search(r'^scrcpy\s+([0-9][0-9A-Za-z.+_~-]*)', result.stdout + '\n' + result.stderr, re.MULTILINE)
        if not match:
            raise ValueError('无法读取 scrcpy --version，请检查所选程序')
        version = match.group(1)
        if version_override and version_override != version:
            raise ValueError('指定版本与 scrcpy --version 不一致')
        candidates = []
        for executable in (binary, binary.resolve()):
            candidates.extend([executable.parent / 'scrcpy-server',
                executable.parent / 'scrcpy-server.jar',
                executable.parent.parent / 'share/scrcpy/scrcpy-server'])
        server = Path(server_override).expanduser() if server_override else next((p for p in candidates if p.is_file()), None)
        if server is None or not server.is_file():
            raise ValueError('未找到该安装目录配套的 scrcpy-server，请选择完整安装目录')
        return str(server.resolve()), version
    if server_override:
        server = Path(server_override).expanduser().resolve()
        if server == BUNDLED_SERVER:
            return resolve_scrcpy()
        if not server.is_file() or not version_override:
            raise ValueError('单独指定 --scrcpy-server 时须同时指定真实的 --scrcpy-version')
        return str(server), version_override
    manifest = json.loads((BUNDLED_SERVER.parent / 'manifest.json').read_text())
    if manifest['version'] != VERSION or hashlib.sha256(BUNDLED_SERVER.read_bytes()).hexdigest() != manifest['sha256']:
        raise ValueError('内置 scrcpy-server 校验失败，请重新安装 Mirror Copilot for Android')
    return str(BUNDLED_SERVER), manifest['version']


def launch_command(adb, serial, package, raw_uri):
    if not isinstance(serial,str) or not serial:
        raise ValueError('请选择已连接的设备')
    link_import.validate_package(package)
    link_import.validate_uri(raw_uri)
    uri=raw_uri.strip()
    remote = shlex.join(['am', 'start', '-a', 'android.intent.action.VIEW', '-p', package, '-d', uri])
    return [adb, '-s', serial, 'shell', remote]


def exact(sock, size):
    data = bytearray()
    while len(data) < size:
        part = sock.recv(size - len(data))
        if not part:
            raise ConnectionError('设备视频连接已关闭')
        data.extend(part)
    return bytes(data)


def key_code(value):
    if isinstance(value, bool) or not isinstance(value, (str, int)) or not re.fullmatch(r'[0-9]+', str(value)):
        raise ValueError('KeyCode 必须是非负整数')
    key = int(value)
    if key > 2147483647:
        raise ValueError('KeyCode 超出 Android 整数范围')
    return key


def key_packet(key, action, repeat=0):
    return struct.pack('>BBIII', 0, action, key, repeat, 0)


def touch_packet(event):
    action = int(event['action'])
    width, height = int(event['width']), int(event['height'])
    if action not in (0, 1, 2, 3) or not (0 < width <= 65535 and 0 < height <= 65535):
        raise ValueError('无效触控参数')
    x = max(0, min(width - 1, int(event['x'])))
    y = max(0, min(height - 1, int(event['y'])))
    # Generic finger, with pressure released on UP/CANCEL. scrcpy control_msg.c.
    return struct.pack('>BBQiiHHHII', 2, action, 0xffffffffffffffff - 1,
                       x, y, width, height, 0 if action in (1, 3) else 65535, 0, 0)


class Session:
    def __init__(self, app, serial):
        self.app, self.serial = app, serial
        self.id = secrets.token_hex(12)
        self.video = self.control = self.proc = None
        self.port = None
        self.lock = threading.Lock()
        self.closed = False
        self.last_active = time.monotonic()
        self.server_logs = deque(maxlen=12)
        self.pressed_keys = {}
        self.key_revision = 0
        self.active_touch = None
        self.lifecycle = threading.Lock()
        self.frame_lock = threading.Lock()
        self.display = None
        self.ocr = FrameQueue('OCR', lambda:self.frame_count)
        self.snapshots = SnapshotBus(lambda:self.frame_count)
        self.screenshots = self.snapshots.lanes['screenshots']
        self.pixels = self.snapshots.lanes['pixels']
        self.secondary_frames = self.snapshots.lanes['secondary']
        self.observations = FrameQueue('画面观察')
        self.secondary_lock = threading.Lock()
        self.warm_lock = threading.Lock()
        self.warming = self.warm_error = None
        self.aux_lock = threading.Lock()
        self.aux = None
        self.aux_until = 0
        self.aux_claimed = False
        self.aux_target = None
        self.shots = deque(maxlen=32)  # Geometry and frame numbers only, never pixels.
        self.running_cases = {}
        self.last_case = None
        self.geometry_version = 0
        self.recorder = Recorder()
        self.frame_count = 0
        self.last_frame_ms = None
        self.last_pts_us = None
        self.stream_error = None
        self.phase = '检查设备'
        self.created_at = time.monotonic()
        self.phase_ms = {}
        self.client_id = None

    def stage(self, phase):
        self.phase_ms[phase] = round((time.monotonic()-self.created_at)*1000)
        self.phase = phase

    def adb(self, *args, **kwargs):
        return subprocess.run([self.app.adb, '-s', self.serial, *args],
                              check=True, capture_output=True, timeout=kwargs.pop('timeout', 15), **kwargs)

    def android_user(self):
        # Some devices accept --user current but silently return an empty package list.
        user = self.adb('shell', 'am', 'get-current-user', timeout=5).stdout.strip()
        if not re.fullmatch(rb'[0-9]{1,10}', user):
            raise ValueError('无法确定当前 Android 用户，操作已停止')
        return user.decode('ascii')

    def start(self, display_id=None, max_size=1600):
        with self.lifecycle:
            if self.closed:
                raise ValueError('投屏已结束')
            return self._start(display_id,max_size)

    def _start(self, display_id, max_size):
        secondary = display_id is not None
        if secondary and (type(display_id) is not int or not 1 <= display_id <= 2147483647):
            raise ValueError('副屏 ID 无效')
        scid = secrets.randbelow(0x7fffffff)
        remote = '/data/local/tmp/copilot-scrcpy-' + self.id + '.jar'
        self.stage('发送服务端')
        self.remote = remote
        self.adb('push', self.app.server_path, remote, timeout=30)
        self.stage('建立转发')
        self.port = int(self.adb('forward', 'tcp:0', f'localabstract:scrcpy_{scid:08x}').stdout.strip())
        self.stage('启动 scrcpy')
        self.proc = subprocess.Popen([self.app.adb, '-s', self.serial, 'shell',
            f'CLASSPATH={remote}', 'app_process', '/', 'com.genymobile.scrcpy.Server', self.app.server_version,
            f'scid={scid:08x}', 'tunnel_forward=true', 'audio=false',
            *(['control=false', 'cleanup=false', f'display_id={display_id}'] if secondary else ['control=true']),
            'clipboard_autosync=false', 'power_on=false', f'max_size={max_size}',
            'max_fps=30', 'video_bit_rate=4000000', 'video_codec_options=i-frame-interval=1'], stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        def read_logs():
            for line in self.proc.stdout:
                self.server_logs.append(line.decode('utf-8', 'replace').strip()[:400])
        threading.Thread(target=read_logs, daemon=True).start()
        self.stage('等待设备握手')
        deadline = time.monotonic() + 12
        while time.monotonic() < deadline:
            try:
                self.video = socket.create_connection(('127.0.0.1', self.port), timeout=1)
                self.video.settimeout(max(1, deadline - time.monotonic()))
                exact(self.video, 1)  # dummy byte confirms device-side accept
                break
            except (OSError, ConnectionError):
                if self.video:
                    self.video.close()
                self.video = None
                if self.proc.poll() is not None:
                    raise self.start_error('服务端启动失败')
                time.sleep(.1)
        if not self.video:
            raise self.start_error('连接设备投屏服务超时')
        self.stage('读取视频参数')
        if not secondary:
            self.control = socket.create_connection(('127.0.0.1', self.port), timeout=3)
            self.control.settimeout(3)
        self.video.settimeout(8 if secondary else 20)
        name = exact(self.video, 64).split(b'\0', 1)[0].decode('utf-8', 'replace')
        codec, width, height = struct.unpack('>III', exact(self.video, 12))
        if codec != 0x68323634:
            raise self.start_error('视频协议不兼容：设备未返回 H.264 视频')
        self.recorder.size = (width, height)
        self.video.settimeout(None)
        self.last_active = time.monotonic()
        self.stage('等待首帧')
        return dict(session=self.id, name=name, width=width, height=height, version=self.app.server_version)

    def drop_secondary(self, expected=None):
        with self.aux_lock:
            if expected is not None and self.aux is not expected:
                return
            child, self.aux = self.aux, None
            self.aux_target = None
        if child:
            child.close()

    def secondary_status(self):
        with self.aux_lock:
            return dict(active=bool(self.aux and not self.aux.closed), target=self.aux_target,
                        warming=self.warming, warm_error=self.warm_error,
                        packets=self.aux.frame_count if self.aux else 0,
                        idle_remaining_ms=max(0, round((self.aux_until-time.monotonic())*1000)) if self.aux else 0)

    def secondary_stream(self, target):
        with self.aux_lock:
            if (self.aux and not self.aux.closed and self.aux_target == target
                    and time.monotonic() < self.aux_until and self.aux.proc.poll() is None):
                self.aux_until = time.monotonic()+10
                return self.aux, True
        self.drop_secondary()
        child = Session(self.app, self.serial)
        try:
            child.start(target['display_id'], 0)
            with self.aux_lock:
                if self.closed or self.app.session is not self:
                    raise ValueError('主投屏已结束')
                self.aux = child
                self.aux_target = target.copy()
                self.aux_claimed = False
                # Allow network startup before the idle lease begins at first draw.
                self.aux_until = time.monotonic()+27
        except Exception:
            child.close()
            raise
        def expire():
            while True:
                with self.aux_lock:
                    if self.aux is not child:
                        return
                    delay = self.aux_until - time.monotonic()
                    if delay <= 0:
                        self.aux = self.aux_target = None
                        break
                time.sleep(min(delay,1))
            child.close()
        threading.Thread(target=expire,daemon=True).start()
        return child, False

    def start_error(self, message):
        detail = ' | '.join(list(self.server_logs))
        return RuntimeError(f'scrcpy {self.app.server_version}：{message}。'
                            f'推荐已验证的 3.3.1 或内置版。{detail}')

    def send(self, packet):
        with self.lock:
            if self.closed or not self.control:
                raise ConnectionError('投屏未连接')
            self.control.sendall(packet)

    def touch_event(self, event):
        packet = touch_packet(event)
        with self.lock:
            if self.closed or not self.control: raise ConnectionError('投屏未连接')
            self.control.sendall(packet)
            self.active_touch = dict(event) if int(event['action']) in (0, 2) else None
            x, y = struct.unpack_from('>ii', packet, 10)
            return dict(x=x, y=y, action=int(event['action']), width=int(event['width']), height=int(event['height']))

    def release_inputs(self):
        with self.lock:
            if self.active_touch and self.control:
                self.control.sendall(touch_packet({**self.active_touch, 'action': 3}))
                self.active_touch = None
            self._release_keys_locked()

    def queue_stats(self):
        return dict(self.snapshots.stats(), ocr=self.ocr.stats(), observations=self.observations.stats())

    def telemetry(self):
        with self.frame_lock:
            return dict(session=self.id, serial=self.serial, connected=not self.closed and self.video is not None and self.phase in ('等待首帧', '投屏中'),
                        phase=self.phase, phase_ms=self.phase_ms.copy(), client_id=self.client_id,
                        frame_count=self.frame_count, last_frame_ms=self.last_frame_ms,
                        pts_us=self.last_pts_us, error=self.stream_error, recording=self.recorder.status())

    def key_event(self, event):
        key = key_code(event.get('key'))
        action = event.get('action', 'tap')
        if action not in ('tap', 'down', 'up', 'long'):
            raise ValueError('不支持的按键操作')
        with self.lock:
            if self.closed or not self.control:
                raise ConnectionError('投屏未连接')
            if action == 'long':
                if self.pressed_keys:
                    raise ValueError('请先松开已按下的按键，再发送系统长按')
                # scrcpy's key packets have no FLAG_LONG_PRESS field. Android input
                # emits the system long-press sequence, including that flag.
                result = self.adb('shell', 'input', 'keyevent', '--longpress', str(key), timeout=5)
                text = (result.stdout + result.stderr).decode('utf-8', 'replace')
                if 'Error:' in text or 'Exception' in text:
                    raise ValueError(text.strip())
            elif action == 'down':
                repeat = self.pressed_keys.get(key, -1) + 1
                self.control.sendall(key_packet(key, 0, repeat))
                self.pressed_keys[key] = repeat
                self.key_revision += 1
            elif action == 'up':
                if key in self.pressed_keys:
                    self.control.sendall(key_packet(key, 1))
                    self.pressed_keys.pop(key)
                    self.key_revision += 1
            else:
                if key in self.pressed_keys:
                    raise ValueError('该按键已按下，请先松开')
                self.control.sendall(key_packet(key, 0) + key_packet(key, 1))

    def _release_keys_locked(self):
        if self.pressed_keys and self.control:
            self.control.sendall(b''.join(key_packet(key, 1) for key in self.pressed_keys))
        if self.pressed_keys:
            self.key_revision += 1
        self.pressed_keys.clear()

    def key_snapshot(self):
        with self.lock:
            return dict(pressed_keys=list(self.pressed_keys), key_revision=self.key_revision)

    def key_state(self):
        with self.lock:
            return list(self.pressed_keys)

    def release_keys(self):
        with self.lock:
            if not self.closed:
                self._release_keys_locked()

    def close(self):
        # Starting a window and closing it may race while adb is still uploading.
        # Serialize resource allocation and cleanup to avoid orphaning the tunnel.
        with self.lifecycle:
            self._close()

    def _close(self):
        with self.lock:
            if self.closed:
                return
            try:
                if self.active_touch and self.control:
                    self.control.sendall(touch_packet({**self.active_touch, 'action': 3}))
                    self.active_touch = None
                self._release_keys_locked()
            except OSError:
                self.pressed_keys.clear()
            self.closed = True
            self.ocr.close()
            self.snapshots.close()
            self.observations.close()
            self.drop_secondary()
            if self.app.session is self:
                self.app.diagnostics.stop_sync()
            self.recorder.stop()
            for sock in (self.video, self.control):
                if sock:
                    try:
                        sock.shutdown(socket.SHUT_RDWR)
                    except OSError:
                        pass
                    sock.close()
        if self.proc:
            self.proc.terminate()
            try:
                self.proc.wait(timeout=3)
            except subprocess.TimeoutExpired:
                self.proc.kill()
                self.proc.wait()
        if self.port:
            try:
                self.adb('forward', '--remove', f'tcp:{self.port}')
            except (subprocess.SubprocessError, OSError):
                pass
        if hasattr(self, 'remote'):
            try:
                self.adb('shell', 'rm', '-f', self.remote)
            except (subprocess.SubprocessError, OSError):
                pass


class App:

    def __init__(self, adb, server_path, server_version=VERSION, python_script=None, selected_serial='', python_workdir=None):
        self.adb, self.server_path = adb, server_path
        self.server_version = server_version
        self.language = localization.language()
        self.system_language = localization.system_language()
        self.token = secrets.token_urlsafe(32)
        self.lock = threading.Lock()
        self.mcp_batch_lock = threading.Lock()
        self.writer = threading.Lock()
        self.language_lock = threading.Lock()
        self.window_lock = threading.RLock()
        self.discovery = None
        self.connecting = None
        self.lease = DeviceLease()
        from speed_proxy import Speed
        self.speed = Speed(18888)
        self.grants = Grants(self)
        self.selection = None
        self.physical_id = None
        self.windows = {'main':self}
        self.window_id = 'main'
        self.access = agent_access.Access()
        self.mcp_setup = self.control_token = None
        self.ocr_token = self.record_token = self.actions_token = None
        self.session = None
        self.last_stream = None
        self.selected_serial = selected_serial
        self.python_path = None
        self.python_workdir = None
        self.python_source = None
        self.python_process = None
        self.closing = False
        if python_script:
            path = Path(python_script).resolve(strict=True)
            if path.suffix.lower() != '.py' or not path.is_file():
                raise ValueError('请选择本机 .py 文件')
            with path.open('rb') as script:
                source = script.read(1024 * 1024 + 1)
            if len(source) > 1024 * 1024:
                raise ValueError('Python 脚本须小于或等于 1 MiB')
            workdir = Path(python_workdir).expanduser().resolve(strict=True) if python_workdir else path.parent
            if not workdir.is_dir():
                raise ValueError('Python 工作目录必须是已存在的目录')
            self.python_path, self.python_source = path, source
            self.python_workdir = workdir
        self.capture_case = None
        self.profile = None
        self.diagnostics = Diagnostics(self)
        self.test_scripts = TestScriptRunner(self)

    def resolve(self, window):
        with self.window_lock:
            if not isinstance(window,str) or window not in self.windows:
                raise ValueError('设备窗口不存在或已关闭，先用 mirror_windows 确认')
            return self.windows[window]

    def open_window(self):
        with self.window_lock:
            if len(self.windows)>=4:
                raise ValueError('最多同时打开四个设备窗口')
            child = App(self.adb,self.server_path,self.server_version)
            child.window_id = secrets.token_hex(8)
            child.windows, child.window_lock = self.windows,self.window_lock
            child.mcp_setup = self.mcp_setup
            child.ocr_token = self.ocr_token
            self.windows[child.window_id] = child
            return child.window_id

    def shutdown(self):
        self.closing = True
        if self.profile:
            self.profile.stop.set()
        self.cancel_python_script(shutdown=True)
        self.test_scripts.cancel()
        if self.session:
            self.session.close()
        self.release_selection()
        self.diagnostics.shutdown.set()

    def window_list(self):
        with self.window_lock:
            rows = []
            for name, app in self.windows.items():
                session = app.session
                rows.append(dict(window_id=name,mode=app.diagnostics.owner['mode'],
                                 serial=session.serial if session and not session.closed else None,
                                 session=session.id if session and not session.closed else None))
            return rows

    def occupied_devices(self):
        with self.window_lock:
            return sorted({key for w in self.windows.values() if w is not self
                           for key in (w.connecting, w.selection, w.session.serial if w.session else None) if key})

    def available_rows(self, rows):
        occupied = self.occupied_devices()
        return [dict(row, busy=True) if row['serial'] in occupied else row for row in rows]

    def check_device(self, serial, identity=None, *, resolving=False):
        with self.window_lock:
            if serial in self.occupied_devices():
                raise ValueError('其他窗口正在使用此设备，请先释放或选择其他设备')
            for other in self.windows.values():
                if other is self:
                    continue
                held=other.selection or (other.session.serial if other.session else None)
                if resolving and held and (not identity or (not other.physical_id and lan.network_serial(held))):
                    raise ValueError('无法确认两台设备的序列号不同，请改用 USB 或先释放另一窗口')
                if (other.physical_id and other.physical_id in (identity,serial)) or (
                        identity and identity in (other.selection,other.connecting,
                                                   other.session.serial if other.session else None)):
                    raise ValueError('此设备已通过其他连接在另一窗口使用')

    def release_selection(self):
        with self.window_lock:
            self.selection=self.physical_id=None
            self.lease.release()
            self.grants.entries.clear()

    def bind_device(self,serial,identity):
        with self.window_lock:
            self.check_device(serial,identity,resolving=True)
            self.lease.acquire(serial,identity)
            if self.selection!=serial:
                self.grants.entries.clear()
            self.selection,self.physical_id=serial,identity

    def select_device(self, event):
        serial=event.get('serial')
        if not isinstance(serial,str):
            raise ValueError('请选择设备')
        with self.diagnostics.input_lock, self.window_lock:
            self.diagnostics.require_owner(event, readonly=not serial)
            if self.closing or self.session or self.connecting:
                raise ValueError('窗口正在连接或投屏')
            if not serial:
                self.release_selection()
                return
            self.check_device(serial)
            self.connecting=serial
        try:
            if not any(d['serial']==serial and d['state']=='device' for d in self.devices()):
                raise ValueError('设备未连接或未授权')
            identity=lan.physical_id(self.adb,serial)
            with self.diagnostics.input_lock, self.window_lock:
                self.diagnostics.require_owner(event)
                if self.closing or self.session:
                    raise ValueError('窗口状态已变更')
                self.bind_device(serial,identity)
        finally:
            with self.window_lock:
                self.connecting=None

    def run_python_script(self, event):
        if not self.python_path:
            raise ValueError('请在启动服务时用 --python-script 指定脚本')
        limit = 256 * 1024
        with tempfile.TemporaryFile() as output:
            with self.diagnostics.input_lock, self.window_lock, self.lock:
                self.diagnostics.require_owner(event)
                if self.diagnostics.owner['mode'] != 'test':
                    raise PermissionError('请先接管为自动测试')
                session = self.session
                active = session is not None and not session.closed
                serial = session.serial if active else self.selected_serial
                if not serial or serial != event.get('serial') or (session.id if active else None) != event.get('session'):
                    raise ValueError('所选设备或投屏会话已变化，请确认连接后重试')
                self.check_device(serial)
                if self.closing or self.python_process is not None:
                    raise ValueError('服务正在停止或已有 Python 脚本正在运行')
                parallel.allow_input(self)
                self.grants.require('python')
                env = {**os.environ, 'ANDROID_SERIAL': serial, 'WEB_MIRROR_ADB': self.adb,
                       'WEB_MIRROR_SERIAL': serial}
                process = subprocess.Popen([sys.executable, '-B', '-c', PYTHON_ENTRYPOINT, str(self.python_path)],
                                           cwd=self.python_workdir, env=env, stdin=subprocess.PIPE,
                                           stdout=output, stderr=subprocess.STDOUT, start_new_session=os.name == 'posix')
                self.python_process = process
            timed_out = False
            try:
                try:
                    process.communicate(self.python_source, timeout=60)
                except subprocess.TimeoutExpired:
                    timed_out = True
                    self.cancel_python_script()
                    process.communicate()
            finally:
                with self.lock:
                    self.python_process = None
                process.stdin.close()
            output.seek(0)
            data = output.read(limit + 1)
        return dict(exit_code=process.returncode, timed_out=timed_out, truncated=len(data) > limit,
                    output=data[:limit].decode('utf-8', 'replace'))

    def cancel_python_script(self, shutdown=False):
        with self.lock:
            if shutdown:
                self.closing = True
            process = self.python_process
            if process is not None and process.poll() is None:
                try:
                    if os.name == 'posix':
                        os.killpg(process.pid, signal.SIGKILL)
                    else:
                        process.kill()
                except ProcessLookupError:
                    pass

    def close_page(self, event):
        diagnostics = self.diagnostics
        with diagnostics.input_lock:
            diagnostics.require_owner(event, readonly=True)
            session = self.session
            if session and event.get('session') != session.id:
                raise ValueError('当前窗口的投屏会话已变化')
            self.test_scripts.cancel()
            self.cancel_python_script()
            if session:
                session.close()
                self.last_stream = session.telemetry()
                with self.lock:
                    if self.session is session:
                        self.session = None
            self.release_selection()
            diagnostics.stop_sync()
            diagnostics.owner = dict(mode='user', client_id=None, revision=diagnostics.owner['revision'] + 1)

    def devices(self):
        return lan.devices(self.adb)

    def discover_devices(self):
        # All windows use the same ADB server. Share only in-flight discovery.
        with self.window_lock:
            first = self.discovery is None or self.discovery.done()
            if first:
                self.discovery = Future()
            job = self.discovery
        if first:
            try:
                job.set_result(lan.discover(self.adb))
            except Exception as exc:
                job.set_exception(exc)
        return job.result()

    def launch_link(self, event):
        serial = event.get('serial')
        command = launch_command(self.adb, serial, event.get('package'), event.get('uri'))
        process = self.start_device_command(event, command, stdout=subprocess.PIPE,
                                            stderr=subprocess.STDOUT, text=True, errors='replace')
        dispatched=epoch_ms()
        # A slow ADB reply must not hold up touch, keys or a control handover.
        with process:
            try:
                stdout, _ = process.communicate(timeout=20)
            except subprocess.TimeoutExpired:
                process.kill()
                process.communicate()
                raise ValueError('等待 ADB 返回超时。外链可能已送达，请先查看设备画面。') from None
        output = stdout.strip()
        failed = process.returncode != 0 or 'Error:' in output or 'Exception' in output
        return dict(ok=not failed, output=output[:65536], serial=serial, command=shlex.join(command),dispatched_ms=dispatched)


    def list_apps(self, session, args):
        query = args.get('contains', '')
        system = args.get('include_system', False)
        limit = args.get('limit', 100)
        if (not isinstance(query, str) or len(query)>255 or type(system) is not bool
                or type(limit) is not int or not 1 <= limit <= 500):
            raise ValueError('无效包名过滤条件或数量')
        flags = [] if system else ['-3']
        user = session.android_user()
        output = session.adb('shell','pm','list','packages',*flags,'--user',user).stdout.decode('utf-8','replace')
        rows = output.splitlines()
        if any(row and not row.startswith('package:') for row in rows):
            raise ValueError('设备未返回有效的包名列表')
        names = sorted(row[8:] for row in rows if row and query.casefold() in row[8:].casefold())
        return dict(user_id=int(user), packages=names[:limit], total=len(names), truncated=len(names)>limit)

    def send_text(self, session, event, args):
        text = args.get('text')
        method = args.get('method','auto')
        if (not isinstance(text,str) or not 1 <= len(text) <= 4096 or '\x00' in text
                or method not in ('auto','direct','paste')):
            raise ValueError('文字长度须为 1–4096，方式为 auto、direct 或 paste')
        data = text.encode('utf-8')
        direct = text.isascii() and text.isprintable() and len(data)<=300
        if method=='direct' and not direct:
            raise ValueError('直接输入限 300 个可打印 ASCII 字符，请改用 paste')
        paste = method=='paste' or not direct
        # scrcpy INJECT_TEXT or SET_CLIPBOARD with paste and no ACK.
        prefix = struct.pack('>BQBI',9,0,1,len(data)) if paste else struct.pack('>BI',1,len(data))
        diag = self.diagnostics
        with diag.input_lock:
            diag.require_owner(event)
            if self.session is not session or session.closed or diag.owner['mode']!='test':
                raise PermissionError('自动测试会话已变化')
            parallel.checkpoint()
            detail = dict(method='paste' if paste else 'direct', length=len(text))
            row = diag.begin(event,session.serial,'text',detail)
            try:
                session.send(prefix+data)
            except OSError:
                diag.finish(row,'failed','发送结果未知')
                raise
            op = diag.finish(row,'sent','已发送，请核对输入框')['id']
            return dict(sent=True, verified=False, operation=op, **detail)

    def manage_app(self, name, event, args):
        transfer = name in ('mirror_install_apk','mirror_push_file')
        if (transfer or name in ('mirror_uninstall_apk','mirror_clear_app_data')) and args.get('confirm') is not True:
            raise ValueError('请先取得用户明确确认，再传 confirm=true')
        for key in ('replace','overwrite','tv'):
            if key in args and type(args[key]) is not bool:
                raise ValueError(key+' 必须是布尔值')
        diag = self.diagnostics
        with diag.input_lock:
            diag.require_owner(event)
            session = self.session
            if not session or session.closed or session.id != event['session']:
                raise ValueError('投屏会话已变化')
            self.grants.require('shell')
            if transfer:
                self.grants.require('files')
        command = [self.adb,'-s',event['serial']]
        detail = {}
        if transfer:
            path = args.get('path')
            if not isinstance(path,str) or len(path)>4096 or not Path(path).is_absolute():
                raise ValueError('请提供电脑上的文件绝对路径')
            source = Path(path)
            if not source.is_file() or source.is_symlink():
                raise ValueError('请指定本机普通文件，不支持目录和软链接')
            detail['bytes'] = source.stat().st_size
            if name=='mirror_install_apk':
                if source.suffix.lower()!='.apk':
                    raise ValueError('只支持单个 APK')
                try:
                    with zipfile.ZipFile(source) as apk:
                        if 'AndroidManifest.xml' not in apk.namelist():
                            raise ValueError('缺少 AndroidManifest.xml')
                except zipfile.BadZipFile:
                    raise ValueError('无效 APK')
                user = session.android_user()
                command += ['install','-r' if args.get('replace') else '-R','--user',user,path]
            else:
                dest = args.get('destination','/sdcard/Download/')
                if not isinstance(dest,str):
                    raise ValueError('目标路径无效')
                if dest.endswith('/'):
                    dest += source.name
                if (not dest.startswith(('/sdcard/','/storage/emulated/0/','/data/local/tmp/'))
                        or len(dest)>1024 or not dest.isprintable()
                        or any(p in ('','.','..') for p in dest.split('/')[1:])):
                    raise ValueError('请指定 /sdcard/、/storage/emulated/0/ 或 /data/local/tmp/ 下的文件')
                # Stream stdin into a sibling temporary file. Only publish a complete transfer.
                move = 'mv -f' if args.get('overwrite') else 'mv -n'
                script = f"""set -e
dst={shlex.quote(dest)}
dir=${{dst%/*}}
mkdir -p "$dir"
[ ! -d "$dst" ] || exit 41
tmp=$(mktemp "$dir/.mirror.XXXXXXXX")
trap 'rm -f "$tmp"' EXIT
cat > "$tmp"
[ "$(wc -c < "$tmp")" -eq {detail['bytes']} ] || exit 42
{move} "$tmp" "$dst"
[ ! -e "$tmp" ] || exit 41
echo Success"""
                command += ['shell','-T',script]
        else:
            package = package_name(args['package'])
            user = session.android_user()
            detail['package'] = package
            category = 'LEANBACK_LAUNCHER' if args.get('tv') else 'LAUNCHER'
            commands = {
                'mirror_start_app':['am','start','-W','--user',user,'-a','android.intent.action.MAIN',
                                    '-c','android.intent.category.'+category,'-p',package],
                'mirror_stop_app':['am','force-stop','--user',user,package],
                'mirror_uninstall_apk':['pm','uninstall','--user',user,package],
                'mirror_clear_app_data':['pm','clear','--user',user,package],
            }
            command += ['shell',*commands[name]]
        row = diag.begin(event,event['serial'],name[7:],detail)
        try:
            with ExitStack() as stack:
                stdin = stack.enter_context(source.open('rb')) if name=='mirror_push_file' else subprocess.DEVNULL
                process = stack.enter_context(self.start_device_command(event,command,capability='shell',
                    files=transfer,stdin=stdin,stdout=subprocess.PIPE,stderr=subprocess.STDOUT))
                try:
                    output = process.communicate(timeout=150 if transfer else 25)[0].decode('utf-8','replace')
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.communicate()
                    raise ValueError('操作超时，设备状态未知，请先核对再重试')
        except (OSError,ValueError,subprocess.SubprocessError):
            diag.finish(row,'failed','操作未完成')
            raise
        ok = process.returncode==0 and not re.search(r'(?im)^\s*(error|failure|exception|securityexception)',output)
        if name not in ('mirror_start_app','mirror_stop_app'):
            ok = ok and 'Success' in output.splitlines()
        if name in ('mirror_install_apk','mirror_uninstall_apk'):
            with diag.lock:
                for key in list(diag.info_cache):
                    if key[0] == event['serial']:
                        diag.info_cache.pop(key,None)
        result = dict(ok=ok,exit_code=process.returncode,operation=row['id'],**detail)
        if name=='mirror_push_file':
            result['destination'] = dest
        if not ok:
            code = re.search(r'\b(?:INSTALL|DELETE)_[A-Z_]+',output)
            result['error'] = (code.group() if code else
                '目标已存在，未覆盖' if name=='mirror_push_file' and process.returncode==41 else
                '设备操作失败，请确认文件、空间、权限或应用入口' if transfer else output[-500:] or '设备操作失败')
        diag.finish(row,'adb_returned' if ok else 'failed','完成' if ok else '失败')
        return result

    def start_device_command(self, event, command, *, capability=None, files=False, stdin=subprocess.DEVNULL, **output_options):
        serial = event.get('serial')
        if serial not in [d['serial'] for d in self.devices() if d['state'] == 'device']:
            raise ValueError('设备未连接或尚未授权')
        with self.diagnostics.input_lock, self.window_lock, self.lock:
            self.check_device(serial)
            if self.connecting or self.closing or (self.selection and self.selection!=serial):
                raise ValueError('窗口正在切换设备或已关闭，请重新确认目标')
            self.diagnostics.require_owner(event)
            active = self.session
            if active and not active.closed:
                if event.get('session') != active.id or serial != active.serial:
                    raise ValueError('命令只能发到当前投屏会话的设备，请确认连接后重试')
            elif event.get('session'):
                raise ValueError('投屏会话已结束，请确认设备后重试')
            if capability:
                self.grants.require(capability)
            if files:
                self.grants.require('files')
            parallel.checkpoint()
            return subprocess.Popen(command, stdin=stdin, **output_options)

    def device_shell(self, event):
        raw = event.get('command')
        if not isinstance(raw, str) or len(raw) > 3000 or '\x00' in raw or '\n' in raw or '\r' in raw:
            raise ValueError('请输入一条 adb shell 命令')
        match = re.fullmatch(r'(?:adb[ \t]+)?shell[ \t]+(.+)', raw.strip())
        if not match:
            raise ValueError('命令须以 adb shell 或 shell 开头，目标设备由当前窗口选择')
        # Pass the command as one remote-shell argument. Never invoke a host shell.
        command = [self.adb, '-s', event.get('serial'), 'shell', '-T', match[1]]
        output_limit = 256 * 1024
        with tempfile.TemporaryFile() as output:
            process = self.start_device_command(event, command, capability="shell", stdout=output, stderr=subprocess.STDOUT)
            with process:
                try:
                    exit_code = process.wait(timeout=10)
                    timed_out = False
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait()
                    exit_code = None
                    timed_out = True
            output.seek(0)
            data = output.read(output_limit + 1)
        return dict(exit_code=exit_code, timed_out=timed_out, truncated=len(data) > output_limit,
                    output=data[:output_limit].decode('utf-8', 'replace'))

    def audited_device_shell(self, event, record=None):
        diagnostics = self.diagnostics
        if record is None:
            with diagnostics.input_lock:
                diagnostics.require_owner(event)
                record = diagnostics.begin(event, event.get('serial'), 'adb-shell', {})
        try:
            result = self.device_shell(event)
            status = 'timed_out' if result['timed_out'] else 'completed' if result['exit_code'] == 0 else 'failed'
            summary = '等待 ADB 返回超时' if result['timed_out'] else f"ADB 退出码 {result['exit_code']}"
            result['operation'] = diagnostics.finish(record, status, summary)
        except (ValueError, OSError, subprocess.SubprocessError) as exc:
            diagnostics.finish(record, 'failed', type(exc).__name__)
            raise
        return result


class Handler(BaseHTTPRequestHandler):
    timeout = 15
    import_slots = threading.BoundedSemaphore(2)

    def log_message(self, fmt, *args):
        # Do not log session tokens in URLs.
        pass

    def reply(self, code, body, kind='application/json'):
        if kind == 'application/json':
            body = json.dumps(body, ensure_ascii=False, separators=(',',':')).encode('utf-8','replace')
        self.response_headers(code,kind,len(body))
        self.wfile.write(body)

    def response_headers(self,code,kind,size):
        self.send_response(code)
        self.send_header('Content-Type', kind)
        self.send_header('Content-Length', str(size))
        self.send_header('Cache-Control', 'no-store')
        self.send_header('Referrer-Policy', 'no-referrer')
        self.send_header('X-Frame-Options', 'SAMEORIGIN' if kind.startswith('text/html') and urlsplit(self.path).path in ('/ocr/index.html','/device-tab') else 'DENY')
        self.send_header('X-Content-Type-Options', 'nosniff')
        self.end_headers()

    def authorized(self, query):
        app = self.server.app
        if self.headers.get('Host') != self.server.authority:
            return False
        origin = self.headers.get('Origin')
        if origin and origin != 'http://' + self.server.authority:
            return False
        supplied = self.headers.get('X-Mirror-Token') or query.get('token', [''])[0]
        return supplied.isascii() and secrets.compare_digest(supplied, app.token)

    def mcp_request(self, post):
        access = self.server.app.access
        public = urlsplit(self.path).path == '/agent/mcp'
        origin = self.headers.get('Origin')
        if self.headers.get('Host') != self.server.authority or origin not in (None, 'http://' + self.server.authority):
            self.reply(403, {'error': 'Invalid host or origin'})
            return
        authorization = self.headers.get('Authorization', '').encode('utf-8')
        expected = ('Bearer ' + self.server.app.token).encode('ascii')
        control = self.server.app.control_token
        limited_token = access.http if public else access.lite
        limited = bool(limited_token and secrets.compare_digest(authorization,('Bearer '+limited_token).encode('ascii')))
        if public and (origin is not None or not limited):
            self.reply(403, {'error':'Local read-only MCP token required'})
            return
        if not (limited or secrets.compare_digest(authorization, expected) or
                (control and secrets.compare_digest(authorization, ('Bearer ' + control).encode('ascii')))):
            self.reply(403, {'error': 'MCP token required'})
            return
        if not post:
            self.reply(405, {'error': 'Use POST for MCP'})
            return
        version = self.headers.get('MCP-Protocol-Version')
        if version is not None and version not in PROTOCOL_VERSIONS:
            self.reply(400, {'error': 'Unsupported MCP protocol version'})
            return
        try:
            size = int(self.headers.get('Content-Length', '0'))
            if not 0 < size <= 131072:
                raise ValueError('Invalid MCP request size')
            self.connection.settimeout(10)
            request = json.loads(self.rfile.read(size))
            if not isinstance(request, dict):
                raise ValueError('Expected a JSON-RPC object')
        except (ValueError, RecursionError, OSError) as exc:
            self.reply(400, {'error': str(exc)})
            return
        params = request.get('params') or {}
        start = time.monotonic()
        try:
            if limited:
                result = agent_access.dispatch(self.server.app,request)
            elif request.get('method')=='tasks/cancel':
                parallel.cancel(params.get('key'))
                result = dict(jsonrpc='2.0',id=request.get('id'),result={})
            elif request.get('method')=='tools/call' and isinstance(params,dict):
                app = self.server.app.resolve(params.get('_window','main'))
                name = params.get('name')
                write = name in mirror_mcp.WRITES and name not in mirror_mcp.PROFILE_QUERIES and name!='mirror_stop_script'
                with parallel.request(app,params,write):
                    result = dispatch_mcp(app, request)
            else:
                result = dispatch_mcp(self.server.app, request)
        except (ValueError,TypeError,AttributeError) as exc:
            result = dict(jsonrpc='2.0',id=request.get('id'),result=mirror_mcp.text_result(dict(error=str(exc)),True))
        if request.get('method')=='tools/call' and isinstance(params,dict):
            access.record(params.get('name'),start,result)
        if result is None:
            self.reply(202, b'', 'text/plain')
        else:
            self.reply(200, result)

    def do_GET(self):
        url = urlsplit(self.path)
        if url.path in ('/mcp','/agent/mcp'):
            self.mcp_request(post=False)
            return
        query = parse_qs(url.query)
        if self.headers.get('Host') != self.server.authority:
            self.reply(403, {'error': 'Invalid host'})
            return
        if url.path in OCR_FILES:
            path = ROOT / 'ocr-lab' / url.path[len('/ocr/'):]
            if not path.is_file():
                self.reply(404, {'error': '请运行 python3 ocr-lab/prepare.py'})
                return
            with path.open('rb') as asset:
                self.response_headers(200,OCR_FILES[url.path],os.fstat(asset.fileno()).st_size)
                try:
                    shutil.copyfileobj(asset,self.wfile,128*1024)
                except (BrokenPipeError,ConnectionResetError):
                    pass
            return
        if url.path=='/messages.js':
            locale=json.dumps(self.server.app.language)
            system=json.dumps(self.server.app.system_language)
            script=(f'window.mirrorLanguage={locale};window.mirrorSystemLanguage={system};'
                    'window.mirrorMessages=').encode()+localization.CATALOG.read_bytes()
            return self.reply(200,script,'text/javascript; charset=utf-8')
        if url.path=='/tabs':
            return self.reply(200,(WEB/'tabs.html').read_bytes(),'text/html; charset=utf-8')
        if url.path in ('/','/device-tab'):
            return self.reply(200,(WEB/'index.html').read_bytes(),'text/html; charset=utf-8')
        if url.path in ('/language.js','/stream.js','/setup.js','/studio.js','/profile.js','/replay.js','/realtime.js','/agents.js','/assertions.js','/vision.js','/observe.js','/app.js',
                        '/lan.js','/keys.js','/privacy.js','/links.js','/diagnostics.js','/style.css'):
            kind = 'text/css' if url.path.endswith('.css') else 'text/javascript'
            return self.reply(200,(WEB/url.path[1:]).read_bytes(),kind)
        if not self.authorized(query):
            self.reply(403, {'error': '会话令牌无效'})
            return
        try:
            app = self.server.app.resolve(self.headers.get('X-Mirror-Window','main'))
        except ValueError as exc:
            return self.reply(404,dict(error=str(exc)))
        if url.path == '/notices':
            self.reply(200,dict(mit=(ROOT/'LICENSE').read_text(),
                apache=(ROOT/'vendor/scrcpy/NOTICE').read_text()+'\n'+(ROOT/'vendor/scrcpy/LICENSE').read_text(),
                onnx=(ROOT/'vendor/ONNX-LICENSE.txt').read_text()))
        elif url.path == '/diagnostics':
            session = app.session
            queues = session.queue_stats() if session else {}
            case=None
            if session and not session.closed:
                with session.frame_lock:
                    case=next(reversed(session.running_cases.values()),session.last_case)
            profile_id = None
            profile = app.profile
            if profile:
                try:
                    profile.check()
                    profile_id = profile.id
                except PermissionError:
                    pass
            self.reply(200, {'profile_id':profile_id,'grants':app.grants.snapshot(),**app.diagnostics.snapshot(since=query.get('since',[None])[0]), 'occupied':app.occupied_devices(), 'case':case, 'queues':queues, 'window_id':app.window_id, 'python_script': str(app.python_path) if app.python_path else None,
                             'python_workdir': str(app.python_workdir) if app.python_workdir else None})
        elif url.path in ('/ocr/setup','/mcp/setup'):
            ocr = dict(enabled=bool(app.ocr_token),command=sys.executable,args=['-B',str(ROOT/'ocr_mcp.py')])
            self.reply(200, ocr if url.path=='/ocr/setup' else dict(stdio=app.mcp_setup,ocr=ocr if app.ocr_token else None))
        elif url.path == '/agent/info':
            access=self.server.app.access
            self.reply(200,dict(enabled=bool(access.http),stats=access.stats(),
                               guide=(ROOT/'AGENT-GUIDE.md').read_text(encoding='utf-8')))
        elif url.path == '/diagnostics/export':
            self.reply(200, public_report(app.diagnostics.snapshot(limit=1500)))
        elif url.path in ('/devices', '/lan-devices'):
            try:
                if url.path == '/lan-devices':
                    found=self.server.app.discover_devices()
                    return self.reply(200,dict(found,rows=app.available_rows(found['rows'])))
                devices = app.devices()
                lan.remember_devices(devices)
                self.reply(200, app.available_rows(devices))
            except Exception as exc:
                self.reply(500, {'error': str(exc)})
        elif url.path == '/secondary-stream':
            parent = app.session
            if parent is None or parent.closed or query.get('session') != [parent.id]:
                return self.reply(409, {'error':'投屏已结束'})
            with parent.aux_lock:
                child = parent.aux
                if not child or query.get('id') != [child.id] or parent.aux_claimed:
                    return self.reply(409, {'error':'副屏会话已失效'})
                parent.aux_claimed = True
            try:
                self.send_response(200)
                self.send_header('Content-Type','application/octet-stream')
                self.send_header('Cache-Control','no-store')
                self.end_headers()
                self.connection.settimeout(4)
                for packet,_ in packets(child.video,12*1024*1024):
                    if parent.closed or child.closed:
                        break
                    child.frame_count += 1
                    self.wfile.write(packet)
                    self.wfile.flush()
            except (OSError,ValueError):
                pass
            finally:
                parent.drop_secondary(child)
        elif url.path == '/stream':
            try:
                self.stream(app, query.get('serial', [''])[0], query.get('client_id',[''])[0],
                            int(query.get('owner_revision',['-1'])[0]))
            except (PermissionError, ValueError) as exc:
                self.reply(403, {'error': str(exc)})
        else:
            self.reply(404, {'error': 'Not found'})

    def stream(self, app, serial, client_id, revision):
        with app.diagnostics.input_lock, app.window_lock, app.lock:
            app.diagnostics.require_owner(dict(client_id=client_id,owner_revision=revision))
            if app.selection and app.selection!=serial:
                raise ValueError('选中的设备已变化，请重新选择')
            app.check_device(serial)
            if app.connecting:
                raise ValueError('正在连接局域网设备，请稍后启动投屏')
            if app.closing:
                raise ValueError('设备窗口正在关闭')
            if app.session:
                raise ValueError('已有投屏会话，请先停止')
            session = Session(app, serial)
            session.client_id = client_id
            app.session = session
        started = False
        try:
            if serial not in [d['serial'] for d in app.devices() if d['state'] == 'device']:
                raise ValueError('设备未连接或尚未授权')
            identity=lan.physical_id(app.adb,serial)
            with app.diagnostics.input_lock, app.window_lock:
                app.diagnostics.require_owner(dict(client_id=client_id,owner_revision=revision))
                if session.closed or app.closing or app.session is not session:
                    raise ValueError('投屏已取消')
                app.bind_device(serial,identity)
                app.grants.entries.clear()
            meta = session.start()
            self.send_response(200)
            self.send_header('Content-Type', 'application/octet-stream')
            self.send_header('Cache-Control', 'no-store')
            self.send_header('X-Mirror-Session', session.id)
            self.end_headers()
            started = True
            self.connection.settimeout(5)
            encoded = json.dumps(meta).encode()
            self.wfile.write(struct.pack('>I', len(encoded)) + encoded)
            self.wfile.flush()
            for packet,received in packets(session.video,16*1024*1024):
                if session.closed:
                    break
                flags = struct.unpack_from('>Q',packet)[0]
                session.recorder.feed(flags, packet[20:])
                if not flags & (1 << 63):
                    with session.frame_lock:
                        if not session.frame_count:
                            session.stage('投屏中')
                        session.frame_count += 1
                        session.last_frame_ms = received
                        session.last_pts_us = flags & ((1 << 62) - 1)
                self.wfile.write(packet)
                self.wfile.flush()
        except Exception as exc:
            error = session.start_error(str(exc)) if session.proc and not started and not isinstance(exc, RuntimeError) else exc
            if not session.closed:
                session.stream_error = f'{session.phase}失败：{error}'
            if not started:
                self.reply(500, {'error': session.stream_error or '连接已取消'})
        finally:
            try:
                session.close()
                app.last_stream = session.telemetry()
            finally:
                with app.diagnostics.input_lock, app.window_lock, app.lock:
                    if app.session is session:
                        app.session = None
                        app.release_selection()

    def recording_action(self, name, event=None, app=None):
        app = app or self.server.app
        with app.diagnostics.input_lock:
            session = app.session
            owner = app.diagnostics.owner
            if name == 'mirror_record_status':
                stream = session.telemetry() if session else app.last_stream
                return dict(mode=owner['mode'], connected=bool(session and not session.closed),
                            **((stream or {}).get('recording') or {'active': False}))
            if not session or session.closed:
                raise ValueError('请先启动投屏')
            with session.lock:
                if session.closed:
                    raise ValueError('投屏已断开')
                if event is not None:
                    app.diagnostics.require_owner(event)
                    if event.get('session') != session.id:
                        raise ValueError('投屏会话已变化')
                elif owner['mode'] != 'test' or not owner['client_id']:
                    raise PermissionError('请先接管为自动测试')
                if name == 'mirror_record_start':
                    app.grants.require('record')
                    return session.recorder.start('manual' if event is not None else 'codex')
                if name == 'mirror_record_stop':
                    if event is None and session.recorder.source != 'codex':
                        raise PermissionError('不能停止手动录屏')
                    return session.recorder.stop()
                raise ValueError('未知录屏操作')

    def desktop_tool(self, recording=False, action=False):
        start=time.monotonic()
        data=None
        app = self.server.app
        auth = self.headers.get('Authorization', '').encode()
        token = app.actions_token if action else app.record_token if recording else app.ocr_token
        if (not token or self.headers.get('Host') != self.server.authority or
                self.headers.get('Origin') is not None or
                not secrets.compare_digest(auth, ('Bearer ' + token).encode())):
            self.reply(403, {'error': 'Invalid desktop tool token'})
            return
        try:
            size = int(self.headers.get('Content-Length', 0))
            if not 0 < size <= 16384:
                raise ValueError('无效请求大小')
            self.connection.settimeout(10)
            data = json.loads(self.rfile.read(size))
            if not isinstance(data, dict):
                raise ValueError('无效参数')
            app = app.resolve(data.get('_window','main'))
            with parallel.request(app,data,action or (recording and data.get('name')!='mirror_record_status')):
                if recording:
                    if data.get('arguments', {}) != {}:
                        raise ValueError('录屏工具无需参数')
                    result = self.recording_action(data.get('name'),app=app)
                else:
                    result = ocr_mcp.recognize(app, data.get('name'), data.get('arguments', {}), action=action)
            response = ocr_mcp.text_result(result)
        except (OSError, ValueError, KeyError, TypeError) as exc:
            response = ocr_mcp.text_result({'error': str(exc)}, True)
        if isinstance(data,dict):
            self.server.app.access.record(data.get('name'),start,response)
        self.reply(200, response)

    def read_links(self,size):
        if not 0<size<=link_import.MAX_BYTES:
            raise ValueError('文件为空或超过 1 MB，请拆分后再导入')
        kind=self.headers.get('X-Case-Type','txt').lower()
        if kind not in ('xlsx','csv','tsv','txt','md','json','docx'):
            raise ValueError('格式暂不支持，请复制文档文本')
        if not self.import_slots.acquire(blocking=False):
            return self.reply(429,dict(error='其他资料正在解析，请稍后重试'))
        try:
            raw=self.rfile.read(size)
            if len(raw)!=size:
                raise ValueError('文件读取不完整，请重新选择')
            if self.path=='/links/material':
                result=dict(text=link_import.material(kind,raw))
            else:
                result=link_import.parse_cases('cases.'+kind,raw)
        finally:
            self.import_slots.release()
        return self.reply(200,result)

    def do_POST(self):
        if self.path in ('/ocr/read', '/record/mcp', '/actions/mcp'):
            return self.desktop_tool(self.path == '/record/mcp', self.path == '/actions/mcp')
        if urlsplit(self.path).path in ('/mcp','/agent/mcp'):
            self.mcp_request(post=True)
            return
        if not self.authorized(parse_qs(urlsplit(self.path).query)):
            self.reply(403, {'error': '会话令牌无效'})
            return
        record = None
        event = {}
        app = self.server.app
        try:
            size = int(self.headers.get('Content-Length', '0'))
            limit={'/reports/safe':2097152,'/test-action':131072,'/launch-link':131072,'/test-script/start':65536,
                   '/links/check':32768,'/adb-shell':32768}.get(self.path,4096)
            if self.path in ('/links/material','/links/import'):
                return self.read_links(size)
            if self.path == '/ocr/result':
                limit = 524288
            elif self.path == '/snapshot/result':
                limit = 16 * 1024 * 1024 + 4096
            if not 0 < size <= limit:
                raise ValueError('无效请求大小')
            event = json.loads(self.rfile.read(size))
            if not isinstance(event, dict):
                raise ValueError('请求内容须为对象')
            if self.path=='/links/check':
                try:
                    command=launch_command(app.adb,'preview',event.get('package'),event.get('uri'))
                except ValueError as exc:
                    return self.reply(200,dict(error=str(exc)))
                return self.reply(200,dict(command=command[-1]))
            if self.path=='/portable/settings':
                root=self.server.app
                if not getattr(root,'portable',False) or not self.headers.get('X-Mirror-Token'):
                    raise ValueError('仅便携版支持')
                with root.window_lock:
                    if root.editor is None or root.editor.poll() is not None:
                        root.editor=subprocess.Popen([sys.executable,'-B',str(ROOT/'desktop.py'),'--settings'])
                return self.reply(200,{'ok':True})
            if self.path in ('/agent/http','/agent/check'):
                if not self.headers.get('X-Mirror-Token') or self.headers.get('X-Mirror-Window','main')!='main' or not app.control_token:
                    raise ValueError('请从桌面主窗口管理接入')
                if self.path=='/agent/check':
                    profile=event.get('profile')
                    return self.reply(200,agent_access.check(profile,self.server.server_port))
                action=event.get('action')
                with app.access.lock:
                    if action=='enable':
                        app.access.http=secrets.token_urlsafe(32)
                    elif action=='disable':
                        app.access.http=None
                    elif action!='copy' or not app.access.http:
                        raise ValueError('请先启用只读 HTTP')
                    bearer=app.access.http if action=='copy' else None
                return self.reply(200,dict(enabled=bool(app.access.http),token=bearer))
            if self.path=='/windows/open':
                return self.reply(200,dict(window_id=app.open_window()))
            if self.path=='/windows/close':
                with app.window_lock:
                    child = app.resolve(event.get('window_id'))
                    if child is app:
                        raise ValueError('主窗口不能从此入口关闭')
                    child.closing = True
                try:
                    child.shutdown()
                finally:
                    with app.window_lock:
                        app.windows.pop(child.window_id,None)
                return self.reply(200,dict(ok=True))
            app = app.resolve(self.headers.get('X-Mirror-Window','main'))
            diagnostics = app.diagnostics
            if self.path=='/language':
                if not self.headers.get('X-Mirror-Token') or self.headers.get('Origin')!='http://'+self.server.authority:
                    raise PermissionError('Only the local interface can change the language')
                root=self.server.app
                with root.language_lock:
                    localization.save(event.get('language'))
                    root.language=event['language']
                return self.reply(200,{'language':event['language']})
            if self.path=='/reports/safe':
                return self.reply(200,public_report(event.get('report')))
            if self.path=='/speed/start':
                if not self.headers.get('X-Mirror-Token') or self.headers.get('Origin')!='http://'+self.server.authority:
                    raise PermissionError('请从桌面授权代理')
                with diagnostics.input_lock:
                    diagnostics.require_owner(event)
                    current = mirror_mcp.active_session(app)
                    revision = diagnostics.owner['revision']
                    if event.get('session') != current.id or diagnostics.owner['mode'] != 'test':
                        raise PermissionError('请在当前投屏开启自动测试')
                    def valid():
                        return (not app.closing and app.session is current and not current.closed
                                and diagnostics.owner['revision']==revision and diagnostics.owner['mode']=='test')
                    result = app.speed.start(event['ip'],event['peer'],event,valid)
                return self.reply(200,result)
            if self.path=='/permissions':
                if not self.headers.get('X-Mirror-Token') or self.headers.get('Origin')!='http://'+self.server.authority:
                    raise PermissionError('只能在本机界面修改授权')
                return self.reply(200,dict(grants=app.grants.update(event)))
            if self.path == '/devices/select':
                app.select_device(event)
                return self.reply(200,dict(ok=True))
            if self.path == '/lan-connect':
                return self.reply(200, lan.connect(app, event))
            if self.path=='/frame/active':
                session = app.session
                if not session or session.id!=event.get('session'):
                    return self.reply(200,dict(active=False))
                queue = {'ocr':session.ocr,'snapshot':session.screenshots,'observe':session.observations}[event['channel']]
                return self.reply(200,dict(active=queue.active(event['id'])))
            if self.path in ('/observe/next','/observe/result','/ocr/next', '/ocr/result', '/snapshot/next', '/snapshot/result'):
                session = app.session
                is_ocr = self.path.startswith('/ocr/')
                if (is_ocr and not app.ocr_token) or not session or session.closed or session.id != event.get('session'):
                    self.reply(409, {'error': '投屏会话已结束'})
                    return
                queue = session.ocr if is_ocr else session.observations if self.path.startswith('/observe/') else session.snapshots
                if self.path.endswith('/next'):
                    self.reply(200, queue.poll())
                else:
                    self.reply(200, {'accepted': queue.complete(event)})
                return
            if self.path in ('/record/start', '/record/stop'):
                action = 'mirror_record_' + self.path.rsplit('/', 1)[1]
                self.reply(200, self.recording_action(action, event, app))
                return
            if self.path == '/ownership':
                with diagnostics.input_lock:
                    owner = diagnostics.ownership(event)
                    app.test_scripts.cancel()
                    app.cancel_python_script()
                self.reply(200, dict(owner=owner))
                return
            if self.path == '/page-close':
                app.close_page(event)
                self.reply(200, {'ok': True})
                return
            if self.path == '/test-script/start':
                with parallel.request(app,{},True):
                    self.reply(200, app.test_scripts.start(event, event))
                return
            if self.path == '/test-script/status':
                self.reply(200, app.test_scripts.status(event))
                return
            if self.path == '/test-script/stop':
                self.reply(200, app.test_scripts.stop(event, event))
                return
            if self.path == '/python-script':
                with diagnostics.input_lock:
                    diagnostics.require_owner(event)
                    record = diagnostics.begin(event, event.get('serial'), 'python-script', {})
                try:
                    with parallel.request(app,{},True):
                        result = app.run_python_script(event)
                    status = 'timed_out' if result['timed_out'] else 'completed' if result['exit_code'] == 0 else 'failed'
                    result['operation'] = diagnostics.finish(record, status, f"Python 退出码 {result['exit_code']}")
                except (ValueError, OSError, subprocess.SubprocessError) as exc:
                    diagnostics.finish(record, 'failed', str(exc))
                    raise
                self.reply(200, result)
                return
            if self.path == '/test-action':
                name = event.get('tool')
                if not isinstance(name,str) or name not in mirror_mcp.PANEL_TOOLS:
                    raise ValueError('不支持的交互测试操作')
                with parallel.request(app,{},name in mirror_mcp.WRITES - mirror_mcp.PROFILE_QUERIES):
                    response = dispatch_mcp(app, {
                        'jsonrpc': '2.0', 'id': 1, 'method': 'tools/call',
                        'params': {'name': name, 'arguments': event.get('arguments', {})},
                    }, browser_event=event)
                self.reply(200, response)
                return
            if self.path in ('/diagnostics/config', '/diagnostics/mark', '/diagnostics/info', '/diagnostics/apk', '/diagnostics/logcat'):
                methods = {'/diagnostics/config': diagnostics.configure, '/diagnostics/mark': diagnostics.marker,
                           '/diagnostics/info': diagnostics.inspect, '/diagnostics/apk': diagnostics.inspect_apk,
                           '/diagnostics/logcat': diagnostics.read_marks}
                if self.path == '/diagnostics/mark':
                    self.reply(200, methods[self.path](event))
                    return
                record = diagnostics.begin(event, event.get('serial'), self.path.rsplit('/', 1)[-1], {'package': event.get('package')})
                try:
                    result = methods[self.path](event)
                    result['operation'] = diagnostics.finish(record, 'completed', '按需诊断操作完成')
                except Exception as exc:
                    diagnostics.finish(record, 'failed', str(exc))
                    raise
                self.reply(200, result)
                return
            if self.path == '/adb-shell':
                with diagnostics.input_lock:
                    diagnostics.require_owner(event)
                    record = diagnostics.begin(event, event.get('serial'), 'adb-shell', {})
                try:
                    with parallel.request(app,{},True):
                        result = app.audited_device_shell(event, record)
                except Exception as exc:
                    if record['status']=='pending':
                        diagnostics.finish(record,'failed',str(exc))
                    raise
                self.reply(200,result)
                return
            if self.path == '/launch-link':
                plan=None
                if 'steps' in event:
                    plan=link_import.verify_plan(event.get('title'),event['steps'])
                with diagnostics.input_lock:
                    diagnostics.require_owner(event)
                    session=app.session
                    if plan and (not session or session.closed or session.id!=event.get('session')):
                        raise ValueError('发送并验证需要当前设备正在投屏')
                    record = diagnostics.begin(event, event.get('serial'), 'link', dict(package=event.get('package')))
                try:
                    with parallel.request(app,{},True):
                        result = app.launch_link(event)
                        result['operation'] = diagnostics.finish(record, 'adb_returned' if result['ok'] else 'failed', result['output'])
                        if plan and result['ok']:
                            try:
                                diagnostics.require_owner(event)
                                result['report']=mirror_mcp.vision.run_checks(app,session,mirror_mcp.vision.CASE,
                                    plan,mirror_mcp.assertion_tree,min_capture_ms=result['dispatched_ms'])
                            except (ValueError,OSError,subprocess.SubprocessError) as exc:
                                result['verification_error']=str(exc)
                except Exception as exc:
                    if record['status']=='pending':
                        diagnostics.finish(record, 'failed', str(exc))
                    raise
                self.reply(200, result)
                return
            session = app.session
            if not session or event.get('session') != session.id:
                raise ValueError('会话已结束')
            session.last_active = time.monotonic()
            if self.path == '/snapshot/resize':
                version = event.get('geometry_version')
                if type(version) is not int or version <= 0:
                    raise ValueError('无效画面版本')
                with session.frame_lock:
                    session.geometry_version = max(version, session.geometry_version)
                self.reply(200, {'ok': True})
                return
            if self.path == '/heartbeat':
                timing = event.get('timing')
                if isinstance(timing, dict):
                    session.display = dict(sampled_ms=epoch_ms(), **{
                        k: v for k, v in timing.items() if k in (
                            'last_received_ms', 'last_displayed_ms', 'bridge_to_display_ms',
                            'rtt_ms', 'displayed_frames') and type(v) in (int, float) and 0 <= v < 1e15})
                self.reply(200, {'ok': True, **session.key_snapshot()})
                return
            if self.path not in ('/stop', '/control'):
                self.reply(404, {'error': 'Not found'})
                return
            with diagnostics.input_lock:
                diagnostics.require_owner(event, readonly=event.get('type') == 'release-keys')
                script = app.test_scripts.job
                if (self.path=='/control' and diagnostics.owner['mode']=='test' and event.get('type')!='release-keys' and
                        (app.writer.locked() or (script and script['state']=='running'))):
                    raise ValueError('控制任务执行中，请等待完成或切回用户操作')
                if self.path=='/control' and event.get('type')!='release-keys':
                    parallel.allow_input(app)
                if app.capture_case and event.get('type')=='touch' and event.get('action')==0:
                    import regression
                    regression.capture_target(app,session,event,event)
                detail = {k: v for k, v in event.items() if k in ('type', 'key', 'action', 'x', 'y', 'width', 'height')}
                record = diagnostics.begin(event, session.serial, 'stop' if self.path == '/stop' else event.get('type', 'control'), detail)
                try:
                    if self.path == '/stop':
                        app.test_scripts.cancel()
                        session.close()
                    elif event.get('type') == 'touch': record['detail'].update(session.touch_event(event))
                    elif event.get('type') == 'key': session.key_event(event)
                    elif event.get('type') == 'release-keys': session.release_keys()
                    else: raise ValueError('不支持的操作')
                    operation = diagnostics.finish(record, 'sent', '已交给设备控制通道；不代表应用已响应')
                except Exception as exc:
                    diagnostics.finish(record, 'failed', str(exc))
                    raise
            self.reply(200, {'ok': True, **session.key_snapshot(), 'operation': operation})
        except (PermissionError, ValueError, KeyError, RecursionError, OSError, subprocess.SubprocessError) as exc:
            # Closing a stream aborts the window's pending frame polls.
            if (isinstance(exc, (BrokenPipeError, ConnectionResetError))
                    and self.path in ('/observe/next','/observe/result','/snapshot/next', '/snapshot/result', '/ocr/next', '/ocr/result')):
                return
            operation = None
            if isinstance(event, dict) and not self.path.startswith('/links/'):
                diagnostics = app.diagnostics
                if record is None:
                    record = diagnostics.begin(event, event.get('serial'), 'rejected', {'path': urlsplit(self.path).path[:120]})
                    diagnostics.finish(record, 'rejected', str(exc))
                operation = diagnostics.public_record(record)
            self.reply(403 if isinstance(exc, PermissionError) else 400, {'error': str(exc), 'operation': operation})



def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--adb', default=shutil.which('adb'))
    parser.add_argument('--scrcpy', help='scrcpy 安装目录或可执行文件，空缺时使用内置版')
    parser.add_argument('--scrcpy-version', help='单独指定服务端文件时使用的真实版本号')
    parser.add_argument('--scrcpy-server',
                        help='开发调试：指定服务端文件，需搭配 --scrcpy-version')
    parser.add_argument('--port', type=int, default=0)
    parser.add_argument('--serial', default='')
    parser.add_argument('--check-environment', action='store_true')
    parser.add_argument('--portable',action='store_true')
    parser.add_argument('--desktop-ocr', action='store_true', help='启用 Mirror Copilot for Android 只读 OCR')
    parser.add_argument('--no-publish-mcp', action='store_true', help='保留现有插件的 MCP 连接配置')
    parser.add_argument('--autostart', action='store_true')
    parser.add_argument('--python-script', help='允许界面运行的本机 .py 脚本，在启动时读取')
    parser.add_argument('--python-workdir', help='Python 脚本的工作目录，默认使用脚本所在目录')
    args = parser.parse_args()
    if not args.adb:
        parser.error('请指定有效的 ADB 路径')
    try:
        server_path, server_version = resolve_scrcpy(args.scrcpy, args.scrcpy_server, args.scrcpy_version)
        if args.check_environment:
            version = subprocess.run([args.adb, 'version'], capture_output=True, text=True, check=True, timeout=4)
            if 'Android Debug Bridge' not in version.stdout:
                raise ValueError('请选择正确的 adb 可执行文件')
            lines=version.stdout.splitlines()
            package=next((line.split('-',1)[0][8:] for line in lines if line.startswith('Version ')), '')
            print('OK Python ' + sys.version.split()[0] + ' · ' + lines[0] + (' ('+package+')' if package else '') + ' · scrcpy ' + server_version)
            return
        app = App(args.adb, server_path, server_version, args.python_script, args.serial, args.python_workdir)
    except (ValueError, OSError, subprocess.SubprocessError) as exc:
        parser.exit(2, 'MIRROR_ERROR=' + str(exc) + '\n')
    app.portable=args.portable
    app.editor=None
    server = ThreadingHTTPServer(('127.0.0.1', args.port), Handler)
    server.daemon_threads = True
    server.app = app
    server.authority = '127.0.0.1:' + str(server.server_port)
    if args.desktop_ocr:
        ocr_mcp.publish(server.server_port,server.app.access.lite,'lite.json')
        server.app.control_token = secrets.token_urlsafe(32)
        ocr_mcp.publish(server.server_port, server.app.control_token, 'control.json')
        server.app.mcp_setup = {'command': sys.executable, 'args': ['-B', str(ROOT / 'copilot_mcp.py')]}
        server.app.ocr_token = secrets.token_urlsafe(32)
        ocr_mcp.publish(server.server_port, server.app.ocr_token)
        server.app.actions_token = secrets.token_urlsafe(32)
        ocr_mcp.publish(server.server_port, server.app.actions_token, 'actions.json')
        server.app.record_token = secrets.token_urlsafe(32)
        ocr_mcp.publish(server.server_port, server.app.record_token, 'record.json')
    try:
        if not args.no_publish_mcp and not args.desktop_ocr:
            server.app.control_token = secrets.token_urlsafe(32)
            server.app.mcp_setup = publish_mcp_connection(server.server_port, server.app.control_token)
    except OSError:
        pass  # The session-specific HTTP setup remains available.
    from urllib.parse import urlencode
    print('MIRROR_URL=http://' + server.authority + '/#' + urlencode(dict(token=server.app.token, serial=args.serial, autostart='1' if args.autostart else '0')), flush=True)
    def reap_idle():
        while True:
            time.sleep(5)
            with app.window_lock:
                windows = list(app.windows.values())
            for window in windows:
                window.grants.expire()
                session = window.session
                if session and session.phase in ('等待首帧','投屏中') and time.monotonic() - session.last_active > 25:
                    session.close()
    threading.Thread(target=reap_idle, daemon=True).start()
    def terminate(signum, frame):
        raise KeyboardInterrupt
    signal.signal(signal.SIGTERM, terminate)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        for window in list(app.windows.values()):
            window.shutdown()
        server.server_close()


if __name__ == '__main__':
    main()
