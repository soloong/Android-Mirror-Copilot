"""Read-only stdio, window routing, cancellation and timing test (isolated smoke app)."""
import json,os,subprocess,sys,time
from pathlib import Path
entry=Path(sys.argv[1])/'Contents/Resources/Mirror/copilot_mcp.py'
p=subprocess.Popen([sys.executable,'-B',str(entry)],stdin=subprocess.PIPE,stdout=subprocess.PIPE,
    text=True,env=dict(os.environ,ANDROID_MIRROR_SMOKE='1'))
start={}
replies={}
def send(i,name,**args):
    start[i]=time.monotonic()
    print(json.dumps(dict(jsonrpc='2.0',id=i,method='tools/call',params=dict(name='mirror_'+name,
        arguments=args))),file=p.stdin,flush=True)
def receive(i,error=False):
    while i not in replies:
        reply=json.loads(p.stdout.readline())
        k=reply['id']
        r=reply['result']
        value=json.loads(r['content'][-1]['text'])
        ms=round(1000*(time.monotonic()-start[k]),1)
        replies[k]=value,ms,bool(r.get('isError'))
    value,ms,failed=replies.pop(i)
    if error!=failed: raise RuntimeError(value if failed else 'expected failure')
    return value,ms
try:
    for n in range(100):
        send(1,'windows')
        windows=receive(1)[0]
        if len(windows)==2 and windows[0]['serial']==sys.argv[2]:
            send(2,'status')
            stream=receive(2)[0]['stream']
            if stream and stream['frame_count']:break
        time.sleep(.4)
    else: raise RuntimeError('missing live stream or second window')
    child=windows[1]['window_id']
    send(3,'status',window_id=child)
    assert receive(3)[0]['stream'] is None
    send(4,'status',window_id='absent')
    receive(4,True)
    print('window isolation OK',flush=True)
    send(10,'observe',condition='stable',stable_ms=2000,timeout_ms=3000)
    time.sleep(.15)
    send(11,'screenshot')
    for i in range(12,16):send(i,'ocr')
    send(16,'record_status')
    send(17,'tasks')
    print('pending',len(receive(17)[0]),flush=True)
    shot,ms=receive(11)
    print('shot',ms,'ms during observe',flush=True)
    send(18,'map_point',x=shot['image_width']//2,y=shot['image_height']//2,screenshot_id=shot['screenshot_id'])
    point=receive(18)[0]
    assert abs(point['x']-shot['width']//2)<=1 and abs(point['y']-shot['height']//2)<=1
    print('center',point,'record status',receive(16)[1],flush=True)
    print('ocr frames',[receive(i)[0]['frame'] for i in range(12,16)],flush=True)
    elapsed=receive(10)[1]
    assert ms+150<elapsed
    print('observe',elapsed,flush=True)
    send(20,'observe',condition='stable',stable_ms=4000,timeout_ms=6000)
    time.sleep(.25)
    send(21,'tasks')
    job=next(j for j in receive(21)[0] if j['name']=='mirror_observe')
    send(22,'cancel',task_id=job['task_id'])
    assert receive(22)[0]['requested']
    print('cancel',receive(20,True),flush=True)
    send(23,'observe',condition='baseline')
    print('new baseline ms',receive(23)[1],flush=True)
    send(24,'observe',condition='stable',stable_ms=3000,timeout_ms=5000,task_timeout_ms=250)
    deadline=receive(24,True)
    print('deadline',deadline,flush=True)
    assert 200<=deadline[1]<1100
    send(25,'diagnose')
    print('queues',receive(25)[0]['queues'],flush=True)
    if '--audit' in sys.argv:
        for i,(name,args) in enumerate([
                ('capabilities',{}),('devices',{}),('stream_health',{}),('operation_history',{}),
                ('device_info',{}),('inspect',{}),('ui_state',dict(source='activity_views')),
                ('ocr',dict(box=[0,0,200,40])),('screenshot',dict(mode='png')),
                ('display_screenshot',{}),('log_marks',{})],30):
            send(i,name,**args)
            value,ms=receive(i)
            print('read OK',name,ms,flush=True)
        send(50,'preheat',display_id=2)
        receive(50)
        for i in range(35):
            send(51,'diagnose')
            aux=receive(51)[0]['secondary']
            if not aux['warming']:break
            time.sleep(1)
        print('secondary ready',aux['active'],aux['warm_error'],flush=True)
        if aux['active'] and not aux['warming']:
            send(52,'observe',condition='stable',timeout_ms=1500,stable_ms=600)
            send(53,'display_screenshot',display_id=2)
            send(54,'ocr')
            print('secondary reused',receive(53)[0]['reused'],'ocr ms',receive(54)[1],
                  'observe ms',receive(52)[1],flush=True)
finally:
    p.stdin.close()
    p.wait()
