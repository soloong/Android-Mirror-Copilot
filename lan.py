"""Passive LAN discovery and explicit ADB connections. No subnet or port probes."""
from concurrent.futures import ThreadPoolExecutor
import ipaddress
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import threading
import time

from mcp_stdio import MCP_DIRECTORY

if os.environ.get('ANDROID_MIRROR_SMOKE') == '1':
    MCP_DIRECTORY = MCP_DIRECTORY / 'smoke'

_RANGES = tuple(ipaddress.ip_network(net) for net in
                ('10.0.0.0/8', '172.16.0.0/12', '192.168.0.0/16', '169.254.0.0/16'))
_history_lock = threading.Lock()


def address(value):
    if not isinstance(value, str):
        return None
    host, sep, port = value.strip().partition(':')
    try:
        ip = ipaddress.IPv4Address(host)
    except ValueError:
        return None
    if not any(ip in net and ip not in (net.network_address, net.broadcast_address) for net in _RANGES):
        return None
    if sep and (not re.fullmatch('[0-9]{1,5}', port) or not 1 <= int(port) <= 65535):
        return None
    return str(ip) + (':' + str(int(port)) if sep else '')


def history(connected=(), *, recent=None):
    """Keep successful explicit connections first. Refreshes do not reorder them."""
    path = MCP_DIRECTORY / 'lan-history.json'
    with _history_lock:
        try:
            data = json.loads(path.read_text(encoding='utf-8'))
        except (OSError, ValueError):
            data = []
        old = data if isinstance(data, list) else []
        rows = [address(item) for item in [recent, *old, *connected]]
        entries = list(dict.fromkeys(s for s in rows if s and ':' in s))[:30]
        if entries != old:
            temp = None
            try:
                path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
                with tempfile.NamedTemporaryFile(mode='w', dir=path.parent, delete=False) as out:
                    temp = Path(out.name)
                    json.dump(entries, out)
                temp.replace(path)
            except OSError:
                if temp:
                    try:
                        temp.unlink(missing_ok=True)
                    except OSError:
                        pass
        return entries


def remember_devices(devices):
    return history(d['serial'] for d in devices if d['state']=='device')


def devices(adb, timeout=10):
    result = subprocess.run([adb, 'devices', '-l'], capture_output=True, text=True,
                            errors='replace', check=True, timeout=timeout)
    rows = []
    for line in result.stdout.splitlines()[1:]:
        fields = line.split()
        if len(fields) >= 2:
            props = dict(f.split(':', 1) for f in fields[2:] if ':' in f)
            rows.append(dict(serial=fields[0], state=fields[1], model=props.get('model', fields[0])))
    return rows


def neighbors(platform, lines):
    for line in lines:
        parts = line.split()
        if platform == 'darwin':
            match = re.search(r'\(([0-9.]+)\) at (\S+) on ', line)
            if not match or 'permanent' in parts:
                continue
            host, mac = match.groups()
        elif platform == 'win32' and len(parts) >= 3:
            host, mac = parts[:2]
        elif platform.startswith('linux') and len(parts) >= 6:
            if parts[2] not in ('0x2','0x6'):
                continue
            host, mac = parts[0], parts[3]
        else:
            continue
        if not re.fullmatch(r'(?:[a-fA-F0-9]{1,2}[:-]){5}[a-fA-F0-9]{1,2}', mac):
            continue
        octets = [int(o,16) for o in re.split('[:-]',mac)]
        if not any(octets) or octets[0] & 1:
            continue
        ip = address(host)
        if ip and ':' not in ip:
            yield ip


def read_neighbors():
    if sys.platform.startswith('linux'):
        lines = Path('/proc/net/arp').read_text(errors='replace').splitlines()
    else:
        command = ['/usr/sbin/arp','-an'] if sys.platform=='darwin' else [
            str(Path(os.environ.get('SystemRoot', r'C:\Windows')) / 'System32' / 'arp.exe'), '-a']
        lines = read_lines(command)
    return list(neighbors(sys.platform, lines))


def read_lines(command):
    return subprocess.run(command, capture_output=True, text=True, errors='replace',
                          check=True, timeout=4).stdout.splitlines()


