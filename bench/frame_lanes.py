"""Isolated Pad benchmark. A smoke-only 350 ms delay emulates waiting on a main snapshot."""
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
def send(name,**args):
    msg=dict(jsonrpc='2.0',id=name,method='tools/call',params=dict(name='mirror_'+name,arguments=args))
    print(json.dumps(msg),file=p.stdin,flush=True)

def receive():
    reply=json.loads(p.stdout.readline())
    r=reply['result']
    if r.get('isError'):raise RuntimeError(r['content'][-1]['text'])
    return reply['id'],json.loads(r['content'][-1]['text'])

def main():
    send('status')
    stream=receive()[1]['stream']
    assert stream and stream['serial']==sys.argv[2] and stream['frame_count']
    send('sync_displays',display_id=2)
    receive()
    results={k:[] for k in ('screenshot','find_color','sync_displays')}
    for _ in range(12):
        start=time.monotonic()
        send('screenshot',mode='preview')
        time.sleep(.04)
        other=time.monotonic()
        send('find_color',color='ffffff',tolerance=16)
        send('sync_displays',display_id=2)
        for i in range(3):
            name,v=receive()
            if name=='sync_displays':assert v['reused']
            if name=='screenshot':assert v['source']=='stream'
            results[name].append(1000*(time.monotonic()-(start if name=='screenshot' else other)))
    assert min(results['screenshot'])>=350
    for key,values in results.items():
        print(key,len(values),'median',round(median(values),2),'max',round(max(values),2),flush=True)
    send('diagnose')
    queues=receive()[1]['queues']
    print('queues',queues,flush=True)
    assert all(q['pending']==0 for q in queues.values())

try:main()
finally:
    p.stdin.close()
    p.wait()
