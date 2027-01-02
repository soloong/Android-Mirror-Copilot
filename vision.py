"""Read-only pixel tools. Only the renderer gets raw frame data."""
import base64
import re
import struct
import time
import parallel

ID = {'type':'string','pattern':'^[a-f0-9]{24}$'}
TOLERANCE = {'type':'integer','minimum':0,'maximum':255,'default':0,
             'description':'RGB 各通道最大允许误差（含边界）'}
NAMES = ('mirror_find_color','mirror_find_image','mirror_compare')


def catalog(tool, region):
    common = dict(box=region, tolerance=TOLERANCE, frame_id={**ID,'description':'可选，使用已保存的原始帧而非当前投屏'})
    return [
        tool(NAMES[0],'在原投屏像素中查颜色，返回匹配像素数、整体包围框和首个匹配点。',{
            **common,'color':{'type':'string','pattern':'^#?[0-9A-Fa-f]{6}$'}},('color',)),
        tool(NAMES[1],'原尺寸模板定位。传 template_id 和 template_box 从存帧取模板，或传 PNG 的 base64。全透明像素跳过，按平均误差从小到大返回。',{
            **common,'template_id':ID,'template_box':region,
            'png_base64':{'type':'string','maxLength':110000},
            'limit':{'type':'integer','minimum':1,'maximum':50,'default':5}}),
        tool(NAMES[2],'不传参数保存当前帧并返回 frame_id。传 reference_id 逐像素比较，返回变化像素数和范围。保存最近四帧，限同一投屏和尺寸。',{
            **common,'reference_id':ID,'include_png':{'type':'boolean','description':'保存时同时返回同一帧原尺寸 PNG'}})
    ]


def validate(name,args):
    for key in ('frame_id','template_id','reference_id'):
        if key in args and (not isinstance(args[key],str) or not re.fullmatch('[a-f0-9]{24}',args[key])):
            raise ValueError('无效存帧编号')
    for key in ('box','template_box'):
        if key not in args:
            continue
        box = args[key]
        if (not isinstance(box,list) or len(box)!=4 or
                any(type(n) is not int or not 0<=n<=65535 for n in box) or not all(box[2:])):
            raise ValueError('区域须为 [x,y,宽,高]')
    for key,low,high in [('limit',1,50),('tolerance',0,255)]:
        if key in args and (type(args[key]) is not int or not low<=args[key]<=high):
            raise ValueError('无效参数 '+key)
    if name==NAMES[0]:
        if not isinstance(args.get('color'),str) or not re.fullmatch('#?[a-fA-F0-9]{6}',args['color']):
            raise ValueError('颜色须为 #RRGGBB')
    elif name==NAMES[1]:
        if 'png_base64' in args:
            data=args['png_base64']
            if (not isinstance(data,str) or len(data)>110000 or 'template_id' in args or 'template_box' in args):
                raise ValueError('模板来源只能选一种，PNG 编码最多 110000 字符')
            raw=base64.b64decode(data,validate=True)
            if len(raw)<33 or not raw.startswith(b'\x89PNG\r\n\x1a\n\0\0\0\rIHDR'):
                raise ValueError('需要有效的 PNG 模板')
            size=struct.unpack_from('>II',raw,16)
        elif 'template_id' in args and 'template_box' in args:
            size=args['template_box'][2:]
        else:
            raise ValueError('请提供 PNG 或存帧编号及模板区域')
        if not min(size) or max(size)>512:
            raise ValueError('模板每边应为 1–512 像素')
    elif 'include_png' in args and (type(args['include_png']) is not bool or 'reference_id' in args):
        raise ValueError('include_png 仅用于保存基准帧')
    elif not args.get('reference_id') and set(args)-{'include_png'}:
        raise ValueError('保存整帧请不带参数，比较时请传 reference_id')


