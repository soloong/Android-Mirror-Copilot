import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

import device_lease
import server
from access_policy import public_report


class PolicyTests(unittest.TestCase):
    def test_device_lease_between_processes(self):
        code = """import device_lease as d,sys
d.LOCK_DIR=d.Path(sys.argv[1])
lease=d.DeviceLease()
try:
    lease.acquire('alias',sys.argv[2] or None)
except ValueError:
    sys.exit(10)
"""
        with tempfile.TemporaryDirectory() as directory, patch.object(device_lease,'LOCK_DIR',Path(directory)):
            def probe(identity):
                return subprocess.run([sys.executable,'-B','-c',code,directory,identity],timeout=5).returncode
            lease=device_lease.DeviceLease()
            try:
                lease.acquire('usb','physical')
                self.assertEqual(probe('physical'),10)
                self.assertEqual(probe('other'),0)
                self.assertEqual(probe(''),10)
            finally:
                lease.release()
            self.assertEqual(probe('physical'),0)
            self.assertEqual(probe(''),0)

    def test_expiration(self):
        app=server.App('unused','unused',selected_serial='fixture')
        self.addCleanup(app.shutdown)
        app.diagnostics.ownership(dict(client_id='fixture_1',mode='test',owner_revision=0))
        with patch('access_policy.time.monotonic',return_value=1):
            app.grants.update(dict(client_id='fixture_1',owner_revision=1,serial='fixture',capability='shell',enabled=True))
        with patch('access_policy.time.monotonic',return_value=902):
            with self.assertRaises(PermissionError):
                app.grants.require('shell')
            app.grants.expire()
            self.assertFalse(app.grants.entries)

    def test_nested_metrics_only(self):
        value=public_report(dict(serial='private',operations=[dict(kind='link',status='private',
            result={'private':1},duration_ms=5,box=[1,2,3,4],detail={'label':'private'})]))
        self.assertNotIn('private',json.dumps(value))
        self.assertEqual(value['operations'][0]['duration_ms'],5)
