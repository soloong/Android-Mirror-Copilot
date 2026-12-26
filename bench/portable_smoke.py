"""Run the extracted portable bridge with a temporary browser profile, read-only."""
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import time
import zipfile

with TemporaryDirectory() as tmp:
    with zipfile.ZipFile(sys.argv[1]) as z:
        z.extractall(tmp)
    root, = Path(tmp).iterdir()
    sys.path.insert(0,str(root))
    import desktop
    browser=desktop.browser_path()
    assert browser
    env=dict(os.environ,ANDROID_MIRROR_SMOKE='1',PYTHONUTF8='1',HOME=tmp,USERPROFILE=tmp)
    def cli(*args):
        return subprocess.run([sys.executable,'-B','android-copilot',*args],cwd=root,env=env,
                              text=True,stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=12)
    bridge=subprocess.Popen([sys.executable,'-B','server.py','--desktop-ocr','--autostart','--serial',sys.argv[2]],
                            cwd=root,env=env,text=True,stdout=subprocess.PIPE)
    try:
        url=bridge.stdout.readline().strip()
        assert url.startswith('MIRROR_URL=http://127.0.0.1:')
        chrome=subprocess.Popen([browser,'--headless','--no-first-run','--disable-background-networking',
                                 '--user-data-dir='+str(Path(tmp)/'profile'),url.split('=',1)[1]],
                                stderr=subprocess.DEVNULL)
        try:
            for _ in range(45):
                r=cli('status')
                stream=json.loads(r.stdout).get('stream') if not r.returncode else None
                if stream and stream['frame_count']:break
                time.sleep(.3)
            assert stream and stream['serial']==sys.argv[2] and stream['frame_count'],r.stderr
            print('Portable stream OK',flush=True)
            for expected in [0,2]:
                plan=dict(steps=[dict(conditions=[dict(color='000000',box=[0,0,8,8],tolerance=255,
                              min_pixels=64+expected)],timeout_ms=400)])
                (root/'check.json').write_text(json.dumps(plan))
                name=f'report{expected}.json'
                r=cli('run-case','check.json','-o',name)
                assert r.returncode==expected,(r.returncode,r.stderr)
                report=json.loads((root/name).read_text())
                assert report==json.loads(r.stdout) and report['passed']==(expected==0)
                print('Report and exit code',expected,'OK',flush=True)
        finally:
            chrome.terminate()
            chrome.wait(timeout=10)
    finally:
        bridge.terminate()
        bridge.wait(timeout=15)
