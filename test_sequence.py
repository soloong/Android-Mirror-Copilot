"""Execute temporary test instructions against the current Mirror Copilot for Android device."""
import json
import re
import secrets
import threading

from mirror_mcp import active_session, call_tool


MARKER = re.compile(r'WM-[a-f0-9]+-[0-9]{6,}')


def parse_commands(script):
    if not isinstance(script, str) or len(script) > 8000 or '\x00' in script:
        raise ValueError('临时指令最多 8000 字，不能包含空字符')
    steps = []
    for line_number, line in enumerate(script.splitlines(), 1):
        parts = line.strip().split(maxsplit=1)
        if not parts or parts[0].startswith('#'):
            continue
        name = parts[0]
        value = parts[1] if len(parts) == 2 else ''
        try:
            if name == 'keys':
                if not re.fullmatch(r'[0-9]+(?:[\s,，]+[0-9]+)*', value):
                    raise ValueError('请输入用空格或逗号分隔的 KeyCode')
                value = [int(key) for key in re.split(r'[\s,，]+', value)]
                if len(value) > 32 or any(key > 1000 for key in value):
                    raise ValueError('每行最多 32 个 KeyCode，范围为 0–1000')
            elif name == 'wait':
                if not re.fullmatch(r'[0-9]{1,4}', value) or int(value) > 5000:
                    raise ValueError('等待时间须为 0–5000 毫秒')
                value = int(value)
            elif name in ('focus', 'tree', 'mark'):
                if len(value) > 200:
                    raise ValueError('参数最多 200 字')
            elif name == 'log':
                if value and not MARKER.fullmatch(value):
                    raise ValueError('请输入日志标记编号，或留空使用最近标记')
            elif name == 'adb':
                if not re.fullmatch(r'shell[ \t]+.+', value) or len(value) > 3000:
                    raise ValueError('设备命令须写为 adb shell …，最多 3000 字')
            else:
                raise ValueError('未知指令 ' + name)
        except ValueError as exc:
            raise ValueError(f'第 {line_number} 行：{exc}') from exc
        steps.append((line_number, name, value))
    if not 1 <= len(steps) <= 20:
        raise ValueError('请输入 1–20 条测试指令')
    return steps


class TestScriptRunner:
    def __init__(self, app):
        self.app = app
        self.lock = app.diagnostics.input_lock
        self.job = None
        self.recent = {}

    def check_target(self, event):
        diagnostics = self.app.diagnostics
        diagnostics.require_owner(event)
        if diagnostics.owner['mode'] != 'test':
            raise PermissionError('请先接管为自动测试')
        session = active_session(self.app)
        if event.get('session') != session.id or event.get('serial') != session.serial:
            raise ValueError('投屏设备或会话已变化')

    def start(self, event, args):
        steps = parse_commands(args.get('script'))
        interval = args.get('interval_ms', 250)
        marker = args.get('marker_id', '')
        if type(interval) is not int or not 0 <= interval <= 500:
            raise ValueError('按键间隔须为 0–500 毫秒')
        if not isinstance(marker, str) or (marker and not MARKER.fullmatch(marker)):
            raise ValueError('日志标记编号无效')
        with self.lock:
            self.check_target(event)
            if any(name=='adb' for _,name,_ in steps):
                self.app.grants.require('shell')
            if self.app.closing or (self.job and self.job['state'] == 'running'):
                raise ValueError('服务正在停止或已有一组临时指令正在执行')
            job = dict(id=secrets.token_hex(12), event=event.copy(), state='running', line=None,
                       marker_id=marker, results=[], error=None, stop=threading.Event())
            self.job = job
            self.recent[job['id']] = job
            if len(self.recent) > 3:
                del self.recent[next(iter(self.recent))]
            threading.Thread(target=self.run, args=(job, steps, interval), daemon=True).start()
            return {'run_id': job['id']}

    def lookup(self, args):
        run_id = args.get('run_id')
        if not isinstance(run_id, str) or run_id not in self.recent:
            raise ValueError('临时指令记录不存在')
        return self.recent[run_id]

    def status(self, args):
        offset = args.get('from_step', 0)
        if type(offset) is not int or not 0 <= offset <= 20:
            raise ValueError('结果偏移须为 0–20')
        with self.lock:
            job = self.lookup(args)
            return dict(state=job['state'], line=job['line'], marker_id=job['marker_id'],
                        error=job['error'], next_step=len(job['results']), results=job['results'][offset:])

    def stop(self, event, args):
        with self.lock:
            job = self.lookup(args)
            self.app.diagnostics.require_owner(event)
            if any(job['event'][key] != event.get(key) for key in ('client_id', 'owner_revision', 'session')):
                raise PermissionError('运行中指令的控制权已变化')
            job['stop'].set()
            return {'state': job['state']}

    def cancel(self):
        with self.lock:
            if self.job:
                self.job['stop'].set()

    def run(self, job, steps, interval):
        state, error = 'completed', None
        try:
            for line, name, value in steps:
                with self.lock:
                    if job['stop'].is_set():
                        break
                    job['line'] = line
                    self.check_target(job['event'])
                result = self.run_step(job, name, value, interval)
                with self.lock:
                    if name == 'mark':
                        job['marker_id'] = result['operation']['id']
                    job['results'].append(dict(line=line, name=name, result=result))
        except Exception as exc:
            state, error = 'failed', str(exc)
        finally:
            with self.lock:
                job['state'] = 'cancelled' if job['stop'].is_set() else state
                job['error'] = error

    def run_step(self, job, name, value, interval):
        event = job['event']
        if name == 'wait':
            stopped = job['stop'].wait(value / 1000)
            return {'milliseconds': value, 'interrupted': stopped}
        if name == 'adb':
            result = self.app.audited_device_shell({**event, 'command': value})
            if result['timed_out'] or result['exit_code'] != 0:
                reason = 'ADB 超时' if result['timed_out'] else f"ADB 退出码 {result['exit_code']}"
                raise ValueError(f"{reason}\n{result['output']}")
            return result

        if name == 'keys':
            tool, args = 'mirror_press_keys', {'keys': value, 'interval_ms': interval}
        elif name in ('focus', 'tree'):
            tool = 'mirror_ui_state'
            args = {'source': 'activity_views' if name == 'focus' else 'auto', 'contains': value}
        elif name == 'mark':
            tool, args = 'mirror_mark', {'label': value or '交互测试'}
        else:
            marker = value or job['marker_id']
            if not marker:
                raise ValueError('请先打日志标记或提供标记编号')
            tool, args = 'mirror_read_log', {'marker_id': marker, 'lines': 2000}
        response = call_tool(self.app, tool, args, browser_event=event)
        result = json.loads(response['content'][0]['text'])
        if response.get('isError'):
            sent = f"已发送 {result['sent']} 键。" if 'sent' in result else ''
            raise ValueError(sent + result['error'])
        if name == 'mark' and result['marker'] != 'written':
            raise ValueError(f"日志标记写入失败：{result['marker']}")
        return result
