"""Build a relocatable desktop distribution from the same runtime as the app."""
from pathlib import Path
import plistlib, tempfile, sys
from runtime import stage
from sbom import generate
from audit import archive
from resources import resources
from zipfile import ZipFile, ZIP_DEFLATED

root = Path(__file__).resolve().parents[1]
version = plistlib.loads((root/'macos/Info.plist').read_bytes())['CFBundleShortVersionString']
folder = f'Mirror-Copilot-for-Android-{version}'
out = root/'dist'/f'{folder}-portable.zip'
target=sys.argv[1] if len(sys.argv)>1 else 'portable'
if target!='portable':
    key={'windows-x64':'pc-windows-msvc','linux-x64':'unknown-linux-gnu'}[target]
    out=root/'dist'/f'{folder}-{target}.zip'
out.parent.mkdir(exist_ok=True)
runtime = ('localization.py device_lease.py access_policy.py tool_catalog.py link_import.py THIRD_PARTY.md portable_env.py LICENSE packets.py desktop.py server.py vision.py frame_bus.py lan.py agent_access.py AGENT-GUIDE.md mirror_mcp.py mcp_stdio.py copilot_mcp.py ocr_mcp.py '
           'test_sequence.py recording.py parallel.py diagnostics.py regression.py case_lab.py run_extras.py speed_proxy.py comparison.py runtime_profile.py runtime_metrics.py profile_report.py android-copilot '
           'skills/android-copilot/SKILL.md skills/android-copilot/agents/openai.yaml').split()
with ZipFile(out,'w',ZIP_DEFLATED) as z:
    z.writestr(folder+'/SBOM.cdx.json',generate(target))
    if target!='portable':
        with tempfile.TemporaryDirectory() as tmp:
            embedded=Path(tmp)/'python'
            stage(key,embedded)
            for f in embedded.rglob('*'):
                if f.is_file():
                    z.write(f,folder+'/python/'+f.relative_to(embedded).as_posix())
    for f in ('README.md','receiver.py','receiver.html'):
        z.write(root/'realtime'/f,folder+'/realtime/'+f)
    for filename in runtime:
        z.write(root/filename,folder+'/'+filename)
    for f in resources():
        z.write(f,folder+'/'+f.relative_to(root).as_posix())
    launchers = ['Start.cmd','Start.command','Start.sh','README.txt']
    if target != 'linux-x64':
        launchers += ['Mirror Copilot.cmd', 'launch.pyw']
    if target != 'windows-x64':
        launchers.append('Mirror Copilot.desktop')
    for filename in launchers:
        z.write(root/'portable'/filename,folder+'/'+filename)
with ZipFile(out) as z:
    if z.testzip():
        raise RuntimeError('ZIP verification failed')
    for filename in ('det.onnx','rec.onnx','keys.txt','ort.wasm.min.js','ort-wasm-simd-threaded.mjs','ort-wasm-simd-threaded.wasm'):
        z.getinfo(folder+'/ocr-lab/assets/'+filename)
archive(out)
