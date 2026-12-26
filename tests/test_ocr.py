import threading
import time
import unittest
from types import SimpleNamespace
from unittest.mock import Mock

import ocr_mcp as ocr


class OcrTest(unittest.TestCase):
    def setUp(self):
        self.session = SimpleNamespace(serial='test', closed=False, control=object(), ocr=Mock())
        self.app = SimpleNamespace(session=self.session)
        self.frame = dict(width=1600, height=960, frame=2, recognition_ms=30, lines=[
            dict(text='工作台', score=0.97, box=[30, 68, 120, 45]),
            dict(text='系统设置', score=0.4, box=[120, 70, 130, 40])])
        self.session.ocr.read.return_value = self.frame

    def test_read_only(self):
        self.assertEqual({t['name'] for t in ocr.TOOLS}, {'mirror_ocr', 'mirror_find_text', 'mirror_wait_text'})
        for name, args in [('mirror_press_keys', {'keys': [3]}), ('mirror_ocr', {'box': [0,0,-1,20]}),
                           ('mirror_wait_text', {'text': ''}), ('mirror_ocr', {'min_score': True}),
                           ('mirror_wait_text', {'text': 'x', 'timeout_ms': 40000})]:
            with self.assertRaises(ValueError):
                ocr.recognize(self.app, name, args)
        self.session.ocr.read.assert_not_called()

    def test_filter_and_wait(self):
        result = ocr.recognize(self.app, 'mirror_ocr', {})
        self.assertEqual([l['text'] for l in result['lines']], ['工作台'])
        result = ocr.recognize(self.app, 'mirror_find_text', {'text': '系统', 'min_score': 0.2})
        self.assertEqual(result['lines'][0]['box'], [120,70,130,40])
        self.session.ocr.read.side_effect = [dict(self.frame, lines=[]), self.frame]
        self.assertTrue(ocr.recognize(self.app, 'mirror_wait_text', {'text':'工作台'})['lines'])
        self.session.ocr.read.side_effect = TimeoutError()
        self.assertTrue(ocr.recognize(self.app, 'mirror_wait_text', {'text':'缺失'})['timed_out'])

    def test_no_cross_session_results(self):
        def switch(*args):
            self.app.session = None
            return self.frame
        self.session.ocr.read.side_effect = switch
        with self.assertRaises(ValueError):
            ocr.recognize(self.app, 'mirror_ocr', {})

    def test_queue(self):
        q = ocr.FrameQueue()
        results = []
        thread = threading.Thread(target=lambda: results.append(q.read(None, time.monotonic()+2)))
        thread.start()
        job = q.poll()
        self.assertFalse(q.complete({'id':'old'}))
        self.assertTrue(q.complete(dict(self.frame, id=job['id'])))
        thread.join(2)
        self.assertEqual(results[0]['lines'], self.frame['lines'])
        q.close()
        self.assertEqual(q.poll(), {})
        with self.assertRaises(ValueError):
            q.read(None, time.monotonic()+2)


class PressReadTest(unittest.TestCase):
    def setUp(self):
        import server
        self.app = server.App('/unused', '/unused')
        self.addCleanup(self.app.diagnostics.shutdown.set)
        self.stream = server.Session(self.app, 'fake-device')
        self.stream.control = Mock()
        self.stream.key_event = Mock()
        self.app.session = self.stream
        self.stream.ocr.read = Mock()
        self.diagnostics = self.app.diagnostics

    def press(self, **args):
        return ocr.recognize(self.app, 'mirror_press_and_read', args, action=True)

    def enable(self):
        self.diagnostics.ownership(dict(mode='test', client_id='test_123', owner_revision=0))

    def test_readonly_and_invalid_key(self):
        with self.assertRaises(ValueError):
            ocr.recognize(self.app, 'mirror_press_and_read', {'key': 19})
        with self.assertRaises(PermissionError):
            self.press(key=19)
        self.enable()
        with self.assertRaises(ValueError):
            self.press(key=26)
        self.stream.key_event.assert_not_called()

    def test_menu_appears_after_old_and_blank_frames(self):
        self.enable()
        def read(box, deadline, after, engine):
            index = self.stream.ocr.read.call_count
            rows = [] if index == 2 else [dict(text='音量+', score=0.3, box=[0,100,80,30])]
            return dict(width=1600, height=960, frame=index, recognition_ms=15, engine='vision',
                        captured=after-1 if index == 1 else after+1, lines=rows)
        self.stream.ocr.read.side_effect = read
        result = self.press(key=82, text='音量', settle_ms=0)
        self.assertEqual(result['frame'], 3)
        self.assertEqual(result['operation_finished_ms'],
                         self.diagnostics.completed_input(self.stream, result['operation']))
        self.assertGreater(result['captured'], result['operation_finished_ms'])
        self.assertEqual(result['lines'][0]['text'], '音量+')
        self.stream.key_event.assert_called_once_with(dict(key=82,action='tap'))

    def test_timeout_does_not_repress(self):
        self.enable()
        self.stream.ocr.read.side_effect = TimeoutError()
        result = self.press(key=20, text='播放', settle_ms=0)
        self.assertTrue(result['sent'] and result['timed_out'])
        self.stream.key_event.assert_called_once()

    def test_handover(self):
        self.enable()
        def handover(*args):
            self.diagnostics.ownership(dict(mode='user',client_id='test_123',owner_revision=1))
            return {}
        self.stream.ocr.read.side_effect = handover
        result = self.press(key=22, settle_ms=0)
        self.assertTrue(result['interrupted'])
        self.assertFalse(result['lines'])
