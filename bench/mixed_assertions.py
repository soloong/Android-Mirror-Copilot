"""Read-only repeatability test for an already streaming smoke build."""
import json
import os
from pathlib import Path
from statistics import median
import subprocess
import sys
import time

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
    return val,ms

try:
    assert call('status')[0]['stream']['serial']==sys.argv[2]
    page,_=call('inspect',source='activity_views',incremental=False)
    lines=[l for l in page['lines'] if len(l['text'].strip())>=2]
    node=next(n for n in page['ui']['nodes'] if n['resource-id'])
    target=lines[0]['text']
    cond=[dict(ocr=target,exact=True),dict(ui=node['resource-id'],exact=True),dict(color='ffffff',tolerance=24,min_pixels=20)]
    def run(conditions,timeout,wrong_index=None):
        v,t=call('run_case',steps=[dict(conditions=conditions,timeout_ms=timeout)])
        ch=v['steps'][0]['checks']
        print([x['passed'] for x in ch],ch[2]['pixels'],round(t,2),flush=True)
        assert [x['passed'] for x in ch]==[j!=wrong_index for j in range(3)]
        return v['passed'],t
    wins=[];times=[]
    for n in range(8):
        ok,t=run(cond,1700);wins.append(ok);times.append(t)
    print('passes',sum(wins),'median',round(median(times),2),flush=True)
    for i,wrong in enumerate([dict(ocr='AC_test_missing_73289'),dict(ui='AC_test_missing_73289'),dict(color='ffffff',tolerance=24,min_pixels=901,box=[0,0,30,30])]):
        negative=cond.copy();negative[i]=wrong
        assert not run(negative,950,i)[0]
finally:
    p.stdin.close();p.wait()
