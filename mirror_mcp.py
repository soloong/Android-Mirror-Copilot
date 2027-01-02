"""Local MCP tools backed by the existing Mirror Copilot for Android session."""
import base64
import parallel
import vision
import threading
from concurrent.futures import ThreadPoolExecutor
import json
import re
import secrets
import select
import subprocess
import time
import xml.etree.ElementTree as ET


from tool_catalog import (tool, VERSION, PROTOCOL_VERSIONS, PNG_SIGNATURE, PACKAGE, PROFILE_NAMES, PROFILE_QUERIES, COORDS, SHOT_ID, DURATION, REGION, OBSERVE, NAV, STEP, TOOLS, WRITES, PANEL_TOOLS)


def text_result(value, error=False):
    return {'content': [{'type': 'text', 'text': json.dumps(value, ensure_ascii=False)}],
            'isError': error}


def dispatch(app, request, browser_event=None):
    request_id = request.get('id')
    response = {'jsonrpc': '2.0', 'id': request_id}
    method = request.get('method')
    if request.get('jsonrpc') != '2.0' or not isinstance(method, str):
        return {**response, 'error': {'code': -32600, 'message': 'Invalid request'}}
    if 'id' not in request:
        return None
    params = request.get('params', {})
    if not isinstance(params, dict):
        return {**response, 'error': {'code': -32602, 'message': 'Invalid params'}}
    if method == 'initialize':
        version = params.get('protocolVersion')
        result = dict(protocolVersion=version if version in PROTOCOL_VERSIONS else PROTOCOL_VERSIONS[0],
                      capabilities={'tools': {}}, serverInfo={'name': 'android_copilot', 'version': VERSION})
    elif method == 'ping':
        result = {}
    elif method == 'tools/list':
        result = {'tools': TOOLS}
    elif method == 'tools/call':
        name = params.get('name')
        args = params.get('arguments', {})
        definition = next((entry for entry in TOOLS if entry['name'] == name), None)
        if definition is None or not isinstance(args, dict):
            return {**response, 'error': {'code': -32602, 'message': 'Unknown tool or invalid arguments'}}
        schema = definition['inputSchema']
        if set(args) - schema['properties'].keys() or set(schema['required']) - args.keys():
            return {**response, 'error': {'code': -32602, 'message': 'Invalid tool arguments'}}
        try:
            result = call_tool(app, name, args, browser_event)
        except (ValueError, OSError, subprocess.SubprocessError) as exc:
            result = text_result({'error': str(exc)}, error=True)
    else:
        return {**response, 'error': {'code': -32601, 'message': 'Method not found'}}
    return {**response, 'result': result}


def active_session(app):
    session = app.session
    if session is None or session.closed or session.control is None:
        raise ValueError('请先在 Mirror Copilot for Android 中启动投屏')
    return session


