"""Exercise the native publisher, local browser receiver and a fake model."""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import time
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'realtime'))
from receiver import Receiver

class Model(BaseHTTPRequestHandler):
    samples=0
    def do_POST(self):
        payload=json.loads(self.rfile.read(int(self.headers['Content-Length'])))
        assert payload['messages'][0]['content'][1]['image_url']['url'].startswith('data:image/jpeg;base64,/9j/')
        Model.samples+=1
        self.send_response(200)
        self.end_headers()
        self.wfile.write(json.dumps(dict(choices=[dict(message=dict(content='向右'))])).encode())


with ThreadingHTTPServer(('127.0.0.1',0),Model) as model, Receiver(0,'fixture',model.server_port) as receiver, tempfile.TemporaryDirectory() as profile:
    for srv in [model,receiver]:
        threading.Thread(target=srv.serve_forever,daemon=True).start()
    chrome='/Applications/Google Chrome.app/Contents/MacOS/Google Chrome'
    browser=subprocess.Popen([chrome,'--headless','--user-data-dir='+profile,'--no-first-run',
        '--disable-background-networking','--disable-component-update','--disable-sync',receiver.url],stderr=subprocess.DEVNULL)
    try:
        time.sleep(2)
        out=subprocess.check_output(['dist/MirrorCheck.app/Contents/MacOS/MirrorCopilot','--studio'],
             env=dict(os.environ,RTC_TEST_CODE=receiver.code()),timeout=50,text=True)
        print(out,Model.samples,flush=True)
        result=json.loads(out.split('success(',1)[1].rsplit(')',1)[0])
        assert Model.samples and result['receiver']=='共享中 · 向右'
        assert result['count']==3 and result['thumb']>100 and result['cleared']
        assert result['raw']==0 and result['plan']=='下 → 下 → 右 → 确定 · 等待「设置」'
        route=result['route']
        assert route[0]['x']==route[2]['x'] and route[1]['x']>route[0]['x']+150
    finally:
        browser.terminate()
        browser.wait(timeout=10)
        receiver.shutdown()
        model.shutdown()
