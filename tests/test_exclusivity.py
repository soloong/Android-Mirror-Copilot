"""Synthetic devices only. No connection to the local ADB server."""
from concurrent.futures import ThreadPoolExecutor
import json
import threading
import unittest
from unittest.mock import patch
import server


class DeviceSelectionTests(unittest.TestCase):
    def setUp(self):
        self.main=server.App('unused','unused')
        self.child=self.main.resolve(self.main.open_window())
        self.event=dict(client_id='test_client',owner_revision=1)
        for app in (self.main,self.child):
            self.addCleanup(app.shutdown)
            app.devices=lambda:[dict(serial=s,state='device') for s in ['USB123','USB456','10.0.0.2:5555']]
            app.diagnostics.ownership(dict(client_id='test_client',mode='user',owner_revision=0))

    def select(self,app,serial):
        app.select_device(dict(self.event,serial=serial))

    def test_racing_windows(self):
        barrier=threading.Barrier(2)
        def attempt(app):
            barrier.wait(timeout=2)
            try:
                self.select(app,'USB123')
                return True
            except ValueError:
                return False
        with ThreadPoolExecutor(max_workers=2) as pool:
            results=list(pool.map(attempt,[self.main,self.child]))
        self.assertEqual(sum(results),1)
        owner,other=(self.main,self.child) if results[0] else (self.child,self.main)
        self.assertTrue(other.available_rows(other.devices())[0]['busy'])
        self.select(other,'USB456')
        with self.assertRaises(ValueError):
            self.select(other,'USB123')
        self.assertEqual(other.selection,'USB456')
        self.select(owner,'')
        self.select(other,'USB123')
        other.close_page(self.event)
        self.assertFalse(owner.occupied_devices())

    def test_usb_network_alias(self):
        with patch.object(server.lan,'physical_id',return_value='USB123'):
            self.select(self.main,'10.0.0.2:5555')
            with self.assertRaises(ValueError):
                self.select(self.child,'USB123')
            self.select(self.main,'')
            self.select(self.child,'USB123')
            with self.assertRaises(ValueError):
                self.select(self.main,'10.0.0.2:5555')
            self.assertIsNone(self.main.connecting)

    def test_unidentified_network_device_cannot_share(self):
        with patch.object(server.lan,'physical_id',return_value=None):
            self.select(self.main,'10.0.0.2:5555')
        with self.assertRaisesRegex(ValueError,'USB'):
            self.select(self.child,'USB123')
        self.select(self.main,'')
        self.select(self.child,'USB123')
        with patch.object(server.lan,'physical_id',return_value=None),self.assertRaisesRegex(ValueError,'USB'):
            self.select(self.main,'10.0.0.2:5555')

    def test_failed_or_stale_selection_not_retained(self):
        with self.assertRaises(ValueError):
            self.select(self.main,'offline')
        self.assertIsNone(self.main.connecting)
        self.main.diagnostics.ownership(dict(self.event,mode='readonly'))
        with self.assertRaises(PermissionError):
            self.select(self.main,'USB123')
        self.assertFalse(self.child.occupied_devices())

    def test_no_uri_in_history_and_delta_polling(self):
        diag=self.main.diagnostics
        event=diag.begin(self.event,'USB123','link',dict(uri='demo://p?token=private',package='org.example'))
        revision=diag.snapshot()['revision']
        self.assertFalse(diag.snapshot(since=str(revision))['operations'])
        diag.finish(event,'adb_returned','Starting: Intent demo://p?token=private')
        data=diag.snapshot(since=str(revision))
        self.assertEqual(data['operations'][-1]['status'],'adb_returned')
        self.assertNotIn('private',json.dumps(data))
        self.assertNotIn('private',json.dumps(diag.public_record(event)))

    def test_cache_bounded_and_optional_package(self):
        diag=self.main.diagnostics
        with patch.object(diag,'adb') as adb:
            adb.return_value.stdout=b'[ro.product.model]: [Device]'
            self.assertEqual(diag.inspect(dict(serial='USB123'))['model'],'Device')
            adb.assert_called_once()
            for i in range(40):
                diag.inspect(dict(serial='USB123',package='org.example'+str(i)))
        self.assertEqual(len(diag.info_cache),32)
