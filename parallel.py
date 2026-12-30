"""Per-request cancellation and per-window automatic input isolation."""
from contextlib import contextmanager
import re
import threading
import time

_local = threading.local()
_lock = threading.Lock()
_active = {}
_early = {}


def cancel(key):
    if not isinstance(key, str) or not re.fullmatch('[0-9a-f]{32}', key):
        raise ValueError('无效任务')
    with _lock:
        if key in _active:
            _active[key].set()
        else:
            # Cancellation can overtake a request on a separate HTTP connection.
            if len(_early) >= 256:
                _early.pop(next(iter(_early)))
            _early[key] = time.monotonic()+30


def checkpoint():
    job = getattr(_local, 'job', None)
    if job:
        event, deadline = job
        if event.is_set():
            raise ValueError('任务已取消')
        if time.monotonic() >= deadline:
            raise ValueError('任务已超时')


def allow_input(app):
    job = getattr(app,'profile',None)
    if (job and 'regression' in job.data and job.data['state']=='running'
            and app.diagnostics.owner['revision']==job.event['owner_revision']):
        raise ValueError('回归任务运行中，请先停止或等待完成')


@contextmanager
def request(app, params, write=False):
    key = params.get('_task')
    event = threading.Event()
    if key is not None:
        if not isinstance(key, str) or not re.fullmatch('[0-9a-f]{32}', key):
            raise ValueError('无效任务')
        # Older macOS Python builds use process-local monotonic clock origins.
        budget = params.get('_budget')
        if type(budget) not in (int,float) or not 0 < budget <= 300:
            raise ValueError('无效任务期限')
        with _lock:
            if key in _active:
                raise ValueError('重复任务')
            if _early.pop(key,0) > time.monotonic():
                event.set()
            _active[key] = event
        _local.job = event, time.monotonic()+budget
    held = False
    try:
        checkpoint()
        expected = params.get('_expected_session')
        if expected is not None:
            current=app.session
            if not current or current.closed or current.id!=expected:
                raise ValueError('目标设备会话已切换，请重新选择')
        if write:
            # A second writer cannot safely replay an action after a page change.
            held = app.writer.acquire(blocking=False)
            if not held:
                raise ValueError('该设备有控制任务正在执行，本次未发送')
            with app.diagnostics.input_lock:
                allow_input(app)
                if app.closing or app.python_process is not None:
                    raise ValueError('窗口正在关闭或脚本运行中，本次未发送')
                session = app.session
                if session and (session.active_touch or session.pressed_keys):
                    raise ValueError('设备仍有触控或按键按下，本次未发送')
                script = app.test_scripts.job
                if script and script['state']=='running':
                    raise ValueError('该设备正在执行临时指令，本次未发送')
        yield
    finally:
        if held:
            app.writer.release()
        if key is not None:
            _local.job = None
            with _lock:
                _active.pop(key, None)