def run(app,session,name,args):
    validate(NAMES[0] if name==FOCUS else name,args)
    if name==FOCUS and (type(args.get('min_size',12)) is not int or not 2<=args.get('min_size',12)<=4096):
        raise ValueError('最短边须为 2–4096 像素')
    start=time.monotonic()
    frame=session.pixels.read(None,start+6,engine='vision_pixels',external=dict(args,op=name))
    if session.closed or app.session is not session or frame.get('geometry_version',-1)<session.geometry_version:
        raise ValueError('投屏或尺寸已变化，请重新取帧')
    return frame,dict(frame['result'],**{k:frame[k] for k in (
        'width','height','frame','captured','received_ms','displayed_ms','pts_us','stream_frame',
        'geometry_version') if k in frame},elapsed_ms=round(1000*(time.monotonic()-start),2))


FOCUS = 'mirror_visual_focus'
PAIR = 'mirror_sync_displays'
LATENCY = 'mirror_response'
WAIT = 'mirror_wait_visual'
CASE = 'mirror_run_case'


def checks_catalog(tool, region):
    condition = dict(type='object', additionalProperties=False, properties={
        'color': {'type':'string','pattern':'^#?[0-9A-Fa-f]{6}$'},
        'template_id': ID, 'template_box': region, 'png_base64': {'type':'string','maxLength':110000},
        'reference_id': ID, 'box': region, 'tolerance': TOLERANCE,
        'min_pixels': {'type':'integer','minimum':1,'default':1},
        'ocr': {'type':'string','minLength':1,'maxLength':200},
        'min_score': {'type':'number','minimum':0,'maximum':1},
        'ui': {'type':'string','minLength':1,'maxLength':200},
        'field': {'type':'string','enum':['resource-id','text','content-desc','class']},
        'source': {'type':'string','enum':['activity_views','uiautomator']},
        'focused': {'type':'boolean'}, 'exact': {'type':'boolean'},
        'absent': {'type':'boolean','default':False}})
    # Portable assertion subset shared with the iOS viewer's MCP service.
    fields = condition['properties']
    fields['region'] = region
    fields['vision'] = dict(type='object', required=['tool','color'], additionalProperties=False,
                            properties=dict(tool={'type':'string','enum':['find_color']},
                                            color=fields['color'], min_pixels=fields['min_pixels'],
                                            tolerance=TOLERANCE, region=region))
    props = {
        'conditions': dict(type='array', items=condition, minItems=1, maxItems=8,
                           description='每项选 ocr 文字、ui 控件、color、PNG、存帧模板或 reference_id 变化。控件树独立采样。absent 取反。'),
        'mode': {'type':'string','enum':['all','any'],'default':'all'},
        'timeout_ms': {'type':'integer','minimum':100,'maximum':15000,'default':3000},
        'interval_ms': {'type':'integer','minimum':50,'maximum':1000,'default':100}}
    step = dict(type='object',additionalProperties=False,required=['conditions'],
                properties=dict(props,label={'type':'string','maxLength':80}))
    return [
        tool(FOCUS,'按指定高亮色检测连通的矩形焦点框或实心控件，测量像素宽高、中心和间距。仅为视觉候选，不能证明系统焦点。',{
            'color':condition['properties']['color'],'box':region,'frame_id':ID,'tolerance':TOLERANCE,
            'min_size':{'type':'integer','minimum':2,'maximum':4096,'default':12},
            'limit':{'type':'integer','minimum':1,'maximum':50,'default':5}},('color',)),
        tool(PAIR,'同一渲染周期采样主屏和指定逻辑副屏，分析桥接收帧时差、帧龄和缩略图差异。',{
            'display_id':{'type':'integer','minimum':1},
            'max_skew_ms':{'type':'integer','minimum':0,'maximum':10000,'default':100}},('display_id',)),
        tool(LATENCY,'只读分析已有输入操作完成到首次采样命中视觉条件的收帧和显示耗时。受采样间隔影响。',{
            **props,'after_operation':{'type':'string'}},('after_operation','conditions')),
        tool(WAIT,'只读等待 OCR、控件和像素条件。OCR 与像素同帧，控件树单独采样。返回命中、采样次数及各条件结果。',props,('conditions',)),
        tool(CASE,'只读依次执行 OCR、控件树、像素断言，返回逐步报告。总等待预算最多 30 秒。',{
            'title': {'type':'string','maxLength':100,'description':'在设备标签页和报告中显示的用例标题'},
            'steps': dict(type='array',items=step,minItems=1,maxItems=10),
            'stop_on_failure': {'type':'boolean','default':True}},('steps',))]


