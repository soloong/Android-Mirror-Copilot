"""Public tool schemas and permission classification."""
import vision

VERSION = '3.1.0'
PROTOCOL_VERSIONS = ('2025-11-25', '2025-06-18', '2025-03-26')
PNG_SIGNATURE = b'\x89PNG\r\n\x1a\n'


def tool(name, description, properties=None, required=()):
    return dict(name=name, description=description, inputSchema={
        'type': 'object', 'properties': properties or {}, 'required': list(required),
        'additionalProperties': False,
    })


PACKAGE = {'package': {'type': 'string', 'maxLength': 255}}
COORDS = {k: {'type': 'integer', 'minimum': 1 if k in ('width', 'height') else 0, 'maximum': 65535}
          for k in ('x', 'y', 'width', 'height')}
SHOT_ID = {'type': 'string', 'description': '截图返回的 screenshot_id。提供后使用返回图像上的像素坐标，省略 width 和 height。'}
DURATION = {'type': 'integer', 'minimum': 0, 'maximum': 3000}

REGION = {'type':'array','minItems':4,'maxItems':4,'items':{'type':'integer','minimum':0},
          'description':'原投屏像素 [x,y,宽,高]'}
OBSERVE = {
    'condition':{'type':'string','enum':['baseline','compare','change','stable'],'default':'change'},
    'box':REGION, 'ignore':{'type':'array','items':REGION,'maxItems':8},
    'threshold':{'type':'number','exclusiveMinimum':0,'maximum':1,'default':.01},
    'delta':{'type':'integer','minimum':1,'maximum':255,'default':24},
    'timeout_ms':{'type':'integer','minimum':100,'maximum':15000,'default':3000},
    'stable_ms':{'type':'integer','minimum':50,'maximum':5000,'default':300},
}
NAV = {'type':'integer','enum':[4,19,20,21,22,23,66,82]}
STEP = {'key':NAV,'condition':{'type':'string','enum':['change','stable','text']},
        'text':{'type':'string','maxLength':200},'timeout_ms':OBSERVE['timeout_ms'],
        'threshold':OBSERVE['threshold']}
RUN = {'run_id': {'type':'string','pattern':'^[a-f0-9]{16}$'}}
PROFILE_QUERIES = frozenset(('mirror_profile_stop','mirror_profile_report','mirror_profile_status','mirror_regression_compare'))
PROFILE_TOOLS = [
    tool('mirror_case_record_start','自动测试 + Shell。开始收集当前投屏的导航和触控操作，semantic=true 时绑定唯一按钮标识或文字。',{**PACKAGE,'semantic':{'type':'boolean'}},('package',)),
    tool('mirror_case_record_stop','自动测试 + Shell。结束操作录制并生成待审查的 plan，不自动执行。'),
    tool('mirror_regression_start','自动测试 + Shell。先审查 plan，经用户确认执行和重复次数后传 confirm=true。失败即停，用 profile_status/report 读取结果。',{
        'matrix':{'type':'boolean'},'video':{'type':'boolean'},
        'plan':{'type':'object','description':'package, title, steps of action=key/tap/swipe, optional delay_ms and expect (visual assertion step)'},
        'rounds':{'type':'integer','minimum':1,'maximum':1000},
        'baseline':{'type':'object','description':'Previous report.baseline, same case and device'},
        'confirm':{'type':'boolean','const':True},'archive':{'type':'boolean','default':False}},('plan','confirm')),
    tool('mirror_regression_compare','自动测试 + Shell。对比同机型同用例的报告 baseline 字段，首项为参考。',{
        'baselines':{'type':'array','minItems':2,'maxItems':8,'items':{'type':'object'}}},('baselines',)),
    tool('mirror_runtime','自动测试 + Shell。读取指定默认进程 CPU、内存、线程、窗口、服务、近期异常和 gfxinfo。', PACKAGE, ('package',)),
    tool('mirror_profile_start','自动测试 + Shell。后台采样，返回 run_id。授权后才可启用 archive 本地归档，Perfetto 可能包含其他进程名。',{
        **PACKAGE,
        'seconds':{'type':'integer','minimum':2,'maximum':120,'default':15},
        'interval_s':{'type':'integer','minimum':1,'maximum':10,'default':2},
        'trace_seconds':{'type':'integer','minimum':0,'maximum':15,'default':0},
        'archive':{'type':'boolean','default':False}},('package',)),
    tool('mirror_profile_status','自动测试 + Shell。查看当前采集进度、趋势、异常和最新样本。',RUN,('run_id',)),
    tool('mirror_profile_stop','自动测试 + Shell。停止该窗口指定采集，保留已完成样本。',RUN,('run_id',)),
    tool('mirror_profile_report','自动测试 + Shell。获取已结束采集的 JSON 或独立 HTML，包含应用包名和性能数据。',{
        **RUN,'format':{'type':'string','enum':['json','html']}},('run_id',)),
]
PROFILE_NAMES = frozenset(item['name'] for item in PROFILE_TOOLS)

