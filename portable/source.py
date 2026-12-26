"""Build an isolated source archive from a reviewed, explicit manifest."""
from pathlib import Path
import plistlib
from audit import check,archive as verify
from zipfile import ZipFile,ZIP_DEFLATED
from resources import ROOT,checked

def build():
    version=plistlib.loads(checked('macos/Info.plist').read_bytes())['CFBundleShortVersionString']
    files=checked('portable/source-files.txt').read_text(encoding='utf-8').splitlines()
    if len(files)!=len(set(files)):
        raise ValueError('Duplicate manifest entry')
    folder='Mirror-Copilot-for-Android-'+version+'-source'
    out=ROOT/'dist'/(folder+'.zip')
    out.parent.mkdir(exist_ok=True)
    tmp=out.with_suffix('.tmp')
    with ZipFile(tmp,'w',ZIP_DEFLATED) as archive:
        for name in files:
            path=checked(name)
            check(name,path.read_bytes(),source=True)
            archive.write(path,folder+'/'+name)
    with ZipFile(tmp) as archive:
        if archive.testzip() or len(archive.namelist())!=len(files):
            raise ValueError('Invalid source archive')
    tmp.replace(out)
    verify(out)

if __name__=='__main__':
    build()