def call_tool(app, name, args, browser_event=None):
    diagnostics = app.diagnostics
    if name == 'mirror_case_lab':
        from case_lab import review
        return text_result(review(args, 'android'))
    if name == 'mirror_windows':
        return text_result(app.window_list())
    if name == 'mirror_diagnose':
        return text_result(diagnose(app))
    if name == 'mirror_devices':
        return text_result(app.devices())
    if name == 'mirror_operation_history':
        limit = args.get('limit', 30)
        if type(limit) is not int or not 1 <= limit <= 1500:
            raise ValueError('记录条数须为 1–1500')
        snapshot = diagnostics.snapshot(limit)
        return text_result({k: snapshot[k] for k in ('server_time_ms', 'operations', 'sync_log', 'log_serial')})
    if name in ('mirror_status', 'mirror_stream_health'):
        with diagnostics.input_lock:
            session = app.session
            stream = session.telemetry() if session and not session.closed else None
            result = {'stream': stream, 'mode': diagnostics.owner['mode'], 'grants': app.grants.snapshot()}
            if name == 'mirror_stream_health':
                result.update(server_time_ms=int(time.time()*1000), display=session.display if stream else None)
            return text_result(result)
    if name == 'mirror_script_status':
        return text_result(app.test_scripts.status(args))
    with diagnostics.input_lock:
        session = active_session(app)
        owner = diagnostics.owner.copy()
        if browser_event is not None:
            diagnostics.require_owner(browser_event, readonly=name in PANEL_TOOLS and name not in WRITES)
            if browser_event.get('session') != session.id:
                raise ValueError('投屏会话已变化，请确认连接后重试')
    event = dict(client_id=owner['client_id'], owner_revision=owner['revision'], serial=session.serial, session=session.id)
    source = 'mcp' if browser_event is None else 'web-test'

    readers = {'mirror_device_info': diagnostics.inspect, 'mirror_apk_info': diagnostics.inspect_apk,
               'mirror_log_marks': diagnostics.read_marks}
    if name == 'mirror_list_apps':
        result = app.list_apps(session, args)
        if app.session is not session or session.closed:
            raise ValueError('投屏会话已变化')
        return text_result(result)
    if name in readers:
        if type(args.get('refresh', False)) is not bool:
            raise ValueError('refresh 必须是布尔值')
        result = readers[name]({**event, **args})
        if app.session is not session or session.closed:
            raise ValueError('投屏会话已变化')
        return text_result(result)
    if name in (vision.WAIT,vision.CASE,vision.LATENCY):
        return text_result(vision.run_checks(app,session,name,args,assertion_tree))
    if name==vision.PAIR:
        skew = args.get('max_skew_ms',100)
        if type(skew) is not int or not 0<=skew<=10000:
            raise ValueError('时差上限须为 0–10000 ms')
        return display_screenshot(app,session,dict(display_id=args['display_id'],transport='stream'),pair=skew)
    if name in (*vision.NAMES,vision.FOCUS):
        frame,result=vision.run(app,session,name,args)
        reply=text_result(result)
        if args.get('include_png'):
            reply['content'].insert(0,validated_image(frame,'png'))
        return reply
    if name == 'mirror_inspect':
        return inspect_page(app,session,args)
    if name == 'mirror_preheat':
        return preheat(app,session,args)
    if name == 'mirror_timeline':
        limit = args.get('limit',8)
        if type(limit) is not int or not 1<=limit<=24 or ('capture_id' in args and
                (not isinstance(args['capture_id'],str) or not re.fullmatch('[a-f0-9-]{36}',args['capture_id']))):
            raise ValueError('无效的历史编号或数量')
        data=session.snapshots.lanes['timeline'].read(None,time.monotonic()+3,external=args)
        if session.closed or app.session is not session:
            raise ValueError('投屏会话已变化')
        reply=text_result(data['timeline'])
        if 'capture_id' in args:
            if not data.get('data'):
                raise ValueError('回看已停止或画面已过期')
            reply['content'].insert(0,validated_image(data,'jpeg'))
        return reply
    if name == 'mirror_observe':
        return text_result(observe(app,session,args))
    if name == 'mirror_display_screenshot':
        return display_screenshot(app, session, args)
    if name == 'mirror_map_point':
        return text_result(map_coordinates(session, args))
    if name == 'mirror_screenshot':
        return screenshot(app, session, args)
    if name == 'mirror_read_log':
        return read_log(session, args)
    if name == 'mirror_ui_state':
        return read_ui_state(session, args.get('contains', ''), args.get('source', 'auto'))
    if owner['mode'] != 'test' or not owner['client_id']:
        raise PermissionError('请先在应用中点击「自动测试」')
    if name in ('mirror_speed_status','mirror_speed_set','mirror_speed_release','mirror_speed_stop'):
        with diagnostics.input_lock:
            if app.session is not session or owner != diagnostics.owner or session.closed:
                raise PermissionError('投屏或控制权已变化')
            return text_result(app.speed.call(name[7:],args))
    if name in PROFILE_NAMES:
        import runtime_profile
        return text_result(runtime_profile.call(app, event, name, args))
    if name == 'mirror_click_text':
        return click_text(app,session,event,args)
    if name == 'mirror_sequence':
        return sequence(app,session,event,args.get('steps'))
    if name == 'mirror_act_and_verify':
        return act_and_verify(app,session,event,args)
    if name == 'mirror_log_sync':
        return text_result(diagnostics.configure({**event, **args}))
    if name == 'mirror_adb_shell':
        result = app.audited_device_shell({**event, **args})
        return text_result(result, error=result['exit_code'] != 0)
    if name in ('mirror_tap', 'mirror_swipe'):
        return gesture(app, session, event, args, name == 'mirror_swipe')
    if name == 'mirror_run_script':
        return text_result(app.test_scripts.start(event, args))
    if name == 'mirror_stop_script':
        return text_result(app.test_scripts.stop(event, args))
    if name == 'mirror_send_text':
        return text_result(app.send_text(session, event, args))
    if name in ('mirror_push_file','mirror_install_apk','mirror_uninstall_apk','mirror_clear_app_data','mirror_start_app','mirror_stop_app'):
        result = app.manage_app(name, event, args)
        return text_result(result, error=not result['ok'])
    if name == 'mirror_mark':
        return text_result(diagnostics.marker({**event, 'label': args['label']}))
    if name == 'mirror_launch_link':
        event.update(session=session.id, package=args.get('package'), uri=args['uri'])
        record = diagnostics.begin(event, session.serial, 'link', {'source': 'mcp', 'package': event['package']})
        try:
            result = app.launch_link(event)
        except (ValueError, OSError, subprocess.SubprocessError) as exc:
            diagnostics.finish(record, 'failed', str(exc))
            raise
        status = 'adb_returned' if result['ok'] else 'failed'
        result['operation'] = diagnostics.finish(record, status, result['output'])['id']
        return text_result(result, error=not result['ok'])
    if name == 'mirror_press_keys':
        return press_keys(app, session, event, args, source)
    raise ValueError('未知工具')