TOOLS = [
    tool('mirror_case_lab','Offline review only. Import Maestro, preview matrix, summarize HAR or compare reports.',{
        'operation':{'type':'string'},'bindings':{'type':'object'},'source':{'type':'string'},'plan':{'type':'object'},
        'reports':{'type':'array','items':{'type':'object'}},'har':{'type':'object'}},('operation',)),
    *PROFILE_TOOLS,
    tool('mirror_speed_status','Full 自动测试。读取桌面已启动的限速代理状态及 run_id。'),
    tool('mirror_speed_set','限当前桌面授权的代理。上下行 kbps，0 不限，延迟只在新建连接时生效。', {
        **RUN, **{key:{'type':'integer','minimum':0,'maximum':1000000} for key in ('down_kbps','up_kbps')},
        'delay_ms':{'type':'integer','minimum':0,'maximum':5000},
        'seconds':{'type':'integer','minimum':5,'maximum':900}},
        ('run_id','down_kbps','up_kbps','delay_ms','seconds')),
    tool('mirror_speed_release','解除限速，继续转发到授权到期。', RUN, ('run_id',)),
    tool('mirror_speed_stop','还原设备代理后关闭本次监听。', RUN, ('run_id',)),
    tool('mirror_timeline','只读当前窗口手动开启的变化历史与轨迹。指定 capture_id 取缩略图，不能用于输入坐标。',{
        'capture_id':{'type':'string','maxLength':36},'limit':{'type':'integer','minimum':1,'maximum':24}}),
    tool('mirror_sequence','仅自动测试。逐键验证，失败即停。每步默认等待变化，文字用 condition=text。不要重发已执行的步骤。',{
        'steps':{'type':'array','minItems':1,'maxItems':8,'items':{'type':'object','properties':STEP,
                  'required':['key'],'additionalProperties':False}}},('steps',)),
    *vision.catalog(tool,REGION),
    *vision.checks_catalog(tool,REGION),
    tool('mirror_windows','列出投屏窗口、设备序列号、会话和控制模式。'),
    tool('mirror_inspect','只读并行获取投屏 OCR、视频状态和控件焦点。source=none 跳过 ADB。控件与视频分别采样。',{
        'source':{'type':'string','enum':['activity_views','auto','none'],'default':'activity_views'},
        'incremental':{'type':'boolean','default':True}}),
    tool('mirror_click_text','仅自动测试。唯一完整文字匹配后点击一次，验证变化或 verify_text。重复或低置信度不点击。',{
        'text':{'type':'string','minLength':1,'maxLength':200},
        'verify_text':{'type':'string','minLength':1,'maxLength':200},
        'timeout_ms':OBSERVE['timeout_ms']},('text',)),
    tool('mirror_preheat','后台预热指定逻辑副屏视频至首帧，10 秒空闲释放。用 mirror_diagnose 查进度。',{
        'display_id':{'type':'integer','minimum':1,'maximum':2147483647}},('display_id',)),
    tool('mirror_diagnose','只读检查设备授权、ADB 枚举耗时、连接阶段、最近错误、收帧和绘制状态。'),
    tool('mirror_observe','只读。baseline 建立画面基准，compare 比较，change 等变化，stable 等稳定。网格区域只供变化判断，精测用 PNG。',{
        **OBSERVE,'baseline_id':{'type':'string'},'after_operation':{'type':'string'}}),
    tool('mirror_act_and_verify','仅自动测试。执行一次导航键或点击，验证画面变化、稳定或文字。超时先检查 sent，禁止盲目重发。',{
        **OBSERVE,**COORDS,'screenshot_id':SHOT_ID,'action':{'type':'string','enum':['key','tap']},
        'key':{'type':'integer','enum':[4,19,20,21,22,23,66,82]},
        'condition':{'type':'string','enum':['change','stable','text'],'default':'change'},
        'text':{'type':'string','maxLength':200}},('action',)),
    tool('mirror_devices', '列出 ADB 设备和连接状态。'),
    tool('mirror_stream_health', '查看投屏收帧、窗口显示时间和本机延迟估算，显示数据每 5 秒采样。'),
    tool('mirror_operation_history', '读取最近操作、耗时与 Logcat 同步状态。', {
        'limit': {'type': 'integer', 'minimum': 1, 'maximum': 1500, 'default': 30}}),
    tool('mirror_device_info', '查询投屏设备型号和系统，提供包名可查询应用版本，默认复用缓存。', {
        **PACKAGE, 'refresh': {'type': 'boolean', 'default': False}}),
    tool('mirror_list_apps', '只读列出当前 Android 用户的应用包名，默认第三方，可按包名片段过滤。', {
        'contains': {'type':'string','maxLength':255}, 'include_system': {'type':'boolean'},
        'limit': {'type':'integer','minimum':1,'maximum':500,'default':100}}),
    tool('mirror_push_file', '自动测试 + Shell + 本机文件传输授权。仅传用户明确指定的单个文件，须 confirm=true。默认 /sdcard/Download/，目录以 / 结尾，覆盖需 overwrite=true。', {
        'path': {'type':'string','maxLength':4096,'description':'电脑端绝对路径'},
        'destination': {'type':'string','maxLength':1024}, 'overwrite': {'type':'boolean'},
        'confirm': {'type':'boolean'}}, ('path','confirm')),
    tool('mirror_install_apk', '自动测试 + Shell + 本机文件传输授权。仅安装用户确认的本机单个 APK，须 confirm=true。覆盖升级另需 replace=true。', {
        'path': {'type':'string','maxLength':4096}, 'replace': {'type':'boolean'},
        'confirm': {'type':'boolean'}}, ('path','confirm')),
    tool('mirror_uninstall_apk', '自动测试 + Shell 授权。卸载当前用户应用并删除数据，须用户明确确认后传 confirm=true。',
         {**PACKAGE, 'confirm': {'type':'boolean'}}, ('package','confirm')),
    tool('mirror_clear_app_data', '自动测试 + Shell 授权。清除当前用户全部应用数据和登录状态，保留安装。须用户明确确认后传 confirm=true。',
         {**PACKAGE, 'confirm': {'type':'boolean'}}, ('package','confirm')),
    tool('mirror_start_app', '自动测试 + Shell 授权。按包名启动应用，可指定 tv=true 使用电视入口。',
         {**PACKAGE, 'tv': {'type':'boolean'}}, ('package',)),
    tool('mirror_stop_app', '自动测试 + Shell 授权。按包名强制停止当前用户应用。', PACKAGE, ('package',)),
    tool('mirror_send_text', '自动测试。向已聚焦的输入框发送文字，不按回车。默认直接输入可打印 ASCII，中文等会覆盖设备剪贴板并粘贴。禁止发送秘密，发送后核对画面。', {
        'text': {'type':'string','minLength':1,'maxLength':4096},
        'method': {'type':'string','enum':['auto','direct','paste']}}, ('text',)),
    tool('mirror_apk_info', '读取 APK 渠道、构建时间、提交和哈希。同一投屏内检查版本与更新时间后复用结果，refresh 强制拉取。', {
        **PACKAGE, 'refresh': {'type': 'boolean', 'default': False}}, ('package',)),
    tool('mirror_log_marks', '读取当前设备最近的 Logcat 操作标记。'),
    tool('mirror_log_sync', '仅自动测试。开启或关闭将后续操作标记同步到设备 Logcat。', {
        'enabled': {'type': 'boolean'}}, ('enabled',)),
    tool('mirror_adb_shell', '仅自动测试且已单独授权 Shell。对当前投屏设备执行一条 adb shell 命令，最多等待 10 秒。', {
        'command': {'type': 'string', 'maxLength': 3000}}, ('command',)),
    tool('mirror_tap', '仅自动测试。按投屏画面的像素坐标点击，duration_ms 可指定长按时间。', {
        **COORDS, 'screenshot_id': SHOT_ID, 'duration_ms': DURATION}, ('x','y')),
    tool('mirror_swipe', '仅自动测试。从投屏像素坐标 x,y 滑到 end_x,end_y。', {
        **COORDS, 'screenshot_id': SHOT_ID, 'end_x': COORDS['x'], 'end_y': COORDS['y'], 'duration_ms': DURATION},
        ('x','y','end_x','end_y')),
    tool('mirror_map_point', '只读。将截图上的点换算为投屏坐标，支持预览缩放和局部裁剪。', {
        'screenshot_id': SHOT_ID, 'x': COORDS['x'], 'y': COORDS['y']}, ('screenshot_id','x','y')),
    tool('mirror_status', '查看当前投屏设备和控制权。'),
    tool('mirror_press_keys', '在当前投屏设备批量短按。先在应用中接管为自动测试。', {
        'keys': {'type': 'array', 'items': {'type': 'integer', 'minimum': 0, 'maximum': 1000},
                 'minItems': 1, 'maxItems': 32, 'description': 'Android KeyCode。方向键 19–22，确定 23，返回 4。'},
        'interval_ms': {'type': 'integer', 'minimum': 0, 'maximum': 500, 'default': 100},
    }, ('keys',)),
    tool('mirror_display_screenshot', '只读截取当前投屏设备的指定副屏。省略 ID 列出逻辑屏及物理映射。副屏坐标不可发送到主屏。', {
        'display_id': {'type':'integer','minimum':1,'maximum':2147483647,'description':'Android 逻辑副屏 ID，含虚拟屏。'},
        'transport': {'type':'string','enum':['auto','stream','adb'],'default':'auto',
                      'description':'逻辑屏预览复用视频流，物理屏 PNG 默认走 ADB。'},
        'physical_id': {'type':'string','pattern':'^[0-9]{1,20}$','description':'已映射副屏的物理 ID 字符串，与 display_id 二选一。'},
        'mode': {'type':'string','enum':['preview','detail','png'],'default':'preview',
                 'description':'默认长边最多 960 的 JPEG。detail 原尺寸 JPEG，png 保存副屏画面。'},
    }),
    tool('mirror_screenshot', '读取当前已显示的投屏帧。默认 JPEG 长边最多 960，细节优先用 box 裁剪。仅需文字请用 mirror_ocr。', {
        'after_operation': {'type':'string','description':'按键 operations 末项或触控 id。只返回该操作完成后桥接收到的画面，不保证应用已响应。'},
        'after_screenshot': {'type':'string','description':'上次的 screenshot_id。只返回更新的显示帧。'},
        'timeout_ms': {'type':'integer','minimum':100,'maximum':10000,'default':5000},
        'mode': {'type': 'string', 'enum': ['preview', 'detail', 'png'], 'default': 'preview',
                 'description': 'preview 预览，detail 原尺寸 JPEG，png 无损保存已解码帧。'},
        'box': {'type': 'array', 'minItems': 4, 'maxItems': 4, 'items': {'type': 'integer', 'minimum': 0},
                'description': '在原投屏帧上先裁剪 [x,y,宽,高]，坐标不随预览缩放。'},
    }),
    tool('mirror_ui_state', '读取当前页面的控件和焦点，可按文本或资源 ID 定位，无需截图。', {
        'contains': {'type': 'string', 'maxLength': 200},
        'source': {'type': 'string', 'enum': ['auto', 'activity_views'], 'default': 'auto',
                   'description': '播放器持续渲染时选 activity_views，直接按资源 ID 和焦点查找。'},
    }),
    tool('mirror_launch_link', '在自动测试模式下，使用明确指定的包名和自定义协议或 HTTPS 链接打开应用。', {
        'uri': {'type': 'string', 'maxLength': 4096},
        'package': {'type': 'string', 'maxLength': 255},
    }, ('uri','package')),
    tool('mirror_mark', '向当前设备的 Logcat 写标记，返回用于查询的操作编号。先在应用中接管为自动测试。', {
        'label': {'type': 'string', 'maxLength': 200},
    }, ('label',)),
    tool('mirror_read_log', '读取标记所在行及其后的 Logcat。建议先打标记再执行操作。', {
        'marker_id': {'type': 'string'},
        'lines': {'type': 'integer', 'minimum': 20, 'maximum': 2000, 'default': 500},
    }, ('marker_id',)),
    tool('mirror_run_script', '在服务端运行临时指令，立即返回 run_id。需接管为自动测试。支持 keys、wait、focus、tree、mark、log 和 adb shell。含 Shell 的指令需单独授权。', {
        'script': {'type': 'string', 'maxLength': 8000, 'description': '每行一条，最多 20 条，如 keys 20 23、wait 500、tree 播放台。'},
        'interval_ms': {'type': 'integer', 'minimum': 0, 'maximum': 500, 'default': 250},
        'marker_id': {'type': 'string', 'description': '供省略编号的 log 指令使用的起始标记。'},
    }, ('script',)),
    tool('mirror_script_status', '根据 run_id 读取当前行和已完成的结果。用返回的 next_step 作为下次的 from_step，只读取新增结果。', {
        'run_id': {'type': 'string'},
        'from_step': {'type': 'integer', 'minimum': 0, 'maximum': 20, 'default': 0},
    }, ('run_id',)),
    tool('mirror_stop_script', '停止这组临时指令的后续步骤。', {'run_id': {'type': 'string'}}, ('run_id',)),
]


