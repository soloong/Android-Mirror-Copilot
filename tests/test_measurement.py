import base64
import json
import struct
import unittest
from unittest.mock import Mock

import mirror_mcp as mcp
import server


class MeasurementTests(unittest.TestCase):
    def setUp(self):
        self.app = server.App('unused', 'unused')
        self.addCleanup(self.app.diagnostics.shutdown.set)
        self.session = self.app.session = server.Session(self.app, 'device')
        self.session.control = Mock()
        self.app.diagnostics.ownership(dict(client_id='measurement', owner_revision=0, mode='test'))
        self.frame = dict(width=1600, height=960, image_width=960, image_height=576, frame=5,
                          data=base64.b64encode(bytes.fromhex('ffd8ff00')).decode(),
                          geometry_version=1, captured=1000, displayed_ms=1012,
                          received_ms=1003, pts_us=50000, stream_frame=6)
        self.session.screenshots.read = Mock(return_value=self.frame)

    def call(self, name, **args):
        reply = mcp.dispatch(self.app, dict(jsonrpc='2.0', id=1, method='tools/call',
                                          params=dict(name='mirror_'+name, arguments=args)))
        return reply['result']

    def read(self, name, **args):
        result = self.call(name, **args)
        self.assertFalse(result.get('isError'), result)
        return json.loads(result['content'][-1]['text'])

    def test_point_and_tap_use_same_pixel(self):
        sid = self.read('screenshot')['screenshot_id']
        point = dict(x=600,y=300,screenshot_id=sid)
        self.assertEqual(self.read('map_point', **point), dict(x=1000,y=500,width=1600,height=960))
        self.session.control.sendall.assert_not_called()
        self.read('tap', **point)
        for packet in self.session.control.sendall.call_args_list:
            self.assertEqual(struct.unpack_from('>iiHH',packet.args[0],10),(1000,500,1600,960))
        self.assertEqual(self.session.control.sendall.call_count,2)

    def test_exact_native_and_rounded_preview_coordinates(self):
        sid = self.read('screenshot')['screenshot_id']
        for x in range(1600):
            column = (2*x+1)*960//3200
            mapped = mcp.map_coordinates(self.session,dict(screenshot_id=sid,x=column,y=0))
            self.assertLessEqual(abs(x-mapped['x']),1)
        self.frame.update(image_width=1600,image_height=960,
                          data=base64.b64encode(mcp.PNG_SIGNATURE).decode())
        sid = self.read('screenshot',mode='png')['screenshot_id']
        for x in range(1600):
            result=mcp.map_coordinates(self.session,dict(screenshot_id=sid,x=x,y=x%960))
            self.assertEqual((result['x'],result['y']),(x,x%960))

    def test_crop_swipe_and_edges(self):
        self.frame.update(image_width=960, image_height=480)
        sid = self.read('screenshot',box=[100,50,1200,600])['screenshot_id']
        self.read('swipe',screenshot_id=sid,x=0,y=0,end_x=959,end_y=479,duration_ms=0)
        packets = self.session.control.sendall.call_args_list
        self.assertEqual(struct.unpack_from('>ii',packets[0].args[0],10),(100,50))
        self.assertEqual(struct.unpack_from('>ii',packets[-1].args[0],10),(1299,649))
        self.frame.update(data=base64.b64encode(mcp.PNG_SIGNATURE).decode(),image_width=200,image_height=200)
        sid = self.read('screenshot',mode='png',box=[900,400,200,200])['screenshot_id']
        self.assertEqual(self.read('map_point',screenshot_id=sid,x=100,y=100)['x'],1000)

    def test_reject_stale_or_ambiguous_coordinates(self):
        sid = self.read('screenshot')['screenshot_id']
        for args in [dict(x=0,y=0),dict(x=0,y=0,width=960,height=576,screenshot_id=sid),
                     dict(x=960,y=0,screenshot_id=sid),dict(x=True,y=3,screenshot_id=sid)]:
            self.assertTrue(self.call('tap',**args)['isError'])
        self.session.geometry_version += 1
        self.assertTrue(self.call('tap',screenshot_id=sid,x=0,y=0)['isError'])
        self.session.control.sendall.assert_not_called()

    def test_after_input_and_newer_frame(self):
        sid = self.read('screenshot')['screenshot_id']
        op = self.read('press_keys',keys=[20])['operations'][0]
        at = self.app.diagnostics.completed_input(self.session,op)
        query = dict(after_operation=op, after_screenshot=sid)
        self.frame.update(captured=at+1)
        self.assertTrue(self.call('screenshot',**query)['isError'])
        self.frame.update(frame=7,captured=at)
        self.assertTrue(self.call('screenshot',**query)['isError'])
        self.frame.update(captured=at+17,received_ms=at+18,displayed_ms=at+21)
        result = self.read('screenshot',**query)
        self.assertEqual(result['operation_to_bridge_ms'],17)
        self.assertEqual(result['operation'],op)
        self.assertEqual(result['displayed_ms'],at+21)
        self.assertEqual(self.session.screenshots.read.call_args.kwargs['after_frame'],5)
        self.assertEqual(self.session.screenshots.read.call_args.kwargs['after'],at)
        self.session.id='another'
        self.assertTrue(self.call('screenshot',after_operation=op)['isError'])
        self.session.control.sendall.assert_called_once()

    def test_readonly_measurement_and_invalid_event(self):
        self.app.diagnostics.ownership(dict(client_id='measurement',owner_revision=1,mode='readonly'))
        sid = self.read('screenshot')['screenshot_id']
        self.read('map_point',screenshot_id=sid,x=1,y=2)
        self.assertTrue(self.call('tap',x=1,y=2,screenshot_id=sid)['isError'])
        self.assertTrue(self.call('screenshot',after_operation='missing')['isError'])
        self.assertTrue(self.call('screenshot',timeout_ms=0)['isError'])
        self.session.control.sendall.assert_not_called()

    def test_verify_tap_uses_original_coordinates_and_clock(self):
        sid=self.read('screenshot')['screenshot_id']
        def sample(*args,after,**kwargs):
            if not after:
                return dict(baseline_id='a'*24)
            return dict(matched=True,captured=after+17,displayed_ms=after+21)
        self.session.observations.read=Mock(side_effect=sample)
        result=self.read('act_and_verify',action='tap',screenshot_id=sid,x=600,y=300)
        self.assertTrue(result['sent'] and result['matched'])
        self.assertEqual(result['captured']-result['operation_finished_ms'],17)
        self.assertEqual(result['displayed_ms']-result['operation_finished_ms'],21)
        packets=self.session.control.sendall.call_args_list
        self.assertEqual(len(packets),2)
        for packet in packets:
            self.assertEqual(struct.unpack_from('>iiHH',packet.args[0],10),(1000,500,1600,960))

    def test_verify_once_and_reject_old_frames(self):
        self.session.observations.read=Mock(side_effect=TimeoutError())
        result=self.read('act_and_verify',action='key',key=20,condition='stable')
        self.assertTrue(result['sent'] and result['timed_out'])
        self.assertFalse(result['matched'])
        self.session.observations.read=Mock(return_value=self.frame)
        self.assertTrue(self.call('observe',after_operation=result['operation'])['isError'])
        self.session.control.sendall.assert_called_once()

    def test_verify_permissions_and_validation(self):
        for args in [dict(key=26),dict(key=20,threshold=0),dict(key=20,condition='text')]:
            self.assertTrue(self.call('act_and_verify',action='key',**args)['isError'])
        self.app.diagnostics.ownership(dict(client_id='measurement',owner_revision=1,mode='readonly'))
        self.assertTrue(self.call('act_and_verify',action='key',key=20)['isError'])
        self.session.control.sendall.assert_not_called()
        self.app.devices=Mock(return_value=[])
        self.assertTrue(self.read('diagnose')['issues'])

    def test_inspect_partial_ui_and_permission(self):
        self.app.diagnostics.ownership(dict(client_id='measurement',owner_revision=1,mode='readonly'))
        self.session.adb=Mock(side_effect=OSError('unavailable'))
        self.session.ocr.read=Mock(return_value=dict(frame=4,lines=[],incremental=True))
        page=self.read('inspect')
        self.assertIn('error',page['ui'])
        self.assertTrue(page['incremental'])
        self.assertIsNone(self.read('inspect',source='none')['ui'])
        self.session.adb.assert_called_once()
        self.assertTrue(self.call('click_text',text='确定')['isError'])
        self.session.control.sendall.assert_not_called()

    def test_click_text_refuses_ambiguous_or_changed_targets(self):
        line=dict(text='确定',score=.9,box=[100,100,80,20])
        for lines in [[],[line,line],[dict(line,text='确定删除')],[dict(line,score=.2)],[line]]:
            self.session.ocr.read=Mock(side_effect=[dict(self.frame,lines=lines),dict(unchanged=False)])
            self.assertTrue(self.call('click_text',text='确定',verify_text='完成')['isError'])
        self.session.control.sendall.assert_not_called()

    def test_click_text_exact_once_then_read(self):
        line=dict(text='确定',score=.9,box=[100,100,80,20])
        def read(box,deadline,after=0,engine='auto',external=None):
            if engine=='guard':
                self.assertEqual(box,line['box'])
                self.assertEqual(external,dict(frame=5,version=1))
                return dict(unchanged=True)
            if after:
                return dict(self.frame,captured=after+17,lines=[dict(line,text='完成')])
            return dict(self.frame,lines=[line])
        self.session.ocr.read=Mock(side_effect=read)
        r=self.read('click_text',text='确定',verify_text='完成')
        self.assertTrue(r['sent'] and r['matched'])
        self.assertEqual(r['captured']-r['operation_finished_ms'],17)
        packets=self.session.control.sendall.call_args_list
        self.assertEqual(len(packets),2)
        for packet in packets:
            self.assertEqual(struct.unpack_from('>iiHH',packet.args[0],10),(140,110,1600,960))