def inspect_page(app, session, args):
    source = args.get('source', 'activity_views')
    incremental = args.get('incremental', True)
    if source not in ('activity_views','auto','none') or type(incremental) is not bool:
        raise ValueError('无效的页面检查选项')
    start = time.monotonic()
    def views():
        try:
            reply = read_ui_state(session, '', source)
            return json.loads(reply['content'][0]['text'])
        except (ValueError, OSError, subprocess.SubprocessError) as exc:
            return dict(error=str(exc))
    # ADB and video are independent samples, never use view-local bounds for taps.
    with ThreadPoolExecutor(max_workers=1) as pool:
        future = pool.submit(views) if source != 'none' else None
        frame = session.ocr.read(None, start+15, engine='incremental' if incremental else 'auto')
        ui = future.result() if future else None
    if session.closed or app.session is not session:
        raise ValueError('投屏会话已变化')
    fields = ('width','height','frame','captured','received_ms','displayed_ms','pts_us',
              'stream_frame','engine','recognition_ms','cached','incremental','ocr_region','black_frame')
    info = {k:frame[k] for k in fields if k in frame}
    lines = [v for v in frame['lines'] if v['text'].strip() and
             v['score'] >= (.3 if frame.get('engine')=='vision' else .6)]
    return text_result(dict(info, lines=lines[:100], truncated=len(lines)>100, ui=ui,
                            stream=session.telemetry(), elapsed_ms=round((time.monotonic()-start)*1000,1)))


def click_text(app, session, event, args):
    target = args['text']
    if not isinstance(target,str) or not 1<=len(target.strip())<=200:
        raise ValueError('请提供完整目标文字')
    verify = dict(condition='text',text=args['verify_text']) if 'verify_text' in args else dict(condition='change')
    if 'timeout_ms' in args:
        verify['timeout_ms'] = args['timeout_ms']
    validate_observation(verify,True)
    frame = session.ocr.read(None,time.monotonic()+15,engine='auto')
    matches = [line for line in frame['lines'] if line['text'].strip()==target.strip()]
    if len(matches)!=1 or not matches[0]['score']>=.6:
        raise ValueError('目标缺失、重名或置信度低，未点击')
    x,y,w,h = matches[0]['box']
    width,height = frame['width'],frame['height']
    if min(x,y)<0 or min(w,h)<=0 or x+w>width or y+h>height:
        raise ValueError('目标超出投屏，未点击')
    # Recheck exact target pixels after collecting the verification baseline.
    def guard():
        check = session.ocr.read([x,y,w,h],time.monotonic()+2,engine='guard',
                                 external=dict(frame=frame['frame'],version=frame['geometry_version']))
        if not check.get('unchanged') or session.geometry_version>frame['geometry_version']:
            raise ValueError('目标位置或画面已变化，未点击')
    return act_and_verify(app,session,event,dict(verify,action='tap',x=x+w//2,y=y+h//2,
                                                width=width,height=height),guard)


def preheat(app,session,args):
    logical = args['display_id']
    if type(logical) is not int or not 1<=logical<=2147483647:
        raise ValueError('请指定有效的逻辑副屏 ID')
    with session.warm_lock:
        if session.warming is not None:
            if session.warming != logical:
                raise ValueError('另一副屏正在预热')
            return text_result(dict(display_id=logical,state='warming'))
        session.warming = logical
        session.warm_error = None
    def warm():
        error = None
        try:
            display_screenshot(app,session,dict(display_id=logical,transport='stream'),warm=True)
        except (ValueError,RuntimeError,OSError,subprocess.SubprocessError) as exc:
            error = str(exc)
        finally:
            with session.warm_lock:
                session.warming = None
                session.warm_error = error
    threading.Thread(target=warm,daemon=True).start()
    return text_result(dict(display_id=logical,state='warming'))


def diagnose(app):
    start = time.monotonic()
    try:
        devices = app.devices()
        error = None
    except (OSError, subprocess.SubprocessError) as exc:
        devices, error = [], str(exc)
    session = app.session
    live = session is not None and not session.closed
    stream = session.telemetry() if live else app.last_stream
    display = session.display if live else None
    now = int(time.time()*1000)
    issues = []
    if error or not any(d['state']=='device' for d in devices):
        issues.append('ADB 不可用或设备未授权，请检查设备连接和调试授权')
    if not live:
        issues.append('当前没有投屏，请检查最近一次错误并选择设备')
    elif not stream['connected']:
        issues.append('设备正在连接：'+stream['phase'])
    elif not stream['frame_count']:
        issues.append('视频通道已连接，等待编码器首帧')
    elif now-stream['last_frame_ms'] > 3000:
        issues.append('最近 3 秒未收新帧，可能是静止画面，请结合设备状态判断')
    elif display and now-display['sampled_ms']>12000:
        issues.append('投屏窗口心跳超时')
    elif display and display.get('last_displayed_ms') and stream['last_frame_ms']-display['last_displayed_ms']>9000:
        issues.append('视频仍在接收，窗口未及时绘制，请检查解码状态')
    queues = session.queue_stats() if live else {}
    return dict(queues=queues, devices=devices, adb_list_ms=round((time.monotonic()-start)*1000,1), adb_error=error,
                active=live, stream=stream, display=display, issues=issues,
                secondary=session.secondary_status() if live else None, server_time_ms=now)


