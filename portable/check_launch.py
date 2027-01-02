"""Exercise each package launcher from a path with spaces, without a device."""
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time

with tempfile.TemporaryDirectory(prefix="Mirror test ") as tmp:
    root = Path(tmp)
    for name in ("Mirror Copilot.cmd", "Mirror Copilot.desktop", "launch.pyw", "Start.sh", "Start.cmd"):
        shutil.copy2(Path("portable") / name, root / name)
    marker = root / "launched"
    (root / "desktop.py").write_text("from pathlib import Path\nPath('launched').touch()\n")
    if sys.platform == "win32":
        subprocess.run(["cmd","/c","mklink","/J",str(root / "python"),sys.base_prefix],check=True)
        subprocess.run(["cmd","/c","call","Mirror Copilot.cmd"], cwd=root, check=True)
    else:
        subprocess.run(["gio","launch",str(root / "Mirror Copilot.desktop")],check=True)
    for _ in range(100):
        if marker.exists():
            break
        time.sleep(.1)
    assert marker.exists(), "Desktop launcher did not run desktop.py"
    marker.unlink()
    subprocess.run(["cmd","/c","Start.cmd"] if os.name=="nt" else ["sh","Start.sh"],cwd=root,check=True)
    assert marker.exists(), "Legacy command failed"
