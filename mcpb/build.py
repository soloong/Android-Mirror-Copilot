"""Build the read-only MCP bundle with stable bytes across platforms."""
import hashlib
import json
from pathlib import Path
import sys
import zipfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import agent_access
from tool_catalog import VERSION, PROTOCOL_VERSIONS


def build(folder):
    manifest = (ROOT/'mcpb/manifest.json').read_bytes()
    if json.loads(manifest)['version'] != VERSION:
        raise ValueError('MCPB version mismatch')
    catalog = dict(version=VERSION,protocols=PROTOCOL_VERSIONS,tools=agent_access.TOOLS)
    files = {'manifest.json':manifest, 'index.cjs':(ROOT/'mcpb/index.cjs').read_bytes(),
             'LICENSE':(ROOT/'LICENSE').read_bytes(),
             'catalog.json':json.dumps(catalog,sort_keys=True,ensure_ascii=False).encode()}
    folder.mkdir(exist_ok=True, parents=True)
    path = folder/f'mirror-copilot-{VERSION}.mcpb'
    with zipfile.ZipFile(path,'w') as z:
        for name,data in files.items():
            info=zipfile.ZipInfo(name)
            info.create_system=3
            info.external_attr=0o100644 << 16
            z.writestr(info,data)
    return path


if __name__=='__main__':
    path=build(ROOT/'dist')
    digest=hashlib.sha256(path.read_bytes()).hexdigest()
    print(digest,path.name)
    if '--check' in sys.argv:
        metadata=json.loads((ROOT/'server.json').read_text())
        package=metadata['packages'][0]
        if (metadata['version'] != VERSION or package['fileSha256'] != digest or
                not package['identifier'].endswith('/v'+VERSION+'/'+path.name)):
            sys.exit('Update server.json before publishing')