def prepare(step):
    if not isinstance(step,dict) or set(step)-{'label','conditions','mode','timeout_ms','interval_ms'}:
        raise ValueError('用例仅支持视觉条件')
    label = step.get('label','')
    conditions = step.get('conditions')
    if not isinstance(label,str) or len(label)>80 or step.get('mode','all') not in ('all','any'):
        raise ValueError('步骤名称或匹配方式无效')
    if not isinstance(conditions,list) or not 1<=len(conditions)<=8:
        raise ValueError('每步需要 1–8 个视觉条件')
    for key,high,low in [('timeout_ms',15000,100),('interval_ms',1000,50)]:
        if key in step and (type(step[key]) is not int or not low<=step[key]<=high):
            raise ValueError('无效参数 '+key)
    checks = []
    for item in conditions:
        if not isinstance(item,dict) or type(item.get('absent',False)) is not bool:
            raise ValueError('视觉条件格式错误')
        # Keep Android box/flat color syntax while accepting portable checks.
        if 'vision' in item:
            spec = item['vision']
            if (set(item) - {'vision', 'absent'} or not isinstance(spec, dict)
                    or spec.get('tool') != 'find_color' or 'color' not in spec
                    or set(spec) - {'tool','color','region','min_pixels','tolerance'}):
                raise ValueError('跨平台视觉条件仅支持 find_color')
            item = dict(spec, absent=item.get('absent', False))
            del item['tool']
        if 'region' in item:
            if 'box' in item or not ('ocr' in item or 'color' in item):
                raise ValueError('region 仅适用于 OCR 或颜色，不能同时指定 box')
            item = item.copy()
            item['box'] = item.pop('region')
        fields = set(item)-{'box','tolerance','absent'}
        if 'ocr' in item or 'ui' in item:
            kind = 'ocr' if 'ocr' in item else 'ui'
            target = item[kind]
            if not isinstance(target,str) or not 1<=len(target.strip())<=200 or type(item.get('exact',False)) is not bool:
                raise ValueError('目标文字须为 1–200 个字符，exact 须为布尔值')
            allowed = {kind,'exact','absent'}
            check = dict(item,op=kind)
            if kind=='ocr':
                allowed.update(('box','min_score'))
                score = item.get('min_score',0)
                if type(score) not in (int,float) or not 0<=score<=1:
                    raise ValueError('OCR 置信度应在 0 到 1 之间')
                if 'box' in item:
                    validate(NAMES[0],dict(box=item['box'],color='000000'))
            else:
                allowed.update(('field','focused','source'))
                field = item.get('field','resource-id')
                if field not in ('resource-id','class','text','content-desc') or type(item.get('focused',False)) is not bool:
                    raise ValueError('控件字段或焦点状态无效')
                source = item.get('source','uiautomator' if field in ('text','content-desc') else 'activity_views')
                if source not in ('activity_views','uiautomator') or (source=='activity_views' and field in ('text','content-desc')):
                    raise ValueError('控件文字和描述需要 UI Automator')
                check.update(source=source,field=field)
            if set(item)-allowed:
                raise ValueError('条件包含不适用的字段')
            checks.append(check)
            continue
        minimum = item.get('min_pixels',1)
        if type(minimum) is not int or minimum<1:
            raise ValueError('min_pixels 必须为正整数')
        if fields in ({'color'},{'color','min_pixels'}):
            op = NAMES[0]
        elif fields in ({'template_id','template_box'},{'png_base64'}):
            op = NAMES[1]
        elif fields in ({'reference_id'},{'reference_id','min_pixels'}):
            op = NAMES[2]
        else:
            raise ValueError('每个条件只选一种颜色、模板或对比基准')
        validate(op,item)
        checks.append(dict(item,op=op,limit=1))
    if len({c['source'] for c in checks if c['op']=='ui'})>1:
        raise ValueError('同一步请使用同一个控件树来源')
    return dict(step,conditions=checks)


