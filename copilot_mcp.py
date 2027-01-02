"""Mirror Copilot for Android stdio router. Each backend authenticates its own calls."""
import json
import sys
import threading
import time
import secrets
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from urllib.request import ProxyHandler, build_opener

import mirror_mcp as core
import ocr_mcp as desktop
from mcp_stdio import NoRedirect, forward

GUIDE = ('Android 实机调试先用 mirror_capabilities 确认设备、控制模式和工具。'
         '多设备先用 mirror_windows 列出窗口，再给每个调用传 window_id，默认 main。'
         '操作录制用 mirror_case_record_start/stop。确认用例与次数后用 mirror_regression_start，查询 profile_status 和 profile_report。未设置断言不能认定功能通过。'
         '应用性能用 mirror_runtime 或 mirror_profile_start/status/report，需自动测试和 Shell。未经明确授权不得归档或录制 Perfetto。'
         '并发读取可用 mirror_tasks 查看本客户端任务和 mirror_cancel 请求取消。单设备控制请等待前一操作完成。'
         + desktop.INSTRUCTIONS + desktop.ACTION_GUIDE +
         '按键或触控后截图用 after_operation。截图坐标传 screenshot_id 自动换算。精测用 mode=png。'
         '测量彩色高亮框用 mirror_visual_focus，等待视觉条件用 mirror_wait_visual，输入后耗时用 mirror_response，主副屏对比用 mirror_sync_displays，OCR、控件树和像素可组合为 mirror_run_case 只读断言。像素比较和存帧用 mirror_compare，查颜色用 mirror_find_color，原尺寸找图用 mirror_find_image。综合页面检查用 mirror_inspect。自动测试精确点击唯一文字用 mirror_click_text。连续查看副屏前可用 mirror_preheat。副屏截屏用 mirror_display_screenshot，不带参数先列屏。'
         '用户已开启变化回看时，短暂弹窗和轨迹用 mirror_timeline。明确授权的多步导航验证用 mirror_sequence，失败停止，先检查 results。卡顿先查 mirror_diagnose。等画面变化用 mirror_observe，授权的按键或点击与验证合并用 mirror_act_and_verify。'
         '上传用 mirror_push_file，上传和安装另需本机文件传输授权，仅使用用户指定的文件。应用管理先用 mirror_list_apps 确认包名。安装、卸载、清数据需明确确认，启动和强停也需 Shell 授权。输入用 mirror_send_text，中文粘贴会覆盖设备剪贴板。'
         '操作设备、写日志和录屏需用户授权并切到自动测试。')
GROUPS = {'control': core.TOOLS, 'ocr': desktop.TOOLS,
          'actions': desktop.ACTION_TOOLS, 'record': desktop.RECORD_TOOLS}
ROUTES = {item['name']: group for group, items in GROUPS.items() for item in items}
TOOLS = [core.tool('mirror_capabilities', '查看当前投屏、模式、grants 授权剩余秒数和工具。录屏和 Shell 需用户单独授权。'),
         core.tool('mirror_tasks','仅列出本客户端未完成的 MCP 请求及其任务编号。'),
         core.tool('mirror_cancel','请求取消本客户端任务。已发送操作不会撤销，先检查操作记录。',{
             'task_id':{'type':'string'}},('task_id',)),
         *(deepcopy(item) for items in GROUPS.values() for item in items)]
for t in TOOLS[:2]:
    t['annotations'] = {'readOnlyHint': True}
for t in TOOLS:
    if t['name'] not in ('mirror_windows','mirror_tasks','mirror_cancel'):
        t['inputSchema']['properties'].update(
            window_id={'type':'string','default':'main','description':'mirror_windows 返回的窗口编号'},
            task_timeout_ms={'type':'integer','minimum':100,'maximum':300000,'default':180000,
                             'description':'请求协作超时，包含排队等待。独立于工具自身的 timeout_ms。'})
READS = {t['name'] for t in TOOLS if t.get('annotations',{}).get('readOnlyHint')}
OPENER = build_opener(ProxyHandler({}), NoRedirect())


def control(message):
    return forward(OPENER, message, desktop.DIRECTORY / 'control.json')


def handle(message):
    response = {'jsonrpc': '2.0', 'id': message.get('id')}
    method = message.get('method')
    if 'id' not in message:
        return None
    if method == 'tools/list':
        return {**response, 'result': {'tools': TOOLS}}
    if method != 'tools/call':
        reply = core.dispatch(None, message)
        if method == 'initialize' and 'result' in reply:
            reply['result'].update(instructions=GUIDE, serverInfo={
                'name': 'android_copilot', 'title': 'Mirror Copilot for Android', 'version': core.VERSION})
        return reply
    params = message.get('params')
    name = params.get('name') if isinstance(params, dict) else None
    if not isinstance(params,dict) or not isinstance(params.get('arguments',{}),dict):
        return {**response,'error':{'code':-32602,'message':'无效工具参数'}}
    args = params.get('arguments',{}).copy()
    window = args.pop('window_id','main')
    args.pop('task_timeout_ms',None)
    params = dict(params,arguments=args,_window=window)
    message = dict(message,params=params)
    group = ROUTES.get(name) if isinstance(name, str) else None
    if name == 'mirror_capabilities' and params.get('arguments', {}) == {}:
        status = control({**message, 'params': dict(params,name='mirror_status')})
        if status.get('result',{}).get('isError'):
            return status
        live = (json.loads(status['result']['content'][0]['text']) if 'result' in status
                else {'error': status['error']['message']})
        result = core.text_result({'window_id':params['_window'],'current': live, 'instructions': GUIDE,
            'read_only': [t['name'] for t in TOOLS if t.get('annotations', {}).get('readOnlyHint')],
            'client_management':['mirror_cancel'],
            'automatic_test_only': [t['name'] for t in TOOLS if t['name'] not in READS and t['name']!='mirror_cancel']})
    elif name == 'mirror_case_lab':
        from case_lab import review
        try:
            result = core.text_result(review(args, 'android'))
        except ValueError as exc:
            return {**response, 'error': {'code': -32602, 'message': str(exc)}}
    elif group == 'control':
        return control(message)
    elif group:
        result = desktop.handle(message, recording=group == 'record', action=group == 'actions')
    else:
        return {**response, 'error': {'code': -32602, 'message': '未知工具或参数无效'}}
    return {**response, 'result': result}


