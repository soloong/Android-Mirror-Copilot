import base64
import json
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

import mirror_mcp
import server


class DisplayCaptureTest(unittest.TestCase):
    def setUp(self):
        self.app = server.App('unused','unused')
        self.addCleanup(self.app.diagnostics.shutdown.set)
        self.session = self.app.session = server.Session(self.app,'chosen')
        self.session.control = Mock()
        self.session.secondary_stream = Mock(return_value=(SimpleNamespace(id='aux',closed=False),False))
        self.session.secondary_frames.read = Mock(return_value=dict(
            data=base64.b64encode(bytes.fromhex('ffd8ff00')).decode(),
            width=1920,height=1080,image_width=960,image_height=540))
        self.session.adb = Mock(side_effect=self.adb)
        self.app.diagnostics.ownership(dict(client_id='read_only',mode='readonly',owner_revision=0))

    def adb(self, *args, **kwargs):
        if args[0]=='exec-out':
            self.assertEqual(args, ('exec-out','screencap','-p','-d','4611686018427387905'))
            return SimpleNamespace(stdout=mirror_mcp.PNG_SIGNATURE+b'payload')
        if args[1]=='dumpsys display':
            return SimpleNamespace(stdout=b'''mBaseDisplayInfo=DisplayInfo{"Internal, displayId 0", uniqueId "local:0", real 1600 x 900, state ON}
mBaseDisplayInfo=DisplayInfo{"HDMI": displayId 1, uniqueId "local:4611686018427387905", real 1920 x 1080, state ON}
mBaseDisplayInfo=DisplayInfo{"Overlay, displayId 2", uniqueId "overlay:1", real 1920 x 1080, state ON}
mBaseDisplayInfo=DisplayInfo{"OFF, displayId 3", uniqueId "local:77", real 1920 x 1080, state OFF}''')
        self.assertEqual(args,('shell','dumpsys SurfaceFlinger --display-id'))
        return SimpleNamespace(stdout=b'Display 0 (HWC display 0)\nDisplay 4611686018427387905 (HWC display 1)')

    def capture(self, **args):
        return mirror_mcp.call_tool(self.app,'mirror_display_screenshot',args)

    def test_list_and_physical_id(self):
        listing=json.loads(self.capture()['content'][0]['text'])
        self.assertEqual(listing['displays'][1]['physical_id'],'4611686018427387905')
        self.session.secondary_frames.read.assert_not_called()
        for args in [dict(display_id=1,transport='adb'),dict(physical_id='4611686018427387905')]:
            reply=self.capture(**args)
            self.assertEqual(json.loads(reply['content'][1]['text'])['source'],'adb')
            self.assertEqual(self.session.secondary_frames.read.call_args.kwargs['external']['codec'],'png')
        self.session.secondary_stream.assert_not_called()

    def test_virtual_display_never_becomes_primary(self):
        result=self.capture(display_id=2)
        self.assertEqual(json.loads(result['content'][1]['text'])['source'],'scrcpy-stream')
        self.assertEqual(self.session.secondary_stream.call_args.args[0]['display_id'],2)
        self.assertEqual(len(self.session.shots),0)
        self.assertIs(self.app.session,self.session)
        self.session.control.sendall.assert_not_called()

    def test_bad_input_never_falls_back(self):
        for args in [dict(display_id=0),dict(display_id=True),dict(display_id=99),
                     dict(display_id=3),dict(physical_id='0'),dict(physical_id='1;id'),
                     dict(display_id=1,physical_id='123'),dict(display_id='2')]:
            with self.assertRaises(ValueError):
                self.capture(**args)
        self.session.secondary_stream.assert_not_called()
        self.session.secondary_frames.read.assert_not_called()
        self.assertTrue(all(c.args[0]=='shell' for c in self.session.adb.call_args_list))

    def test_session_change_and_cleanup_on_failure(self):
        connect = server.Session.secondary_stream
        with patch('server.Session') as constructor:
            child=constructor.return_value
            child.start.side_effect=RuntimeError('no encoder')
            with self.assertRaisesRegex(RuntimeError,"no encoder"):
                connect(self.session,dict(display_id=2))
            child.close.assert_called_once()
        def switch(*args,**kwargs):
            self.app.session=None
            return {}
        self.session.secondary_frames.read.side_effect=switch
        with self.assertRaises(ValueError):
            self.capture(display_id=2)
        self.assertFalse(self.session.secondary_lock.locked())

    def test_reuse_and_release(self):
        connect=server.Session.secondary_stream
        with patch('server.Session') as constructor:
            child=constructor.return_value
            child.closed=False
            child.proc.poll.return_value=None
            target=dict(display_id=2)
            self.assertEqual(connect(self.session,target),(child,False))
            self.assertEqual(connect(self.session,target),(child,True))
            child.start.assert_called_once_with(2,0)
            self.session.close()
            child.close.assert_called_once()
            self.assertFalse(self.session.secondary_status()['active'])

    def test_preheat_deduplicates_and_reports_failure(self):
        import threading
        entered=threading.Event()
        done=threading.Event()
        def wait(*args,**kwargs):
            entered.set()
            done.wait(2)
            raise ValueError('no frame')
        self.session.secondary_frames.read.side_effect=wait
        def warm(number):
            return mirror_mcp.call_tool(self.app,'mirror_preheat',dict(display_id=number))
        with self.assertRaises(ValueError):
            warm(0)
        warm(2)
        self.assertTrue(entered.wait(2))
        try:
            warm(2)
            with self.assertRaises(ValueError):
                warm(1)
            self.session.secondary_stream.assert_called_once()
        finally:
            done.set()
        import time
        for _ in range(100):
            if self.session.warming is None:
                break
            time.sleep(.01)
        self.assertEqual(self.session.secondary_status()['warm_error'],'no frame')
        self.session.control.sendall.assert_not_called()

    def test_warm_waits_outside_snapshot_queue(self):
        import threading
        entered=threading.Event()
        proceed=threading.Event()
        child=self.session.secondary_stream.return_value[0]
        child.video=object()
        def wait(read,write,errors,timeout):
            entered.set()
            proceed.wait(2)
            return read,[],[]
        with patch('mirror_mcp.select.select',side_effect=wait):
            thread=threading.Thread(target=mirror_mcp.display_screenshot,
                args=(self.app,self.session,dict(display_id=2)),kwargs=dict(warm=True))
            thread.start()
            try:
                self.assertTrue(entered.wait(2))
                self.session.secondary_frames.read.assert_not_called()
            finally:
                proceed.set()
                thread.join(2)
            self.assertTrue(self.session.secondary_frames.read.call_args.kwargs['external']['warm'])