def text_hit(value, target, exact):
    value, target = value.strip().casefold(), target.strip().casefold()
    return value==target if exact else target in value


def ocr_check(c,frame):
    if frame.get('black_frame'):
        raise ValueError('投屏为近黑画面，请确认设备亮屏后再验证 OCR')
    threshold = c.get('min_score',.3 if frame['engine']=='vision' else .6)
    x,y,w,h = c.get('box',[0,0,frame['width'],frame['height']])
    if x+w>frame['width'] or y+h>frame['height']:
        raise ValueError('OCR 区域超出投屏范围')
    hits = []
    for line in frame['lines']:
        l,t,bw,bh = line['box']
        if (x<=l+bw/2<x+w and y<=t+bh/2<y+h and line['score']>=threshold
                and text_hit(line['text'],c['ocr'],c.get('exact'))):
            hits.append(line)
    return dict(kind='ocr',engine=frame['engine'],count=len(hits),hit=hits[0] if hits else None,
                passed=bool(hits)!=c.get('absent',False))


def ui_check(c,nodes,sampled):
    hits = []
    for node in nodes:
        if not text_hit(node.get(c['field'],''),c['ui'],c.get('exact')):
            continue
        if 'focused' in c:
            state = str(node.get('focused','')).lower()
            if state not in ('true','false'):
                raise ValueError('控件没有可读取的焦点状态')
            if (state=='true')!=c['focused']:
                continue
        hits.append(node)
    return dict(kind='ui',source=c['source'],sampled_ms=sampled,count=len(hits),
                passed=bool(hits)!=c.get('absent',False))


def sample(app,session,checks,deadline,version,tree):
    ui = [c for c in checks if c['op']=='ui']
    pixels = [c for c in checks if c['op'] not in ('ui','ocr')]
    ocr = any(c['op']=='ocr' for c in checks)
    if ui:
        if tree is None:
            raise ValueError('控件树不可用')
        nodes = tree(session,ui[0]['source'],deadline)
        sampled = int(time.time()*1000)
        parallel.checkpoint()
        if not nodes:
            raise ValueError('控件树为空，无法判断')
        if time.monotonic()>=deadline:
            raise TimeoutError('控件树读取超时')
        if session.closed or app.session is not session:
            raise ValueError('投屏已切换')
    frame = None
    if ocr:
        if not app.ocr_token:
            raise ValueError('当前服务未启用 OCR')
        frame = session.ocr.read(None,deadline,engine='auto',
            external=dict(op=WAIT,conditions=pixels) if pixels else None)
    elif pixels:
        frame = session.pixels.read(None,min(deadline,time.monotonic()+6),engine='vision_pixels',
                                    external=dict(op=WAIT,conditions=pixels))
    if frame is not None:
        if version[0]<0:
            version[0] = frame['geometry_version']
        if frame['geometry_version']!=version[0] or session.geometry_version>version[0]:
            raise ValueError('投屏尺寸已变化，请重新运行')
    if session.closed or app.session is not session:
        raise ValueError('投屏已切换')
    values = frame['result']['checks'] if pixels else []
    if len(values)!=len(pixels):
        raise ValueError('视觉结果不完整')
    results = []
    iterator = iter(values)
    for c in checks:
        if c['op']=='ocr':
            results.append(ocr_check(c,frame))
        elif c['op']=='ui':
            results.append(ui_check(c,nodes,sampled))
        else:
            results.append(next(iterator))
    return frame,results


