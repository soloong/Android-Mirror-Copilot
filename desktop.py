"""Portable desktop entry point using a private Chromium app window."""
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile


def browser_path():
    for name in ('google-chrome', 'chromium', 'chromium-browser', 'msedge'):
        found = shutil.which(name)
        if found:
            return found
    candidates = [Path('/Applications/Google Chrome.app/Contents/MacOS/Google Chrome'),
                  Path('/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge')]
    for key in ('PROGRAMFILES', 'PROGRAMFILES(X86)', 'LOCALAPPDATA'):
        if os.environ.get(key):
            root = Path(os.environ[key])
            candidates.extend([root / 'Google/Chrome/Application/chrome.exe',
                               root / 'Microsoft/Edge/Application/msedge.exe'])
    return next((str(path) for path in candidates if path.is_file()), None)


def main():
    browser = browser_path()
    if not browser:
        sys.exit('未找到 Chrome 或 Edge，请先安装支持 H.264 WebCodecs 的浏览器。')
    root = Path(__file__).resolve().parent
    command = [sys.executable, '-B', str(root / 'server.py'), '--no-publish-mcp', *sys.argv[1:]]
    if '--adb' not in command and not shutil.which('adb'):
        roots = [root, *(Path(os.environ[k]) for k in ('ANDROID_HOME','ANDROID_SDK_ROOT') if os.environ.get(k)),
                 Path.home()/'Library/Android/sdk', Path.home()/'Android/Sdk',
                 Path.home()/'AppData/Local/Android/Sdk']
        for sdk in roots:
            adb = sdk/'platform-tools'/('adb.exe' if os.name=='nt' else 'adb')
            if adb.is_file():
                command.extend(['--adb', str(adb)])
                break
    import portable_env
    first=not portable_env.CONFIG.is_file()
    defaults={'python':sys.executable,'adb':command[command.index('--adb')+1] if '--adb' in command else shutil.which('adb') or ''}
    if first or '--settings' in command:
        try:
            portable_env.edit(defaults)
        except ImportError:
            print('缺少 tkinter，继续使用默认环境。')
        if '--settings' in command:
            return 0
    paths=portable_env.read()
    command[0]=paths.pop('python',sys.executable)
    for key,path in paths.items():
        command.extend(['--'+key,path])
    command.append('--portable')
    with subprocess.Popen(command, stdout=subprocess.PIPE, text=True) as bridge:
        try:
            line = bridge.stdout.readline().strip()
            if not line.startswith('MIRROR_URL=http://127.0.0.1:'):
                sys.exit(line or '投屏服务启动失败')
            with tempfile.TemporaryDirectory(prefix='web-mirror-') as profile:
                args = [browser, '--user-data-dir=' + profile, '--no-first-run',
                        '--no-default-browser-check', '--disable-background-mode',
                        '--app=' + line.split('=',1)[1].replace('/#','/tabs#')+'&portable=1'+('&welcome=1' if first else '')]
                with subprocess.Popen(args) as window:
                    try:
                        return window.wait()
                    finally:
                        if window.poll() is None:
                            window.terminate()
        finally:
            if bridge.poll() is None:
                bridge.terminate()


if __name__ == '__main__':
    sys.exit(main())