def validate_observation(args, actions=False):
    condition = args.get('condition','change')
    if condition not in (('change','stable','text') if actions else ('baseline','compare','change','stable')):
        raise ValueError('不支持的验证条件')
    for k,low,high in [('stable_ms',50,5000),('timeout_ms',100,15000),('delta',1,255)]:
        if k in args and (type(args[k]) is not int or not low<=args[k]<=high):
            raise ValueError(f'{k} 须为 {low}–{high} 的整数')
    threshold = args.get('threshold',.01)
    if type(threshold) not in (float,int) or not 0<threshold<=1:
        raise ValueError('threshold 应在 (0,1] 范围内')
    ignore = args.get('ignore',[])
    if not isinstance(ignore,list) or len(ignore)>8:
        raise ValueError('最多忽略 8 个区域')
    for box in ignore+([args['box']] if 'box' in args else []):
        if (not isinstance(box,list) or len(box)!=4 or not all(type(n) is int and 0<=n<=65535 for n in box)
                or not box[2] or not box[3]):
            raise ValueError('区域格式为 [x,y,宽,高]')
    if condition=='compare' and not args.get('baseline_id'):
        raise ValueError('比较需要 baseline_id')
    if 'baseline_id' in args and (not isinstance(args['baseline_id'],str)
            or not re.fullmatch('[a-f0-9]{24}',args['baseline_id']) or condition not in ('compare','change')):
        raise ValueError('无效的比较基准')
    if condition=='stable' and args.get('stable_ms',300)>=args.get('timeout_ms',3000):
        raise ValueError('稳定时长需小于超时时间')
    if condition=='text':
        text = args.get('text')
        if not isinstance(text,str) or not text.strip() or len(text)>200 or ignore:
            raise ValueError('文字验证需要 1–200 字的目标，不支持忽略区域')
    elif 'text' in args:
        raise ValueError('指定 text 时请使用 text 条件')


def observe(app, session, args):
    validate_observation(args)
    start = time.monotonic()
    after = app.diagnostics.completed_input(session,args['after_operation']) if 'after_operation' in args else 0
    options = dict(args,condition=args.get('condition','change'))
    deadline = start + args.get('timeout_ms',3000)/1000
    try:
        frame = session.observations.read(args.get('box'),deadline,after=after,engine='observe',external=options)
    except TimeoutError:
        frame = dict(timed_out=True,matched=False)
    if app.session is not session or session.closed:
        raise ValueError('投屏会话已变化')
    if after and not frame.get('timed_out') and frame.get('captured',0)<=after:
        raise ValueError('未收到操作后的有效帧')
    fields = ('matched','timed_out','baseline_id','ratio','changed_box','box','frame','captured',
              'stream_frame','received_ms','displayed_ms','pts_us','observed_ms')
    return dict({k:frame[k] for k in fields if k in frame},elapsed_ms=round((time.monotonic()-start)*1000,1))


def sequence(app,session,event,steps):
    if not isinstance(steps,list) or not 1<=len(steps)<=8:
        raise ValueError('需要 1–8 步')
    for step in steps:
        if (not isinstance(step,dict) or step.keys()-STEP.keys()
                or type(step.get('key')) is not int or step['key'] not in NAV['enum']):
            raise ValueError('仅支持导航键与验证条件')
        validate_observation(step,True)
    version=session.geometry_version
    def guard():
        parallel.checkpoint()
        app.diagnostics.require_owner(event)
        if session.closed or app.session is not session or session.geometry_version!=version:
            raise ValueError('会话或画面尺寸已变化')
    results=[]
    for i,step in enumerate(steps,1):
        try:
            guard()
            reply=act_and_verify(app,session,event,dict(step,action='key'),guard)
            result=json.loads(reply['content'][0]['text'])
            results.append(result)
            guard()
            if reply.get('isError') or not result.get('matched'):
                return text_result(dict(completed=False,stopped_at=i,results=results))
        except (ValueError,OSError,subprocess.SubprocessError) as exc:
            return text_result(dict(completed=False,stopped_at=i,error=str(exc),results=results))
    return text_result(dict(completed=True,results=results))


def act_and_verify(app,session,event,args,guard=None):
    options = {k:v for k,v in args.items() if k in OBSERVE}
    if 'text' in args:
        options['text'] = args['text']
    validate_observation(options,True)
    action = args['action']
    if action=='key':
        if type(args.get('key')) is not int or args['key'] not in (4,19,20,21,22,23,66,82) or any(k in args for k in (*COORDS,'screenshot_id')):
            raise ValueError('请指定一个导航按键')
    elif action=='tap':
        if 'key' in args or 'x' not in args or 'y' not in args:
            raise ValueError('请提供点击坐标')
    else:
        raise ValueError('操作仅支持 key 或 tap')
    condition = options.get('condition','change')
    # Validate the region before input, and never hold the input lock while waiting.
    if condition=='change' or 'box' in options or 'ignore' in options:
        check = observe(app,session,dict(condition='baseline',box=options['box'],ignore=options.get('ignore',[]))
                        if 'box' in options else dict(condition='baseline',ignore=options.get('ignore',[])))
        if not check.get('baseline_id'):
            raise ValueError('未能采集操作前画面，未执行操作')
        if condition=='change':
            options['baseline_id']=check['baseline_id']
    if guard:
        guard()
    if action=='key':
        reply=press_keys(app,session,event,{'keys':[args['key']]},'act-and-verify')
        if reply.get('isError'):
            return reply
        op=json.loads(reply['content'][0]['text'])['operations'][0]
    else:
        reply=gesture(app,session,event,{k:v for k,v in args.items() if k in (*COORDS,'screenshot_id')},False)
        op=json.loads(reply['content'][0]['text'])['id']
    result=dict(sent=True,operation=op,condition=condition,matched=False)
    diag=app.diagnostics
    try:
        finished=diag.completed_input(session,op)
        result['operation_finished_ms']=finished
        if condition=='text':
            deadline=time.monotonic()+options.get('timeout_ms',3000)/1000
            after=finished
            while time.monotonic()<deadline:
                diag.require_owner(event)
                frame=session.ocr.read(options.get('box'),deadline,after)
                if session.closed or app.session is not session:
                    raise ValueError('投屏会话已变化')
                if frame.get('captured',0)<=after:
                    continue
                after=frame['captured']
                matches=[line for line in frame['lines'] if options['text'].casefold() in line['text'].casefold()
                         and line['score']>=(.3 if frame.get('engine')=='vision' else .6)]
                if matches:
                    result.update(matched=True,lines=matches[:10],frame=frame['frame'],captured=after,
                                  displayed_ms=frame.get('displayed_ms'))
                    break
            else:
                result['timed_out']=True
        else:
            result.update(observe(app,session,dict(options,after_operation=op)))
        diag.require_owner(event)
    except TimeoutError:
        result['timed_out']=True
    except (ValueError,OSError) as exc:
        return text_result(dict(result,matched=False,interrupted=True,error=str(exc)),error=True)
    return text_result(result)