def wait_step(app,session,step,version,after=0,tree=None,*,min_capture_ms=0,guard=None):
    if after and any(c['op']=='ui' for c in step['conditions']):
        raise ValueError('控件树独立采样，不能用于投屏响应耗时')
    start = time.monotonic()
    deadline = start+step.get('timeout_ms',3000)/1000
    matched = False
    attempts = 0
    last = {}
    while True:
        parallel.checkpoint()
        if guard: guard()
        if session.closed or app.session is not session or (version[0]>=0 and session.geometry_version>version[0]):
            raise ValueError('投屏或尺寸已变化，请重新运行')
        remaining = deadline-time.monotonic()
        if remaining<=0:
            break
        # Avoid starting an expensive scan as the budget expires. A short
        # tail still observes cancellation and session changes.
        if attempts and remaining<.09:
            time.sleep(min(.05,remaining))
            continue
        try:
            frame,results = sample(app,session,step['conditions'],deadline,version,tree)
        except TimeoutError:
            if not attempts:
                raise
            break
        attempts += 1
        combine = any if step.get('mode')=='any' else all
        fresh = frame is None or frame['captured']>max(after,min_capture_ms)
        matched = time.monotonic()<=deadline and fresh and combine(r['passed'] for r in results)
        last = dict(checks=results)
        if frame is not None:
            last.update(frame=frame['frame'],captured=frame['captured'],geometry_version=version[0])
        if matched:
            if after:
                last.update(operation_finished_ms=after,operation_to_bridge_ms=frame['captured']-after,
                            operation_to_display_ms=frame['displayed_ms']-after)
            break
        wake = min(deadline,time.monotonic()+step.get('interval_ms',100)/1000)
        while time.monotonic()<wake:
            parallel.checkpoint()
            time.sleep(max(0,min(.05,wake-time.monotonic())))
    return dict(last,matched=bool(attempts and matched),attempts=attempts,
                elapsed_ms=round(1000*(time.monotonic()-start),2))


def run_checks(app,session,name,args,tree=None,*,min_capture_ms=0):
    version = [-1]
    if name==LATENCY:
        args = args.copy()
        op = args.pop('after_operation')
        after = app.diagnostics.completed_input(session,op)
        return dict(wait_step(app,session,prepare(args),version,after,tree),operation=op)
    if name==WAIT:
        return wait_step(app,session,prepare(args),version,tree=tree)
    steps = args.get('steps')
    if not isinstance(steps,list) or not 1<=len(steps)<=10 or type(args.get('stop_on_failure',True)) is not bool:
        raise ValueError('需要 1–10 个步骤，stop_on_failure 必须为布尔值')
    plan = [prepare(s) for s in steps]
    if sum(s.get('timeout_ms',3000) for s in plan)>30000:
        raise ValueError('用例总等待预算不能超过 30 秒')
    start = time.monotonic()
    title=args.get('title','')
    if not isinstance(title,str) or len(title)>100 or any(not c.isprintable() for c in title):
        raise ValueError('用例标题限 100 个可显示字符')
    title=title.strip() or plan[0].get('label','').strip() or '未命名用例'
    rows=[]
    run=object()
    state='已中断'
    try:
        for i,step in enumerate(plan,1):
            with session.frame_lock:
                session.running_cases[run]=dict(title=title,index=i,total=len(plan),state='执行中')
            result=wait_step(app,session,step,version,tree=tree,min_capture_ms=min_capture_ms)
            rows.append(dict(result,index=i,label=step.get('label','')))
            if not result['matched'] and args.get('stop_on_failure',True):
                break
        passed=sum(r['matched'] for r in rows)
        state='通过' if passed==len(plan) else '未通过'
    finally:
        with session.frame_lock:
            session.last_case=dict(session.running_cases.pop(run,{}),state=state)
    return dict(title=title,passed=passed==len(plan),total=len(plan),succeeded=passed,failed=len(rows)-passed,
                skipped=len(plan)-len(rows),finished_ms=int(time.time()*1000),
                steps=rows,elapsed_ms=round(1000*(time.monotonic()-start),2))


def sync_result(frame,logical,threshold,reused):
    sampled = frame['sampled']
    main,aux = frame['main_ms'],frame['secondary_ms']
    if not 0<min(main,aux)<=max(main,aux)<=sampled:
        raise ValueError('主副屏收帧时间不可用')
    metrics = {k:frame[k] for k in ('sampled','main_ms','secondary_ms','main_frame','secondary_frame',
                                    'mean_rgb_delta','geometry_version') if k in frame}
    return dict(display_id=logical,reused=reused,**metrics,secondary_minus_main_ms=aux-main,
                main_age_ms=sampled-main,secondary_age_ms=sampled-aux,
                within_skew=abs(aux-main)<=threshold,max_skew_ms=threshold)
