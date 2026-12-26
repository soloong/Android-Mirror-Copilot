"""CycloneDX inventory of direct redistribution inputs, not transitive libraries."""
import json
import plistlib
from resources import checked
from runtime import TARGETS, BASE


def generate(target):
    version=plistlib.loads(checked('macos/Info.plist').read_bytes())['CFBundleShortVersionString']
    components=[]
    def add(name, version, license_id, url, digest, kind='file'):
        components.append({'type':kind,'name':name,'version':version,
                           'licenses':[{'license':{'id':license_id}}],
                           'hashes':[{'alg':'SHA-256','content':digest}],
                           'externalReferences':[{'type':'distribution','url':url}]})
    server=json.loads(checked('vendor/scrcpy/manifest.json').read_text())
    for line in checked('portable/assets.sha256').read_text().splitlines():
        digest,name=line.split()
        if name.startswith('vendor/scrcpy/'):
            if digest!=server['sha256']:
                raise ValueError('scrcpy manifest mismatch')
            add(name,server['version'],server['license'],server['source'],digest)
        elif name.startswith('ocr-lab/assets/ort'):
            add(name,'1.20.1','MIT','https://registry.npmjs.org/onnxruntime-web/-/onnxruntime-web-1.20.1.tgz',digest)
        else:
            add(name,'1.4.4','Apache-2.0','https://pypi.org/project/rapidocr-onnxruntime/1.4.4/',digest)
    for key in {'portable':[], 'macOS':['arm64','apple-darwin'], 'windows-x64':['pc-windows-msvc'],
                'linux-x64':['unknown-linux-gnu'],'all':list(TARGETS)}[target]:
        triple,digest=TARGETS[key]
        add('CPython input '+triple,'3.12.15','PSF-2.0',BASE+triple+'-install_only_stripped.tar.gz',digest,'application')
    return json.dumps({'bomFormat':'CycloneDX','specVersion':'1.5','version':1,
                       'metadata':{'component':{'type':'application','version':version,
                       'name':'Mirror Copilot for Android ('+target+')','licenses':[{'license':{'id':'MIT'}}]}},
                       'components':components},indent=2)+'\n'


if __name__=='__main__':
    import sys
    print(generate(sys.argv[1] if len(sys.argv)>1 else 'all'),end='')
