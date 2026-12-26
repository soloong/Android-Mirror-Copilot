"""Benchmark an existing Mirror Copilot for Android desktop stream without sending input."""
import argparse
import json
import os
from pathlib import Path
from statistics import median
import subprocess
import sys
import time

clock = time.perf_counter
parser = argparse.ArgumentParser()
parser.add_argument('--window', default='main')
parser.add_argument('--rounds', type=int, default=10, choices=range(2, 51))
parser.add_argument('--save', type=Path)
args = parser.parse_args()
apps = [Path.home()/'Applications', Path('/Applications')]
entry = next((p for root in apps if (p:=root/'Mirror Copilot for Android.app/Contents/Resources/Mirror/copilot_mcp.py').is_file()), None)
if not entry:
    sys.exit('未找到 Mirror Copilot for Android.app')
env = os.environ.copy()
env.pop('ANDROID_MIRROR_SMOKE', None)
p = subprocess.Popen([sys.executable, '-B', str(entry)], stdin=subprocess.PIPE,
                     stdout=subprocess.PIPE, text=True, env=env)
counter = 0

def send(name, options):
    global counter
    counter += 1
    msg = dict(jsonrpc='2.0',id=counter,method='tools/call',
               params=dict(name='mirror_'+name, arguments=dict(window_id=args.window, **options)))
    print(json.dumps(msg), file=p.stdin, flush=True)
    return counter

def receive():
    reply = json.loads(p.stdout.readline())
    if 'error' in reply:
        raise RuntimeError(reply['error']['message'])
    result = reply['result']
    if result.get('isError'):
        raise RuntimeError(result['content'][-1]['text'])
    return reply['id'], json.loads(result['content'][-1]['text'])

def call(name, **options):
    key = send(name,options)
    ident,value = receive()
    assert ident == key
    return value

def run(calls, concurrent):
    pending, values, latency = {}, {}, {}
    begin = clock()
    def read():
        ident,value = receive()
        i,started = pending.pop(ident)
        latency[i] = (clock()-started)*1000
        values[i] = value
    for i,(name,options) in enumerate(calls):
        started = clock()
        pending[send(name,options)] = i,started
        if not concurrent:
            read()
    while pending:
        read()
    total = (clock()-begin)*1000
    shot = values[0]
    texts = [values[i] for i,(name,_) in enumerate(calls) if name=='ocr']
    assert shot['source']=='stream' and shot['image_width']>0 and shot['image_height']>0
    assert values[2].get('baseline_id') and values[3]['stream']['session']==session
    assert all(v['serial']==serial and v['frame']>0 for v in texts)
    return dict(ms=round(total,2),shot_ms=round(latency[0],2),ocr_ms=round(latency[1],2),
                cached=sum(bool(v.get('cached')) for v in texts),ocr_count=len(texts),
                frames=[v['frame'] for v in texts],shot_frame=shot['frame'])

def stats():
    diag=call('diagnose')
    if not diag.get('active') or diag['stream']['session']!=session:
        raise RuntimeError('投屏会话已变化，停止测速')
    return diag['queues']['ocr']['merged']

try:
    status=call('status')['stream']
    if not status or not status['frame_count']:
        sys.exit('请在 Mirror Copilot for Android 中启动投屏，出现画面后再测速。')
    session,serial=status['session'],status['serial']
    base=[('screenshot',{}),('ocr',{}),('observe',dict(condition='baseline')),('stream_health',{})]
    warm=run(base,False)
    print('已预热。仅测试当前投屏，不会操作设备。',flush=True)
    report={}
    for name,calls in [('四项混合读取',base),('七项读取（含四次 OCR）',base+[('ocr',{})]*3)]:
        before=stats()
        rows={'串行':[],'并发':[]}
        for n in range(args.rounds):
            for mode in (list(rows) if n%2==0 else list(rows)[::-1]):
                rows[mode].append(run(calls,mode=='并发'))
            print('.',end='',flush=True)
            time.sleep(.1)
        merged=stats()-before
        print('\n'+name)
        times=[]
        for mode,data in rows.items():
            total,shot,ocr=[median(row[k] for row in data) for k in ('ms','shot_ms','ocr_ms')]
            times.append(total)
            hits=sum(r['cached'] for r in data)
            count=sum(r['ocr_count'] for r in data)
            print(f'{mode}中位数 {total:.2f} ms，截图 {shot:.2f} ms，首个 OCR 请求 {ocr:.2f} ms，缓存 {hits}/{count}')
        print(f'整组耗时变化 {(times[1]/times[0]-1)*100:+.1f}%，窗口 OCR 合并计数增加 {merged}',flush=True)
        report[name]=dict(rows=rows,merged=merged)
    if args.save:
        args.save.write_text(json.dumps(report,ensure_ascii=False,indent=2))
except RuntimeError as error:
    sys.exit(str(error))
finally:
    p.stdin.close()
    p.wait()