def services(lines):
    for line in lines:
        parts = line.rsplit(None, 2)
        if len(parts)!=3 or parts[1].rstrip('.') not in ('_adb._tcp','_adb-tls-connect._tcp'):
            continue
        serial = address(parts[2])
        if serial and ':' in serial:
            yield serial, parts[0], (parts[0]+'.'+parts[1]).rstrip('.')


def discover(adb):
    warnings = []
    # Independent local sources. A slow or unavailable ADB must not hide cached rows.
    with ThreadPoolExecutor(max_workers=3) as pool:
        jobs = [pool.submit(devices, adb, 4), pool.submit(read_lines, [adb,'mdns','services']),
                pool.submit(read_neighbors)]
        values = []
        for label, job in zip(('ADB 设备列表','ADB mDNS','局域网邻居缓存'), jobs):
            try:
                values.append(job.result())
            except (OSError, subprocess.SubprocessError):
                warnings.append(label+'不可用')
                values.append([])
    current, mdns, hosts = values
    rows = {d['serial']:dict(d,source='已连接') for d in current if d['state']=='device'}
    aliases = {s.rstrip('.') for s in rows}
    seen = set()
    for serial, model, alias in services(mdns):
        if alias in aliases:
            seen.add(serial)
        else:
            rows.setdefault(serial, dict(serial=serial,source='ADB 服务',model=model))
    for serial in remember_devices(current):
        if serial not in seen:
            rows.setdefault(serial,dict(serial=serial,source='历史记录'))
    known = {s.partition(':')[0] for s in set(rows)|seen}
    for host in hosts:
        if host not in known:
            rows.setdefault(host,dict(serial=host,source='局域网 · 未验证'))
    return dict(rows=list(rows.values()),warnings=warnings)


def network_serial(serial):
    return ':' in serial or '._adb' in serial


def physical_id(adb, serial):
    # USB ADB serials normally match ro.serialno. Resolve alternate network transports
    # only on explicit selection/start, never during discovery or while holding a lock.
    if not network_serial(serial):
        return serial
    try:
        value=subprocess.run([adb,'-s',serial,'shell','getprop','ro.serialno'],
                             timeout=2,capture_output=True,check=True).stdout.decode().strip()
    except (OSError,subprocess.SubprocessError,UnicodeError):
        return None
    return value if re.fullmatch(r'[A-Za-z0-9._-]{4,128}',value) and value.lower() not in (
        'unknown','null','0123456789abcdef') and value.strip('0') else None


def connect(app, event):
    target = address(event.get('address'))
    if not target:
        raise ValueError('请输入局域网 IPv4 地址，端口可选，范围 1–65535')
    serial = target if ':' in target else target+':5555'
    # Reserve just this window and endpoint. Never wait for ADB under an input lock.
    with app.diagnostics.input_lock, app.window_lock:
        app.diagnostics.require_owner(event)
        app.check_device(serial)
        if app.closing or app.session or app.connecting:
            raise ValueError('当前窗口正在连接或投屏，请稍后重试或新建窗口')
        process = subprocess.Popen([app.adb,'connect',target],stdin=subprocess.DEVNULL,
                                   stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,errors='replace')
        app.connecting = serial
    try:
        try:
            output = process.communicate(timeout=10)[0].strip()
        except subprocess.TimeoutExpired:
            process.kill()
            process.communicate()
            raise ValueError('连接超时，请检查地址、端口和设备授权')
        deadline = time.monotonic()+3
        while True:
            remaining = deadline-time.monotonic()
            if remaining <= 0:
                break
            current = devices(app.adb, remaining)
            state = next((d['state'] for d in current if d['serial']==serial), None)
            if state=='device':
                identity=physical_id(app.adb,serial)
                with app.diagnostics.input_lock, app.window_lock:
                    app.diagnostics.require_owner(event)
                    if app.closing or app.session:
                        raise ValueError('当前窗口状态已变化，请刷新设备')
                    app.bind_device(serial,identity)
                history(recent=serial)
                return dict(serial=serial, devices=app.available_rows(current))
            if state=='unauthorized':
                raise ValueError('请在设备上确认 ADB 授权，再刷新列表')
            if process.returncode or 'failed' in output.lower() or 'cannot' in output.lower():
                break
            time.sleep(.2)
        raise ValueError('设备尚未就绪，请确认 ADB 端口和授权。'+output[:200])
    finally:
        with app.window_lock:
            app.connecting = None
