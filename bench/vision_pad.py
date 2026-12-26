"""Smoke-only, read-only. Pillow + NumPy are independent PNG oracles, not runtime dependencies."""
import base64
import io
import json
import os
from pathlib import Path
from statistics import median
import subprocess
import sys
import time
import numpy as np
from PIL import Image

app=Path(sys.argv[1])/'Contents/Resources/Mirror'
env=dict(os.environ,ANDROID_MIRROR_SMOKE='1')
p=subprocess.Popen([sys.executable,'-B',str(app/'copilot_mcp.py')],text=True,env=env,
                   stdin=subprocess.PIPE,stdout=subprocess.PIPE)
def call(name,**args):
    start=time.perf_counter()
    msg=dict(jsonrpc='2.0',id=1,method='tools/call',params=dict(name='mirror_'+name,arguments=args))
    print(json.dumps(msg),file=p.stdin,flush=True)
    reply=json.loads(p.stdout.readline())
    r=reply['result']
    if r.get('isError'):raise RuntimeError(r['content'][-1]['text'])
    val=json.loads(r['content'][-1]['text'])
    ms=(time.perf_counter()-start)*1000
    if len(r['content'])>1:
        val['pixels']=np.asarray(Image.open(io.BytesIO(base64.b64decode(r['content'][0]['data']))).convert('RGB'))
    return val,ms

def bounds(mask):
    rows=np.flatnonzero(mask.any(axis=1))
    cols=np.flatnonzero(mask.any(axis=0))
    if not len(cols):return None
    return [cols[0],rows[0],cols[-1]-cols[0]+1,rows[-1]-rows[0]+1]

def report(name,t):
    print(name,'n',len(t),'median',round(median(t),2),'p95',round(float(np.percentile(t,95)),2),flush=True)

def hexcolor(pixel):
    return bytes(pixel).hex()