def lookup_shot(session, shot_id):
    with session.frame_lock:
        for shot in reversed(session.shots):
            if shot['screenshot_id'] == shot_id and shot['geometry_version'] == session.geometry_version:
                return shot
    raise ValueError('截图编号已失效或画面尺寸已变化，请重新截图')


def map_coordinates(session, args):
    if 'width' in args or 'height' in args:
        raise ValueError('使用 screenshot_id 时请省略 width 和 height，以免重复换算')
    shot = lookup_shot(session, args['screenshot_id'])
    left, top, w, h = shot['box'] or (0, 0, shot['width'], shot['height'])
    mapped = dict(width=shot['width'], height=shot['height'])
    for axis, offset, size, pixels in (('x', left, w, shot['image_width']),
                                       ('y', top, h, shot['image_height'])):
        for name in (axis, 'end_' + axis):
            if name not in args:
                continue
            value = args[name]
            if type(value) is not int or not 0 <= value < pixels:
                raise ValueError('坐标超出截图范围')
            # Map each displayed pixel's centre into the corresponding source pixel.
            mapped[name] = offset + (2 * value + 1) * size // (2 * pixels)
    return mapped


def display_inventory(session):
    raw = session.adb('shell', 'dumpsys display', timeout=6).stdout.decode('utf-8', 'replace')
    try:
        sf = session.adb('shell', 'dumpsys SurfaceFlinger --display-id', timeout=5).stdout.decode('utf-8', 'replace')
    except subprocess.SubprocessError:
        sf = ''
    physical = set(re.findall(r'(?m)^\s*Display (\d+) \(HWC display', sf))
    displays = {}
    for line in raw.splitlines():
        if 'mBaseDisplayInfo=DisplayInfo{' not in line:
            continue
        logical = re.search(r'\bdisplayId[= ]+(\d+)', line)
        if not logical:
            continue
        number = int(logical[1])
        size = re.search(r'\breal (\d+) x (\d+)', line)
        local = re.search(r'\buniqueId[= ]+"local:(\d+)"', line)
        state = re.search(r'\bstate (\w+)', line)
        displays[number] = dict(display_id=number, primary=number == 0,
            physical_id=local[1] if local and local[1] in physical else None,
            size=[int(size[1]),int(size[2])] if size else None, state=state[1] if state else None)
    if not displays:
        raise ValueError('无法确认 Android 显示屏列表，已取消截图')
    return displays


