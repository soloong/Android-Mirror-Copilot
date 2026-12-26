"""Read-only benchmark against an isolated --ocr --bench smoke window."""
import os, subprocess, sys, json, time, statistics
from pathlib import Path
app=Path(sys.argv[1])
p=subprocess.Popen([sys.executable,'-B',str(app/'Contents/Resources/Mirror/copilot_mcp.py')],
    stdin=subprocess.PIPE,stdout=subprocess.PIPE,text=True,env=dict(os.environ,ANDROID_MIRROR_SMOKE='1'))
def rpc(method,**params):
    print(json.dumps(dict(jsonrpc='2.0',id=1,method=method,params=params)),file=p.stdin,flush=True)
    response=json.loads(p.stdout.readline())
    if 'error' in response: raise RuntimeError(response['error'])
    return response['result']
def call(name,**args):
    start=time.monotonic()
    result=rpc('tools/call',name='mirror_'+name,arguments=args)
    elapsed=round((time.monotonic()-start)*1000,1)
    if result.get('isError'):raise RuntimeError(result['content'][-1]['text'])
    value=json.loads(result['content'][-1]['text'])
    return value,elapsed
def measure(name,count=5,**args):
    times=[]; hits=[];frames=[]
    for _ in range(count):
        if _ and name=="display_screenshot": time.sleep(.2)
        value,ms=call(name,**args)
        times.append(ms)
        hits.append(value.get('cached',value.get('reused')))
        frames.append(value.get('frame'))
    print(name,args,times,'median',statistics.median(times),'hits',hits,'frames',frames,flush=True)
    return value
try:
    version=rpc('initialize')['serverInfo']['version']
    print(version,flush=True)
    for _ in range(180):
        status=call('status')[0]['stream']
        if status and status['frame_count']: break
        if not status and _>12:
            print(call('diagnose')[0]['stream'],flush=True)
            break
        time.sleep(.25)
    assert status and status['serial']==sys.argv[2]
    display=int(sys.argv[3])
    if '--page' not in sys.argv and '--warm' not in sys.argv: print(call('display_screenshot'),flush=True)
    if '--page' in sys.argv:
        from concurrent.futures import ThreadPoolExecutor
        def separate(name,**args):
            msg=dict(jsonrpc='2.0',method='tools/call',id=1,params=dict(name='mirror_'+name,arguments=args))
            reply=json.loads(subprocess.check_output(p.args,input=json.dumps(msg)+'\n',text=True,
                             env=dict(os.environ,ANDROID_MIRROR_SMOKE='1')))['result']
            return 'error' if reply.get('isError') else 'ok'
        with ThreadPoolExecutor(max_workers=3) as pool:
            wait=pool.submit(separate,'observe',condition='stable',stable_ms=1500,timeout_ms=2000)
            time.sleep(.25)
            reads=[pool.submit(separate,name) for name in ('ocr','screenshot')]
            print('concurrent observe/ocr/screenshot',wait.result(),*[r.result() for r in reads],flush=True)
        measure('ocr',1)
        for _ in range(2):
            _,a=call('ocr')
            _,b=call('ui_state',source='activity_views')
            page,c=call('inspect')
            print('serial vs inspect',round(a+b,1),c,'ui',page['ui'].get('source'),
                  'incremental',page.get('incremental'),'cached',page.get('cached'),flush=True)
    if '--page' in sys.argv or '--warm' in sys.argv:
        start=time.monotonic()
        print(call('preheat',display_id=display),flush=True)
        for _ in range(50):
            aux=call('diagnose')[0]['secondary']
            if not aux: raise RuntimeError('main session closed during warmup')
            if not aux['warming']: break
            if _%3==0: print('packets',aux['packets'],flush=True)
            time.sleep(1)
        print('warm',round(1000*(time.monotonic()-start)),aux,flush=True)
        assert not aux['warming'] and aux['active'] and not aux['warm_error']
        assert measure('display_screenshot',5,display_id=display)['reused']
        assert call('status')[0]['stream']['session']==status['session']
        sys.exit(0)
    start=measure('screenshot')
    measure('screenshot',3,mode='png')
    measure('ocr',4)
    measure('ocr',5,box=[10,10,200,45])
    if version!='0.5.4':
        print(call('diagnose'),flush=True)
        print(call('observe',condition='stable',box=[0,0,80,40],timeout_ms=1200),flush=True)
        measure('display_screenshot',5,display_id=display,transport='adb')
    a=call('screenshot')[0]
    measure('display_screenshot',5,display_id=display)
    try:
        b=call('screenshot',after_screenshot=a['screenshot_id'])[0]
    except RuntimeError as exc:
        print('fresh frame unavailable',exc,flush=True)
        b=call('screenshot')[0]
    print('main stream/drawn',b['stream_frame']-a['stream_frame'],b['frame']-a['frame'],flush=True)
    for shot in (start,a,b):
        pt=call('map_point',screenshot_id=shot['screenshot_id'],x=shot['image_width']//2,y=shot['image_height']//2)[0]
        print('center',pt,flush=True)
        assert abs(pt['x']-shot['width']//2)<=1 and abs(pt['y']-shot['height']//2)<=1
    assert call('status')[0]['stream']['session']==status['session']
    if version!='0.5.4':
        time.sleep(12)
        print('idle',call('diagnose')[0].get('secondary'),flush=True)
finally:
    p.stdin.close()
    p.wait()