def main():
    for _ in range(90):
        s=call('status')[0]['stream']
        if s and s['frame_count']:break
        time.sleep(.25)
    assert s and s['serial']==sys.argv[2] and s['frame_count']
    if '--analysis' in sys.argv:
        frozen,_=call('compare',include_png=True)
        img=frozen['pixels']
        verified=0
        for level in [255,0,128,32,224]:
            measured,_=call('visual_focus',color=('%02x'%level)*3,tolerance=16,
                            frame_id=frozen['frame_id'],limit=10)
            mask=np.abs(img.astype(np.int16)-level).max(axis=2)<=16
            for c in measured['candidates']:
                x,y,w,h=c['box']
                m=mask[y:y+h,x:x+w]
                assert m[0].any() and m[-1].any() and m[:,0].any() and m[:,-1].any()
                assert c['center']==[x+w//2,y+h//2]
                assert c['margins']==[x,y,img.shape[1]-x-w,img.shape[0]-y-h]
                verified+=1
        print('real candidate edge/center/margins checked',verified,flush=True)
        cond=[dict(color='000000',tolerance=255,box=[0,0,30,20],min_pixels=600),
              dict(color='ffffff',box=[0,0,30,20],min_pixels=601,absent=True)]
        for name,args in [('visual_focus',dict(color='ffffff',tolerance=16)),
                          ('wait_visual',dict(conditions=cond)),
                          ('run_case',dict(steps=[dict(conditions=cond)]*3))]:
            times=[]
            for i in range(20):
                v,ms=call(name,**args)
                times.append(ms)
                if name=='visual_focus':
                    assert v['count']>=len(v['candidates'])
                elif name=='wait_visual':
                    assert v['matched'] and v['checks'][0]['pixels']==600
                else:
                    assert v['passed'] and v['succeeded']==3
            report(name,times)
        fail,_=call('run_case',steps=[dict(conditions=[dict(cond[1],absent=False)],timeout_ms=300),dict(conditions=cond)])
        assert not fail['passed'] and fail['skipped']==1
        print('negative OK',fail['elapsed_ms'],flush=True)
        print(call('display_screenshot')[0]['displays'],flush=True)
        cold,ms=call('sync_displays',display_id=2)
        print('cold pair',ms,cold,flush=True)
        times=[]
        offsets=[]
        for _ in range(20):
            v,ms=call('sync_displays',display_id=2)
            assert v['reused'] and v['secondary_minus_main_ms']==v['main_age_ms']-v['secondary_age_ms']
            offsets.append(v['secondary_minus_main_ms'])
            times.append(ms)
            time.sleep(.06)
        report('warm pair',times)
        print('signed skew range',min(offsets),max(offsets),'last',v,flush=True)
        return
    a,cold=call('compare',include_png=True)
    time.sleep(.22)
    b,_=call('compare',include_png=True)
    ref=a['frame_id']; second=b['frame_id']
    img=a['pixels']; h,w,_=img.shape
    print('resolution',w,h,'first baseline + PNG',round(cold,2),flush=True)
    diff=np.abs(img.astype(np.int16)-b['pixels']).max(axis=2)
    for tol in (0,2,8,16,32):
        value,_=call('compare',reference_id=ref,frame_id=second,tolerance=tol)
        mask=diff>tol
        assert value['changed_pixels']==int(mask.sum()) and value['changed_box']==bounds(mask)
        assert value['max_delta']==int(diff.max())
    print('diff 5/5 pixels',int((diff>0).sum()),flush=True)
    rng=np.random.default_rng(909)
    points=[(int(x),int(y)) for x,y in zip(rng.integers(w,size=20),rng.integers(h,size=20))]
    arr=img.astype(np.int16)
    for i,(x,y) in enumerate(points):
        tol=i%3*4
        color=img[y,x]
        mask=np.abs(arr-color).max(axis=2)<=tol
        r,_=call('find_color',color=hexcolor(color),frame_id=ref,tolerance=tol)
        assert r['pixels']==int(mask.sum()) and r['bounds']==bounds(mask)
        assert r['first']==list(reversed(np.unravel_index(mask.argmax(),mask.shape)))
    print('color 20/20 distinct',len(set(hexcolor(img[y,x]) for x,y in points)),flush=True)
    candidates=[]
    for y in range(0,h-32,40):
        for x in range(0,w-32,40):
            candidates.append((img[y:y+32,x:x+32].mean(axis=2).std(),[x,y,32,32]))
    boxes=[box for _,box in sorted(candidates,reverse=True)[:24]]
    assert len(boxes)==24
    found=first=stable=stable_found=0
    for x,y,tw,th in boxes:
        box=[x,y,tw,th]
        crop=img[y:y+th,x:x+tw]
        for target,pixels in [(ref,img),(second,b['pixels'])]:
            r,_=call('find_image',template_id=ref,template_box=box,frame_id=target,limit=10)
            locs=[m['box'] for m in r['matches']]
            for l,t,_,_ in locs:
                assert np.array_equal(pixels[t:t+th,l:l+tw],crop)
            if target==ref:
                found+=box in locs
                first+=locs[:1]==[box]
            elif np.array_equal(pixels[y:y+th,x:x+tw],crop):
                stable+=1
                stable_found+=box in locs
    print('same-frame first/top10',first,found,'of',len(boxes),'cross-frame unchanged',stable_found,'of',stable,flush=True)
    for tol in [8,24,48]:
        expected=located=matches=best=0
        for x,y,tw,th in boxes:
            box=[x,y,tw,th]
            eligible=diff[y:y+th,x:x+tw].max()<=tol
            expected+=int(eligible)
            r,_=call('find_image',frame_id=second,template_id=ref,template_box=box,tolerance=tol,limit=10)
            best+=int(bool(r['matches']) and r['matches'][0]['box']==box)
            assert not any(a['mean_delta']>b['mean_delta'] for a,b in zip(r['matches'],r['matches'][1:]))
            for m in r['matches']:
                l,t,_,_=m['box']
                assert np.abs(arr[y:y+th,x:x+tw]-b['pixels'][t:t+th,l:l+tw]).max()<=tol
                matches+=1
                if m['box']==box:located+=1
        print('cross-frame tolerance',tol,'eligible',expected,'located',located,'first',best,'all boxes',matches,flush=True)
    png_hits=0
    for x,y,tw,th in boxes[:8]:
        buf=io.BytesIO()
        Image.fromarray(img[y:y+th,x:x+tw]).save(buf,format='PNG')
        r,_=call('find_image',png_base64=base64.b64encode(buf.getvalue()).decode(),frame_id=ref)
        png_hits+=any(m['box']==[x,y,tw,th] for m in r['matches'])
    print('PNG positive',png_hits,'/8',flush=True)
    negative=0
    for _ in range(12):
        buf=io.BytesIO()
        Image.fromarray(rng.integers(256,size=(16,16,3),dtype=np.uint8)).save(buf,format='PNG')
        r,_=call('find_image',png_base64=base64.b64encode(buf.getvalue()).decode(),frame_id=ref)
        negative+=not r['matched']
    print('random negative',negative,'/12',flush=True)
    cases=[('find_color',dict(color=hexcolor(img[h//2,w//2]),tolerance=8)),
           ('find_image',dict(template_id=ref,template_box=boxes[0])),
           ('compare',dict(reference_id=ref)),('screenshot',{})]
    times=[[] for _ in cases]
    for _ in range(20):
        for i,(name,args) in enumerate(cases):
            _,ms=call(name,**args)
            times[i].append(ms)
    for (name,_),t in zip(cases,times): report('live '+name,t)
    selected=subprocess.check_output([str(app/'android-copilot'),'--device',sys.argv[2],'status','--json'],env=env)
    assert json.loads(selected)['stream']['session']==s['session']
    print('CLI serial OK',flush=True)
    cli=[]
    for _ in range(6):
        start=time.perf_counter()
        raw=subprocess.check_output([sys.executable,'-B',str(app/'android-copilot'),'--json','compare',
                                     '--frame-id',ref,'--reference-id',ref],env=env)
        assert json.loads(raw)['identical']
        cli.append((time.perf_counter()-start)*1000)
    report('CLI new process compare frozen',cli)
    assert call('status')[0]['stream']['session']==s['session']

try:main()
finally:
    p.stdin.close()
    p.wait()
