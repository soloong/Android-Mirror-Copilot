import json
import unittest
from unittest.mock import Mock
import mirror_mcp
import server
import vision


class VisionTest(unittest.TestCase):
    def setUp(self):
        self.app=server.App('unused','unused')
        self.addCleanup(self.app.shutdown)
        self.session=self.app.session=server.Session(self.app,'pad')
        self.session.control=Mock()
        self.session.adb=Mock(side_effect=AssertionError('no device screenshots'))
        self.app.diagnostics.ownership(dict(client_id='reader_A',mode='readonly',owner_revision=0))

    def test_tools_share_frame_and_do_not_control(self):
        self.session.pixels.read=Mock(return_value=dict(frame=23,geometry_version=3,
            stream_frame=32,captured=1001,pts_us=98765,result=dict(pixels=5)))
        for name,args in zip(vision.NAMES,[dict(color='00ff00'),
                dict(template_id='a'*24,template_box=[1,2,3,4]),{}]):
            reply=mirror_mcp.call_tool(self.app,name,args)
            value=json.loads(reply['content'][0]['text'])
            self.assertEqual((value['frame'],value['captured'],value['pts_us']),(23,1001,98765))
            self.assertEqual(self.session.pixels.read.call_args.kwargs['engine'],'vision_pixels')
        self.session.control.sendall.assert_not_called()
        self.session.geometry_version=4
        with self.assertRaises(ValueError):
            mirror_mcp.call_tool(self.app,vision.NAMES[2],{})

    def test_invalid_arguments(self):
        for i,args in [(0,dict(color='bad')),(0,dict(color='#00ff00',tolerance=True)),
                       (1,dict(png_base64='abc!')),(1,dict(template_id='a'*24)),
                       (1,dict(template_id='a'*24,template_box=[0,0,513,3])),
                       (2,dict(frame_id='a'*24)),(2,dict(reference_id='b'*24,include_png=True))]:
            with self.assertRaises(ValueError):
                vision.validate(vision.NAMES[i],args)

    def test_response_ignores_old_frames(self):
        self.app.diagnostics.completed_input=Mock(return_value=1000)
        self.session.pixels.read=Mock(side_effect=[
            dict(geometry_version=1,frame=i,captured=t,displayed_ms=t+4,result=dict(checks=[dict(passed=True)]))
            for i,t in enumerate([999,1017])])
        report=vision.run_checks(self.app,self.session,vision.LATENCY,
            dict(after_operation='key',conditions=[dict(color='ff0000')],interval_ms=50))
        self.assertEqual((report['attempts'],report['operation_to_bridge_ms'],report['operation_to_display_ms']),(2,17,21))

    def test_case_titles_isolated_and_cleaned(self):
        step=dict(label='默认步骤',conditions=[dict(color='ffffff')])
        def sample(*args,**kwargs):
            current=list(self.session.running_cases.values())
            self.assertEqual(current,[dict(title='焦点回归',index=1,total=1,state='执行中')])
            return dict(geometry_version=1,frame=2,captured=100,result=dict(checks=[dict(passed=True)]))
        self.session.pixels.read=Mock(side_effect=sample)
        report=vision.run_checks(self.app,self.session,vision.CASE,dict(title='焦点回归',steps=[step]))
        self.assertEqual(report['title'],'焦点回归')
        self.assertEqual(self.session.last_case['state'],'通过')
        self.assertFalse(self.session.running_cases)
        self.session.pixels.read.side_effect=ValueError('interrupt')
        with self.assertRaises(ValueError):
            vision.run_checks(self.app,self.session,vision.CASE,dict(steps=[step]))
        self.assertFalse(self.session.running_cases)
        self.assertEqual(self.session.last_case['title'],'默认步骤')
        self.assertEqual(self.session.last_case['state'],'已中断')
        for title in (None,False,'a'*101,'a\nb'):
            with self.assertRaises(ValueError):
                vision.run_checks(self.app,self.session,vision.CASE,dict(title=title,steps=[step]))
        self.assertEqual(self.session.pixels.read.call_count,2)

    def test_read_only_case(self):
        self.session.pixels.read=Mock(return_value=dict(geometry_version=1,frame=2,captured=100,
            result=dict(checks=[dict(passed=False),dict(passed=True)])))
        step=dict(conditions=[dict(color='000000'),dict(color='ffffff')],timeout_ms=100)
        for stop in (True,False):
            report=vision.run_checks(self.app,self.session,vision.CASE,
                dict(steps=[step,dict(step,mode='any')],stop_on_failure=stop))
            self.assertFalse(report['passed'])
            self.assertEqual(report['succeeded'],int(not stop))
            self.assertEqual(report['skipped'],int(stop))
        self.session.control.sendall.assert_not_called()

    def test_preflight_and_skew(self):
        self.session.pixels.read=Mock()
        for bad in [dict(color='ff0000',keys=[23]),dict(color='ff0000',absent=1),
                    dict(reference_id='f'*24,frame_id='a'*24),dict(color='000000',min_pixels=-1)]:
            with self.assertRaises(ValueError):
                vision.run_checks(self.app,self.session,vision.CASE,
                    dict(steps=[dict(conditions=[dict(color='000000')]),dict(conditions=[bad])]))
        self.session.pixels.read.assert_not_called()
        v=vision.sync_result(dict(sampled=200,main_ms=180,secondary_ms=170),2,9,True)
        self.assertEqual((v['main_age_ms'],v['secondary_age_ms'],v['secondary_minus_main_ms']),(20,30,-10))
        self.assertFalse(v['within_skew'])

    def test_combined_editor_one_read_per_source(self):
        self.app.ocr_token='enabled'
        self.session.ocr.read=Mock(return_value=dict(frame=7,captured=500,width=100,height=60,
            geometry_version=1,engine='vision',lines=[dict(text='暂停播放',score=.8,box=[4,0,12,10])],
            result=dict(checks=[dict(passed=True,pixels=3)])))
        nodes=[{'resource-id':str(i)} for i in range(70)]+[{'resource-id':'x:id/play','focused':True}]
        read=Mock(return_value=nodes)
        args=dict(steps=[dict(conditions=[
            dict(ocr='暂停',box=[10,5,20,20],min_score=.8),
            dict(ui='play',focused=True),
            dict(color='ffffff'),
            dict(ocr='暂停',exact=True,absent=True),
            dict(ui='x:id/play',exact=True)])])
        result=vision.run_checks(self.app,self.session,vision.CASE,args,read)
        self.assertTrue(result['passed'])
        self.assertEqual(result['steps'][0]['frame'],7)
        self.assertEqual(len(self.session.ocr.read.call_args.kwargs['external']['conditions']),1)
        self.session.ocr.read.assert_called_once()
        read.assert_called_once()
        self.session.control.sendall.assert_not_called()

    def test_ui_without_frame_and_missing_data(self):
        check=dict(ui='ok',field='text',exact=True,absent=True)
        args=dict(conditions=[check])
        with self.assertRaises(ValueError):
            vision.run_checks(self.app,self.session,vision.WAIT,args,Mock(return_value=[]))
        read=Mock(return_value=[{'text':'OK button'}])
        value=vision.run_checks(self.app,self.session,vision.WAIT,args,read)
        self.assertTrue(value['matched'])
        self.assertEqual(value['checks'][0]['source'],'uiautomator')
        self.assertNotIn('frame',value)
        for bad in [dict(ui='a',focused=1),dict(ui='a',field='text',source='activity_views'),
                    dict(ocr=''),dict(ocr='a',min_score=2),dict(ocr='x',color='ffffff'),
                    dict(ui='a',box=[0,0,3,4]),dict(ocr='a',box=[0,0,1,-1])]:
            with self.assertRaises(ValueError):
                vision.prepare(dict(conditions=[bad]))

    def test_full_tree_not_limited_to_preview(self):
        from types import SimpleNamespace
        xml='<hierarchy>'+''.join('<node text="node%d" focused="false"/>'%i for i in range(80))+'</hierarchy>'
        self.session.adb=Mock(return_value=SimpleNamespace(stdout=xml.encode()))
        reply=mirror_mcp.call_tool(self.app,vision.WAIT,dict(conditions=[dict(ui='node79',field='text',focused=False)]))
        self.assertTrue(json.loads(reply['content'][0]['text'])['matched'])
        self.session.adb.return_value.stdout=b'unavailable'
        with self.assertRaises(ValueError):
            mirror_mcp.call_tool(self.app,vision.WAIT,dict(conditions=[dict(ui='node79',field='text',absent=True)]))

    def test_black_frame_does_not_prove_text_is_absent(self):
        with self.assertRaisesRegex(ValueError,'近黑'):
            vision.ocr_check(dict(ocr='暂停',absent=True),dict(black_frame=True))