class Scheduler:
    """One bounded scheduler per stdio connection. JSON-RPC ids are client-local."""
    def __init__(self):
        self.lock = threading.Lock()
        self.out = threading.Lock()
        self.jobs = {}
        self.pool = ThreadPoolExecutor(max_workers=12)
        self.management = ThreadPoolExecutor(max_workers=2)

    def emit(self, reply):
        if reply is not None:
            with self.out:
                print(json.dumps(reply,ensure_ascii=False),flush=True)

    def answer(self, ident, value, error=False):
        self.emit(dict(jsonrpc='2.0',id=ident,result=core.text_result(value,error)))

    def run(self, message, job):
        ident = message['id']
        try:
            if job['cancelled'] or job['deadline'] <= time.monotonic():
                raise ValueError('任务已取消或超时，未执行')
            params = dict(message['params'],_task=job['key'],_budget=job['deadline']-time.monotonic())
            reply = handle(dict(message,params=params))
            if job['name'] in READS and job['name']!='mirror_preheat':
                if job['cancelled']:
                    raise ValueError('任务已取消')
                if time.monotonic()>=job['deadline']:
                    raise ValueError('任务已超时')
        except Exception as exc:
            reply = dict(jsonrpc='2.0',id=ident,result=core.text_result(dict(error=str(exc)),True))
        finally:
            with self.lock:
                self.jobs.pop(ident,None)
        if 'result' in reply:
            reply['result']['_meta']={'androidCopilot/taskId':job['id']}
        self.emit(reply)

    def cancel(self, task_id=None, request_id=None):
        with self.lock:
            job = (self.jobs.get(request_id) if request_id is not None else
                   next((j for j in self.jobs.values() if j['id']==task_id),None))
            if not job:
                return False
            if not job['cancelled']:
                job['cancelled'] = True
                self.management.submit(control,dict(jsonrpc='2.0',method='tasks/cancel',id=0,
                                                    params=dict(key=job['key'])))
            return True

    def submit(self,message):
        ident = message.get('id')
        method = message.get('method')
        params = message.get('params',{})
        if method=='notifications/cancelled':
            if type(params.get('requestId')) in (str,int):
                self.cancel(request_id=params['requestId'])
            return
        if 'id' not in message:
            return
        if method!='tools/call':
            return self.emit(handle(message))
        name = params.get('name')
        args = params.get('arguments',{})
        if not isinstance(name,str) or not isinstance(args,dict) or type(ident) not in (int,str):
            raise ValueError('无效调用')
        if name=='mirror_tasks':
            if args:return self.answer(ident,dict(error='任务列表不接收参数'),True)
            with self.lock:
                rows=[dict(task_id=j['id'],name=j['name'],window_id=j['window'],
                           cancelling=j['cancelled'],elapsed_ms=round((time.monotonic()-j['start'])*1000))
                      for j in self.jobs.values()]
            return self.answer(ident,rows)
        if name=='mirror_cancel':
            if set(args)!={'task_id'} or not isinstance(args['task_id'],str):
                return self.answer(ident,dict(error='需要本客户端的任务编号'),True)
            return self.answer(ident,dict(requested=self.cancel(task_id=args['task_id'])))
        timeout = args.get('task_timeout_ms',180000)
        if type(timeout) is not int or not 100<=timeout<=300000:
            return self.answer(ident,dict(error='无效任务期限'),True)
        window = args.get('window_id','main')
        write = name not in READS and name!='mirror_stop_script'
        start = time.monotonic()
        with self.lock:
            if ident in self.jobs or len(self.jobs)>=32:
                return self.answer(ident,dict(error='重复请求编号或队列已满'),True)
            if write and (len(self.jobs)>=12 or any(j['write'] and j['window']==window for j in self.jobs.values())):
                return self.answer(ident,dict(error='控制任务繁忙，本次未发送'),True)
            job = dict(id=secrets.token_hex(8),key=secrets.token_hex(16),window=window,
                       write=write,name=name,start=start,deadline=start+timeout/1000,cancelled=False)
            self.jobs[ident] = job
        self.pool.submit(self.run,message,job)

    def serve(self):
        try:
            for line in sys.stdin:
                try:
                    self.submit(json.loads(line))
                except (ValueError, AttributeError, TypeError, KeyError):
                    self.emit({'jsonrpc':'2.0','id':None,'error':{'code':-32600,'message':'Invalid request'}})
        finally:
            self.pool.shutdown(wait=True)
            self.management.shutdown(wait=True)


if __name__ == '__main__':
    if sys.argv[1:]==['--lite']:
        import agent_access
        agent_access.stdio()
    elif sys.argv[1:]:
        sys.exit('用法：copilot_mcp.py [--lite]')
    else:
        Scheduler().serve()