for definition in TOOLS:
    if definition['name'] in ('mirror_case_lab','mirror_timeline',*vision.NAMES,vision.WAIT,vision.CASE,vision.LATENCY,vision.FOCUS,vision.PAIR,'mirror_windows','mirror_inspect','mirror_preheat','mirror_observe','mirror_diagnose','mirror_devices', 'mirror_status', 'mirror_stream_health',
            'mirror_list_apps', 'mirror_operation_history', 'mirror_device_info', 'mirror_apk_info',
            'mirror_log_marks', 'mirror_display_screenshot', 'mirror_map_point', 'mirror_screenshot', 'mirror_ui_state', 'mirror_read_log', 'mirror_script_status'):
        definition['annotations'] = {'readOnlyHint': True}


WRITES = frozenset(t['name'] for t in TOOLS if not t.get('annotations',{}).get('readOnlyHint'))


# Browser access is deliberately narrower than the full MCP tool set.
PANEL_TOOLS = PROFILE_NAMES | frozenset(('mirror_speed_status','mirror_speed_set','mirror_speed_release','mirror_speed_stop')) | frozenset(('mirror_case_lab','mirror_sequence', 'mirror_press_keys', 'mirror_ui_state', 'mirror_mark', 'mirror_read_log',
                         vision.CASE, vision.FOCUS, vision.PAIR, vision.LATENCY, 'mirror_inspect', 'mirror_compare'))


