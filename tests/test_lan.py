import json
import subprocess
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

import lan
import server


class LanTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.base = Path(temp.name)
        self.mock(lan, 'MCP_DIRECTORY', self.base)
        self.app = server.App('adb','unused')
        self.addCleanup(self.app.shutdown)
        self.event = dict(client_id='lan_owner',owner_revision=0,mode='user',address='10.1.2.3')
        self.app.diagnostics.ownership(self.event)
        self.event['owner_revision'] = 1

    def mock(self, obj, key, *args, **kwargs):
        m = patch.object(obj,key,*args,**kwargs)
        self.addCleanup(m.stop)
        return m.start()

    def test_merge(self):
        self.mock(lan,'devices',return_value=[dict(serial='192.168.1.2:2024',state='device'),
            dict(serial='Pad._adb-tls-connect._tcp.',state='device')])
        lan.history(['192.168.1.3:2024','192.168.1.8:38002'])
        self.mock(lan,'read_lines',return_value='''TV _adb._tcp. 192.168.1.2:2024
Phone _adb-tls-connect._tcp 192.168.1.4:38001
Pad _adb-tls-connect._tcp 192.168.1.8:38002
Pair _adb-tls-pairing._tcp 192.168.1.5:39799'''.splitlines())
        self.mock(lan,'read_neighbors',return_value=['192.168.1.3','192.168.1.6','192.168.1.8'])
        rows = lan.discover('adb')['rows']
        self.assertEqual([d['serial'] for d in rows], ['192.168.1.2:2024','Pad._adb-tls-connect._tcp.',
            '192.168.1.4:38001','192.168.1.3:2024','192.168.1.6'])
        self.assertEqual(rows[-1]['source'], '局域网 · 未验证')
        self.assertIn('192.168.1.2:2024',lan.history())

    def test_platform_neighbors(self):
        for platform, lines in {
            'darwin':['? (192.168.1.6) at a:b:c:d:e:1 on en0','? (192.168.1.7) at (incomplete) on en0',
                      '? (192.168.1.9) at a:b:c:d:e:1 on en0 permanent'],
            'linux':['192.168.1.6 0x1 0x2 02:03:04:05:06:07 * eth0','192.168.1.7 0x1 0x0 00:00:00:00:00:00 * eth0'],
            'win32':['192.168.1.6 02-03-04-05-06-07 动态','192.168.1.255 ff-ff-ff-ff-ff-ff static',
                     '8.8.8.8 02-03-04-05-06-07 dynamic']}.items():
            self.assertEqual(list(lan.neighbors(platform,lines)),['192.168.1.6'])

    def test_concurrent_sources_and_partial_failure(self):
        ready = threading.Barrier(3,timeout=2)
        def run(*args):
            ready.wait()
            raise subprocess.TimeoutExpired('adb',4)
        def neighbors():
            ready.wait()
            return ['192.168.1.6']
        self.mock(lan,'devices',side_effect=run)
        self.mock(lan,'read_lines',side_effect=run)
        self.mock(lan,'read_neighbors',side_effect=neighbors)
        result=lan.discover('adb')
        self.assertEqual(len(result['warnings']),2)
        self.assertEqual(result['rows'][0]['serial'],'192.168.1.6')

    def test_multiwindow_inflight_only(self):
        entered, release = threading.Event(), threading.Event()
        def discover(adb):
            entered.set()
            self.assertTrue(release.wait(2))
            return {'rows':[]}
        run=self.mock(lan,'discover',side_effect=discover)
        worker=threading.Thread(target=self.app.discover_devices)
        worker.start()
        self.assertTrue(entered.wait(2))
        result=self.app.discovery.result
        with patch.object(self.app.discovery,'result',side_effect=lambda: release.set() or result(timeout=2)):
            self.assertEqual(self.app.discover_devices(),{'rows':[]})
        worker.join(2)
        self.assertEqual(run.call_count,1)
        self.app.discover_devices()
        self.assertEqual(run.call_count,2)

    def test_history(self):
        (self.base/'lan-history.json').write_text('[null, {}, "bad", "8.8.8.8:5555"]')
        rows=lan.history(['10.0.0.%d:2024'%i for i in range(1,40)])
        self.assertEqual(len(rows),30)
        lan.history(recent=rows[4])
        self.assertEqual(lan.history(rows)[0],rows[4])
        self.assertEqual(json.loads((self.base/'lan-history.json').read_text()),lan.history())

    @patch('lan.subprocess.Popen')
    @patch('lan.physical_id',return_value=None)
    def test_ports(self, identity, popen):
        popen.return_value.communicate.return_value = ('ok', None)
        devices=self.mock(lan,'devices')
        for address in ['10.1.2.3', '10.1.2.3:2024']:
            serial = address if ':' in address else address + ':5555'
            devices.return_value = [dict(serial=serial, state='device')]
            reply=lan.connect(self.app,dict(self.event,address=address))
            self.assertEqual(reply,dict(serial=serial,devices=devices.return_value))
            self.assertEqual(popen.call_args[0][0], ['adb','connect',address])
            self.assertEqual(lan.history()[0],serial)
        self.assertEqual(devices.call_count,2)

    @patch('lan.subprocess.Popen')
    def test_reject(self, popen):
        for bad in ['8.8.8.8','localhost','10.1.2.3:0','10.1.2.3:65536','10.1.2.3;ls',None]:
            with self.assertRaises(ValueError):
                lan.connect(self.app,dict(self.event,address=bad))
        self.app.diagnostics.ownership(dict(self.event,mode='readonly'))
        for rev in (1,2):
            with self.assertRaises(PermissionError):
                lan.connect(self.app,dict(self.event,owner_revision=rev))
        popen.assert_not_called()

    @patch('lan.subprocess.Popen')
    def test_no_false_success(self, popen):
        popen.return_value.communicate.return_value = ('failed', None)
        devices=self.mock(lan,'devices',return_value=[])
        for state in ('offline','unauthorized'):
            devices.return_value=[dict(serial='10.1.2.3:5555',state=state)]
            with self.assertRaises(ValueError):
                lan.connect(self.app,self.event)
        self.assertEqual(lan.history(), [])

    # Match the native launcher so the subprocess spy only observes device work.
    @patch.dict('os.environ', MIRROR_SYSTEM_LANGUAGE='en')
    @patch('lan.subprocess.Popen')
    def test_window_guard_and_timeout(self, popen):
        child=self.app.resolve(self.app.open_window())
        self.addCleanup(child.shutdown)
        child.connecting='10.1.2.3:5555'
        with self.assertRaises(ValueError):
            lan.connect(self.app,self.event)
        child.connecting=None
        self.app.session=Mock()
        with self.assertRaises(ValueError):
            lan.connect(self.app,self.event)
        self.app.session=None
        popen.assert_not_called()
        popen.return_value.communicate.side_effect=[subprocess.TimeoutExpired('adb',10),('',None)]
        with self.assertRaisesRegex(ValueError,'超时'):
            lan.connect(self.app,self.event)
        popen.return_value.kill.assert_called_once()
        self.assertIsNone(self.app.connecting)

    @patch('lan.subprocess.Popen')
    @patch('lan.physical_id',return_value=None)
    def test_owner_changed_while_waiting(self, identity, popen):
        def handover(timeout):
            self.app.diagnostics.ownership(dict(self.event,mode='readonly'))
            return 'ok',None
        popen.return_value.communicate.side_effect=handover
        self.mock(lan,'devices',return_value=[dict(serial='10.1.2.3:5555',state='device')])
        with self.assertRaises(PermissionError):
            lan.connect(self.app,self.event)
        self.assertIsNone(self.app.connecting)
        self.assertEqual(lan.history(),[])
