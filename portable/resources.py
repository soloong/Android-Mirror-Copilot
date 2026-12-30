"""Only ship reviewed static resources. Keep local imports and unrelated files out."""
from hashlib import sha256
from pathlib import Path
import shutil
import sys

ROOT=Path(__file__).resolve().parents[1]
WEB='messages.json language.js agents.js app.js profile.js replay.js assertions.js diagnostics.js index.html keys.js lan.js privacy.js links.js observe.js realtime.js setup.js stream.js studio.js style.css tabs.html vision.js'.split()
VENDOR='ONNX-LICENSE.txt scrcpy/LICENSE scrcpy/NOTICE scrcpy/manifest.json'.split()


def checked(name):
    path=ROOT/name
    if path.resolve()!=path or not path.is_file():
        raise ValueError('Missing or linked resource: '+name)
    return path


def resources():
    for folder,names in [('web',WEB),('vendor',VENDOR),('ocr-lab',['index.html','worker.js'])]:
        for name in names:
            yield checked(folder+'/'+name)
    for line in checked('portable/assets.sha256').read_text().splitlines():
        digest,name=line.split()
        if not name.startswith(('ocr-lab/assets/','vendor/scrcpy/')):
            raise ValueError('Unexpected asset location')
        path=checked(name)
        if sha256(path.read_bytes()).hexdigest()!=digest:
            raise ValueError('Unexpected resource digest: '+name)
        yield path


if __name__=='__main__':
    for source in resources():
        target=Path(sys.argv[1])/source.relative_to(ROOT)
        target.parent.mkdir(parents=True,exist_ok=True)
        shutil.copyfile(source,target)