def display_screenshot(app, session, args, warm=False, pair=None):
    logical, physical = args.get('display_id'), args.get('physical_id')
    transport = args.get('transport','auto')
    if transport not in ('auto','stream','adb'):
        raise ValueError('不支持的副屏传输方式')
    mode = args.get('mode', 'preview')
    if mode not in ('preview', 'detail', 'png'):
        raise ValueError('无效的副屏截图模式')
    if 'display_id' in args and (type(logical) is not int or not 1 <= logical <= 2147483647):
        raise ValueError('副屏逻辑 ID 应为正整数，主屏请用 mirror_screenshot')
    if 'physical_id' in args and (not isinstance(physical, str) or not re.fullmatch(r'[0-9]{1,20}',physical)
                                  or logical is not None):
        raise ValueError('物理 ID 应为十进制字符串，不能同时指定逻辑 ID')
    # Reuse only the already-bound logical display. New targets and explicit
    # physical IDs are always revalidated against the device.
    aux = session.secondary_status()
    bound = aux['target']
    if logical and mode != 'png' and transport != 'adb' and aux['active'] and aux['idle_remaining_ms'] and bound and bound['display_id'] == logical:
        displays = {logical: bound}
    else:
        displays = display_inventory(session)
    if session.closed or app.session is not session:
        raise ValueError('投屏会话已变化')
    if logical is None and physical is None:
        return text_result({'serial':session.serial, 'displays':list(displays.values())})
    if physical is not None:
        matches = [k for k,v in displays.items() if v['physical_id'] == physical]
        logical = matches[0] if len(matches) == 1 else None
    if not logical or logical not in displays:
        raise ValueError('未找到指定副屏，请不带参数重新列出显示屏')
    target = displays[logical]
    if target['state'] == 'OFF':
        raise ValueError('副屏已关闭，不会自动唤醒')
    if not session.secondary_lock.acquire(blocking=False):
        raise ValueError('副屏正在截图，请稍后重试')
    try:
        physical = target['physical_id']
        child = None
        reused = False
        use_adb = transport == 'adb' or (transport == 'auto' and physical is not None and
                                         ('physical_id' in args or mode == 'png'))
        if use_adb:
            if physical is None:
                raise ValueError('无法确认物理屏 ID，请使用逻辑屏视频通道')
            if physical == '0' or physical == displays.get(0, {}).get('physical_id'):
                raise ValueError('副屏物理编号与主屏冲突，已取消截图')
            data = session.adb('exec-out', 'screencap', '-p', '-d', physical, timeout=10).stdout
            if not data.startswith(PNG_SIGNATURE):
                raise ValueError('指定物理副屏未返回 PNG')
            if len(data)>12*1024*1024:
                raise ValueError('副屏画面超过 12 MiB')
            external = dict(codec='png',data=base64.b64encode(data).decode('ascii'))
        else:
            try:
                child, reused = session.secondary_stream(target)
            except RuntimeError as exc:
                raise ValueError(f'无法启动副屏编码：{exc}') from exc
            external = dict(codec='stream',id=child.id,warm=warm)
            if pair is not None:
                external['pair'] = True
        try:
            # Do not occupy the shared screenshot queue waiting for the encoder.
            if child and not reused and getattr(child,'video',None) is not None:
                if not select.select([child.video],[],[],16)[0]:
                    raise TimeoutError('副屏编码器未输出视频包')
            frame = session.secondary_frames.read(None, time.monotonic()+8, engine=mode, external=external)
            if child:
                with session.aux_lock:
                    if child.closed:
                        raise ValueError('副屏已断开，请重新列屏')
                    if session.aux is child:
                        session.aux_until = time.monotonic()+10
        except (OSError, ValueError):
            if child:
                session.drop_secondary(child)
            raise
        if session.closed or app.session is not session:
            raise ValueError('投屏会话已变化')
        if warm:
            return
        if pair is not None:
            return text_result(vision.sync_result(frame,logical,pair,reused))
        image = validated_image(frame, mode)
        meta = {**target, 'mode':mode,'source':'scrcpy-stream' if child else 'adb',
                'reused':reused,'frame':frame.get('secondary_frame'),'captured':frame.get('secondary_ms'),
                'image_width':frame['image_width'], 'image_height':frame['image_height']}
        return {'content':[image, {'type':'text','text':json.dumps(meta)}]}
    finally:
        session.secondary_lock.release()


def validated_image(frame, mode):
    data = frame.get('data')
    signature = PNG_SIGNATURE if mode == 'png' else bytes.fromhex('ffd8ff')
    if (not isinstance(data, str) or len(data) > 16 * 1024 * 1024 or
            not base64.b64decode(data, validate=True).startswith(signature)):
        raise ValueError('投屏帧格式或大小无效，请使用预览或缩小截图区域')
    return {'type':'image','mimeType':'image/png' if mode=='png' else 'image/jpeg','data':data}


def screenshot(app, session, args):
    mode = args.get('mode', 'preview')
    box = args.get('box')
    if mode not in ('preview', 'detail', 'png'):
        raise ValueError('截图模式须为 preview、detail 或 png')
    if 'box' in args and (not isinstance(box, list) or len(box) != 4 or
            any(type(n) is not int or not 0 <= n <= 65535 for n in box) or not all(box[2:])):
        raise ValueError('截图区域应为 [x,y,宽,高]')
    timeout = args.get('timeout_ms', 5000)
    if type(timeout) is not int or not 100 <= timeout <= 10000:
        raise ValueError('timeout_ms 应在 100 到 10000 之间')
    after = after_frame = 0
    if 'after_operation' in args:
        after = app.diagnostics.completed_input(session, args['after_operation'])
    if 'after_screenshot' in args:
        after_frame = lookup_shot(session, args['after_screenshot'])['frame']
    frame = session.screenshots.read(box, time.monotonic() + timeout/1000, after=after,
                                     engine=mode, after_frame=after_frame)
    if app.session is not session or session.closed:
        raise ValueError('投屏会话已变化')
    image = validated_image(frame, mode)
    meta = {key: frame.get(key) for key in ('width', 'height', 'frame', 'captured', 'image_width', 'image_height')}
    if any(type(n) is not int or n <= 0 for k, n in meta.items() if k != 'captured'):
        raise ValueError('投屏帧尺寸无效')
    if after and (type(meta['captured']) is not int or meta['captured'] <= after):
        raise ValueError('收到操作前的旧帧')
    if meta['frame'] <= after_frame:
        raise ValueError('投屏画面尚未更新')
    for key in ('received_ms', 'displayed_ms', 'pts_us', 'stream_frame', 'geometry_version'):
        if type(frame.get(key)) is int:
            meta[key] = frame[key]
    if after:
        meta.update(operation=args['after_operation'], operation_finished_ms=after,
                    operation_to_bridge_ms=meta['captured']-after)
    meta.update(source='stream', box=box, mode=mode, screenshot_id=secrets.token_hex(12))
    with session.frame_lock:
        version = meta.setdefault('geometry_version', 0)
        if version < session.geometry_version:
            raise ValueError('投屏尺寸已变化，请重新截图')
        session.geometry_version = version
        session.shots.append(meta)
    return {'content': [image, {'type': 'text', 'text': json.dumps(meta)}]}


