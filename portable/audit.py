"""Fail closed on unexpected source paths, secrets or corrupt distribution inputs."""
import hashlib
import os
from pathlib import Path, PurePosixPath
import re
import sys
from zipfile import ZipFile

from resources import checked
from sbom import generate

SECRET=re.compile(rb'(?i)(?:\x2fUsers/[^/\s]+/|\x2fhome/[^/\s]+/|codex:\x2f\x2fthreads/|-----BEGIN [A-Z ]*PRIVATE KEY-----|sk-[a-z0-9_-]{26,}|gh[pousr]_[a-z0-9]{30,}|github_pat_[a-z0-9_]{36,}|AKIA[A-Z0-9]{16}|https?://[^\s/@:]+:[^\s/@]+@)')
FORBIDDEN={'.git','.env','.codex','private','local','dist','.ssh','__pycache__'}
TERMS=[t.strip().lower().encode() for t in os.environ.get('MIRROR_FORBIDDEN_TERMS','').splitlines() if t.strip()]
ASSETS={line.split()[1]:line.split()[0] for line in checked('portable/assets.sha256').read_text().splitlines()}


PREVIEWS={
    'docs/first-tap/EN.mp4':'298ee9d2ad2a7a81d63adc9e0b88c71f0b1be7512aeba7c9dc6e36546e314921',
    'docs/first-tap/ZH.mp4':'c44e631afb7c700f0dc007728be96827368abd64000a9c07a5254e6466f0ad88',
    'docs/replay-en.gif':'261a9abeeeb65be3b64448c7a3d3b43b72008de569d90e07975a04047ad917a4',
    'docs/replay-zh.gif':'da76ce2e44072139d6cc25d57adc8da94a5ac61ed3cc5f96bcdb444e20b45e63',
    'docs/previews/agent.gif':'019ecddc4bcc5d631a5098359284a9efb90bc66de613de408347fc0d9257910e',
    'docs/previews/demo.gif':'7ea51ca617e2a921c7cdfc59a365b5507157ce1b11e043f69f75d44e44ea5f01',
    'docs/previews/assertions.webp':'c4c0cdea60a4f24f49aab740b95c94305599a20de1abe21bd7f2448229b1ad20',
    'docs/previews/mirror.webp':'602162f4759aa4df1d7a64dc8a063dc63cedea2005dc38ed3a2d9fd9bd4de5a2',
    'docs/previews/ocr.webp':'5f13720bb36ceb7d0052032ea7323743d08143249f07f38e77a43eda4391da87',
}


def check(name,data,source=False):
    path=PurePosixPath(name)
    if not name or path.is_absolute() or '..' in path.parts or '\\' in name or ':' in name or str(path)!=name:
        raise ValueError('Unsafe path: '+name)
    runtime=name.startswith('python/')
    preview = source and name in PREVIEWS
    if path.suffix.lower()=='.mp4' and not preview:
        raise ValueError('Unexpected video: '+name)
    if not runtime and (FORBIDDEN.intersection(path.parts) or path.name.startswith('.env') or
                        path.suffix.lower() in {'.key','.pem','.jks','.p12','.keystore','.apk','.log','.csv','.tsv','.xlsx','.docx'}):
        raise ValueError('Private or unexpected file: '+name)
    if TERMS and any(t in name.lower().encode() or t in data.lower() for t in TERMS):
        raise ValueError('Private marker in '+name)
    if preview:
        if hashlib.sha256(data).hexdigest()!=PREVIEWS[name]:
            raise ValueError('Review updated preview: '+name)
    elif name in ASSETS:
        if hashlib.sha256(data).hexdigest()!=ASSETS[name]:
            raise ValueError('Asset mismatch: '+name)
    elif not runtime and not name.startswith('ocr-lab/assets/'):
        if SECRET.search(data) or (source and b'\0' in data and name!='macos/Mirror.icns'):
            raise ValueError('Review source before packaging: '+name)


def archive(path):
    source=path.name.endswith('-source.zip')
    prefix=path.stem if source else path.stem.rsplit('-portable',1)[0].split('-windows-x64')[0].split('-linux-x64')[0]
    seen=set()
    with ZipFile(path) as z:
        for entry in z.infolist():
            if not entry.filename.startswith(prefix+'/') or (entry.external_attr>>16)&0o170000==0o120000:
                raise ValueError('Unexpected archive entry')
            name=entry.filename[len(prefix)+1:]
            if name in seen:
                raise ValueError('Duplicate entry: '+name)
            seen.add(name)
            data=z.read(entry)
            check(name,data,source)
            if source and data!=checked(name).read_bytes():
                raise ValueError('Source mismatch: '+name)
        if source:
            if seen!=set(checked('portable/source-files.txt').read_text().splitlines()):
                raise ValueError('Source manifest mismatch')
        else:
            target=path.stem[len(prefix)+1:]
            if not ASSETS.keys()<=seen or z.read(prefix+'/SBOM.cdx.json')!=generate(target).encode():
                raise ValueError('Missing assets or invalid inventory')
    print(path.name,len(seen),'verified')


def macos(root):
    base=root/'Mirror Copilot for Android.app'/'Contents'/'Resources'/'Mirror'
    if (base/'SBOM.cdx.json').read_bytes()!=generate('macOS').encode():
        raise ValueError('Invalid macOS inventory')
    for name in ASSETS:
        check(name,(base/name).read_bytes())
    for p in root.rglob('*'):
        if p.is_symlink():
            if p==root/'Applications' and os.readlink(p)=='/Applications':
                continue
            if root not in p.resolve().parents:
                raise ValueError('External symlink: '+str(p))
        elif p.is_file():
            rel=p.relative_to(root).as_posix()
            check(('python/' if '/Resources/python-' in rel else '')+rel,p.read_bytes())
    print('macOS contents verified')


if __name__=='__main__':
    for name in sys.argv[1:]:
        path=Path(name).resolve()
        macos(path) if path.is_dir() else archive(path)
