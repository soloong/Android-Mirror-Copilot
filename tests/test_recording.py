import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from recording import Recorder
import server
import threading


CONFIG = b'\0\0\0\1\x67\x42\0\x1e\0\0\1\x68\x01'
FRAME = b'\0\0\0\1\x65hello'


class RecordingTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.rec = Recorder(Path(folder.name))
        self.rec.size = (1600, 960)
        self.rec.feed(1 << 63, CONFIG)

    def test_no_keyframe(self):
        self.rec.start('manual')
        self.rec.feed(0, FRAME)
        self.assertIsNone(self.rec.stop()['path'])
        self.assertFalse(list(self.rec.folder.iterdir()))

    def test_mux_and_reuse(self):
        for _ in range(2):
            self.rec.start('manual')
            self.rec.feed(1 << 62, FRAME)
            self.rec.feed(33333, FRAME)
            result = self.rec.stop()
            self.assertEqual(result['frames'], 2)
            self.assertFalse(self.rec.samples)
            self.assertFalse(result['active'])
            data = Path(result['path']).read_bytes()
            for tag in (b'ftyp', b'avcC', b'stss', b'mdat', b'moov'):
                self.assertIn(tag, data)
        self.assertEqual(len(list(self.rec.folder.glob('*.mp4'))), 2)

    def test_permission_and_handover(self):
        app = server.App('/unused', '/unused')
        self.addCleanup(app.diagnostics.shutdown.set)
        http = server.ThreadingHTTPServer(('127.0.0.1',0), server.Handler)
        http.app = app
        http.authority = '127.0.0.1:' + str(http.server_port)
        threading.Thread(target=http.serve_forever, daemon=True).start()
        self.addCleanup(http.server_close)
        self.addCleanup(http.shutdown)
        session = app.session = server.Session(app, 'test-device')
        session.control = Mock()
        session.recorder = self.rec
        app.ocr_token, app.record_token = 'read-only', 'record-only'

        def call(name, token='record-only'):
            request = Request('http://' + http.authority + '/record/mcp',
                              json.dumps({'name': 'mirror_record_' + name}).encode(),
                              {'Authorization': 'Bearer ' + token})
            with urlopen(request,timeout=3) as response:
                return json.load(response)

        with self.assertRaises(HTTPError) as err:
            call('start', 'read-only')
        self.assertEqual(err.exception.code, 403)
        self.assertTrue(call('start')['isError'])
        app.diagnostics.ownership(dict(mode='test', client_id='browser_12', owner_revision=0))
        self.rec.start('manual')
        self.assertTrue(call('stop')['isError'])
        self.rec.stop()
        self.assertTrue(call('start')['isError'])
        app.grants.update(dict(owner_revision=1,client_id='browser_12',serial=session.serial,
                               session=session.id,capability='record',enabled=True))
        self.assertFalse(call('start')['isError'])
        self.rec.feed(1 << 62, FRAME)
        app.diagnostics.ownership(dict(mode='user', client_id='browser_12', owner_revision=1))
        self.assertFalse(self.rec.status()['active'])
        self.assertTrue(Path(self.rec.status()['path']).is_file())
        self.assertTrue(call('start')['isError'])
