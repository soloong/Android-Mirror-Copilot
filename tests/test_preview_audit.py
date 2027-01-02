import subprocess
import sys
import unittest
from pathlib import Path


class PreviewAuditTest(unittest.TestCase):
    def test_only_reviewed_source_videos_pass(self):
        # Keep portable's top-level imports isolated from the desktop service.
        subprocess.run([sys.executable, '-B', '-c', """
from audit import check, checked

for language in ('EN', 'ZH'):
    name = f'docs/first-tap/{language}.mp4'
    data = checked(name).read_bytes()
    check(name, data, source=True)
    for path, payload, source in [
        (name, data + b'x', True),
        (name, data, False),
        ('docs/first-tap/other.mp4', data, True),
    ]:
        try:
            check(path, payload, source=source)
        except ValueError:
            continue
        raise AssertionError(path)
"""], cwd=Path(__file__).resolve().parents[1] / 'portable', check=True)