def gesture(app, session, event, args, swipe, guard=None):
    duration = args.get('duration_ms', 300 if swipe else 0)
    shot_id = args.get('screenshot_id')
    if 'screenshot_id' in args:
        args = map_coordinates(session, args)
    elif not all(k in args for k in COORDS):
        raise ValueError('请提供原投屏 width、height 或截图 screenshot_id')
    if type(duration) is not int or any(type(v) is not int for v in args.values()) or not 0 <= duration <= 3000:
        raise ValueError('坐标须为整数，时长须为 0–3000 毫秒')
    for axis, size in (('x', 'width'), ('y', 'height')):
        if not (0 <= args[axis] < args[size] <= 65535 and 0 <= args.get('end_'+axis, 0) < args[size]):
            raise ValueError('坐标超出投屏范围')
    diagnostics = app.diagnostics
    point = {k: args[k] for k in COORDS}
    steps = max(1, duration // 20) if swipe else 1
    with diagnostics.input_lock:
        diagnostics.require_owner(event)
        parallel.checkpoint()
        if guard: guard()
        if active_session(app) is not session or session.active_touch:
            raise ValueError('投屏已切换或正在触控')
        if shot_id:
            lookup_shot(session, shot_id)
        if getattr(app,'capture_case',None):
            import regression
            regression.capture_target(app,session,event,args)
        record = diagnostics.begin(event, session.serial, 'touch',
                                   {**args, 'source': 'mcp', 'duration_ms':duration, 'screenshot_id':shot_id})
        point['gesture'] = record['id']
        try:
            session.touch_event({**point, 'action': 0})
        except (ValueError, OSError) as exc:
            diagnostics.finish(record, 'failed', str(exc))
            raise
    try:
        for i in range(1, steps + 1):
            time.sleep(duration / steps / 1000)
            with diagnostics.input_lock:
                parallel.checkpoint()
                diagnostics.require_owner(event)
                if guard: guard()
                if active_session(app) is not session or (session.active_touch or {}).get('gesture') != record['id']:
                    raise ValueError('投屏已切换或触控已被中断')
                if shot_id:
                    lookup_shot(session, shot_id)
                if swipe:
                    for axis in ('x', 'y'):
                        point[axis] = round(args[axis] + (args['end_'+axis] - args[axis]) * i / steps)
                    session.touch_event({**point, 'action': 2})
                if i == steps:
                    session.touch_event({**point, 'action': 1})
    except (ValueError, OSError) as exc:
        diagnostics.finish(record, 'failed', str(exc))
        with diagnostics.input_lock:
            if (session.active_touch or {}).get('gesture') == record['id']:
                session.touch_event({**point, 'action': 3})
        raise
    return text_result(diagnostics.finish(record, 'sent', '已发送触控操作'))


def press_keys(app, session, event, args, source, guard=None):
    keys = args['keys']
    interval = args.get('interval_ms', 100)
    if (not isinstance(keys, list) or not 1 <= len(keys) <= 32
            or any(type(key) is not int or not 0 <= key <= 1000 for key in keys)
            or type(interval) is not int or not 0 <= interval <= 500):
        raise ValueError('请输入 1–32 个有效 KeyCode，间隔须为 0–500 毫秒')
    diagnostics = app.diagnostics
    operations = []
    if not app.mcp_batch_lock.acquire(blocking=False):
        raise ValueError('已有一组自动测试按键正在发送')
    try:
        for index, key in enumerate(keys):
            if index and interval:
                time.sleep(interval / 1000)
            with diagnostics.input_lock:
                parallel.checkpoint()
                diagnostics.require_owner(event)
                if active_session(app) is not session:
                    raise ValueError('投屏会话已经变化')
                if guard: guard()
                record = diagnostics.begin(event, session.serial, 'key', {'source': source, 'key': key, 'action': 'tap'})
                try:
                    session.key_event({'key': key, 'action': 'tap'})
                except (ValueError, OSError) as exc:
                    diagnostics.finish(record, 'failed', str(exc))
                    raise
                operations.append(diagnostics.finish(record, 'sent', '已交给设备控制通道')['id'])
    except (ValueError, OSError) as exc:
        return text_result({'sent': len(operations), 'operations': operations, 'error': str(exc)}, error=True)
    finally:
        app.mcp_batch_lock.release()
    return text_result({'sent': len(operations), 'operations': operations, 'serial': session.serial})


def read_log(session, args):
    marker = args['marker_id']
    lines = args.get('lines', 500)
    if (not isinstance(marker, str) or not re.fullmatch(r'WM-[a-f0-9]+-[0-9]{6,}', marker)
            or type(lines) is not int or not 20 <= lines <= 2000):
        raise ValueError('需要有效的操作编号，日志范围为 20–2000 行')
    output = session.adb('logcat', '-d', '-v', 'threadtime', '-t', str(lines), timeout=10).stdout
    entries = output.decode('utf-8', 'replace').splitlines()
    pattern = re.compile(r'\bWebMirror\s*:.*\b' + re.escape(marker) + r'\b')
    start = next((i for i, line in enumerate(entries) if pattern.search(line)), None)
    if start is None:
        raise ValueError('最近日志中没有该标记，请扩大查询范围或重新打标记')
    text = '\n'.join(entries[start:])
    return text_result({'marker_id': marker, 'output': text[:65536], 'truncated': len(text) > 65536})


def assertion_tree(session, source, deadline):
    try:
        return read_ui_state(session, '', source, deadline=deadline)
    except subprocess.TimeoutExpired as exc:
        raise TimeoutError('控件树读取超时，请增加步骤超时') from exc


def read_ui_state(session, contains, source='auto', *, deadline=None):
    if not isinstance(contains, str) or len(contains) > 200:
        raise ValueError('控件筛选内容须为 200 字以内')
    if source == 'activity_views':
        return read_activity_views(session, contains, deadline=deadline)
    if source != 'auto' and not (deadline and source=='uiautomator'):
        raise ValueError('控件树来源须为 auto 或 activity_views')
    remote = '/data/local/tmp/copilot-ui-' + secrets.token_hex(8) + '.xml'
    command = f"trap 'rm -f {remote}' EXIT; uiautomator dump {remote} >/dev/null && cat {remote}"
    def fallback():
        if deadline:
            raise ValueError('UI Automator 无法读取控件树，可改用 Activity 资源 ID 或 OCR')
        return read_activity_views(session, contains)
    try:
        data = session.adb('shell', command, timeout=min(4,max(.01,deadline-time.monotonic())) if deadline else 4).stdout
    except subprocess.SubprocessError as exc:
        if deadline and isinstance(exc,subprocess.TimeoutExpired):
            raise
        return fallback()
    if len(data) > 4 * 1024 * 1024 or b'<!DOCTYPE' in data:
        raise ValueError('设备返回的控件树超出大小限制或格式无效')
    start = data.find(b'<hierarchy')
    end = data.rfind(b'</hierarchy>')
    if start < 0 or end < start:
        return fallback()
    try:
        root = ET.fromstring(data[start:end + len(b'</hierarchy>')])
    except ET.ParseError as exc:
        raise ValueError('设备返回了无效的控件树') from exc
    query = contains.casefold()
    nodes = []
    focused = []
    parents = {child:parent.get('resource-id','') for parent in root.iter() for child in parent} if deadline else {}
    for node in root.iter('node'):
        item = {key: node.get(key, '')[:None if deadline else 300] for key in
                ('text', 'resource-id', 'content-desc', 'bounds', 'package', 'class', 'focused', 'selected', 'enabled')}
        if deadline:
            item['parent'] = parents.get(node,'')
            item['clickable'] = node.get('clickable','false')
            item['password'] = node.get('password','false')
        if node.get('password') == 'true':
            item['text'] = item['content-desc'] = ''
        if item['focused'] == 'true':
            focused.append(item)
        labels = [item[key] for key in ('text', 'resource-id', 'content-desc')]
        if deadline or any(label and query in label.casefold() for label in labels):
            nodes.append(item)
    if next(root.iter('node'), None) is None:
        return fallback()
    if deadline:
        return nodes
    return text_result({'source': 'uiautomator', 'focused': focused[:8], 'nodes': nodes[:60],
                        'truncated': len(nodes) > 60})


VIEW_LINE = re.compile(r'^( +)([\w.$]+)\{\S+ ([VIG][A-Z.]+) ([A-Z.]+) (-?\d+,-?\d+--?\d+,-?\d+)(?:\s+#[0-9a-f]+)?(?:\s+([^\s}]+))?')


def read_activity_views(session, contains, *, deadline=None):
    """A continuously rendering player may never reach UI Automator's idle state."""
    dump = session.adb('shell', 'dumpsys activity top -a', timeout=min(5,max(.01,deadline-time.monotonic())) if deadline else 5).stdout.decode('utf-8', 'replace')
    activities = re.split(r'(?m)^  ACTIVITY ', dump)
    activity = next((block for block in reversed(activities[1:]) if 'View Hierarchy:' in block), '')
    if not activity:
        raise ValueError('当前 Activity 没有可读取的视图层级')
    focused, nodes, parents = [], [], []
    seen_view = False
    for line in activity.split('View Hierarchy:', 1)[1].splitlines():
        match = VIEW_LINE.match(line)
        if not match:
            if seen_view:
                break
            continue
        seen_view = True
        indent, class_name, flags, state, bounds, view_id = match.groups()
        depth = len(indent)
        while parents and parents[-1][0] >= depth:
            parents.pop()
        visible = flags.startswith('V') and (not parents or parents[-1][1])
        parents.append((depth, visible))
        if not visible:
            continue
        item = {'class': class_name, 'resource-id': view_id or '', 'local_bounds': bounds,
                'focused': len(state) > 1 and state[1] == 'F'}
        if item['focused']:
            focused.append(item)
        if deadline or (view_id and contains.casefold() in view_id.casefold()):
            nodes.append(item)
    if not seen_view:
        raise ValueError('当前 Activity 的视图层级为空或格式不兼容')
    if deadline:
        return nodes
    return text_result({'source': 'activity_views', 'activity': activity.split()[0],
                        'focused': focused[:8], 'nodes': nodes[:60], 'truncated': len(nodes) > 60})
