import json
import tempfile
import threading
import time
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import Mock, patch
from urllib.request import Request, urlopen

import copilot_mcp as cp
import ocr_mcp
import parallel
import server


class QueueTests(unittest.TestCase):
    def test_shared_result_cancellation_and_late_response(self):
        frame = [12]
        queue = ocr_mcp.FrameQueue(frame_number=lambda:frame[0])
        end = time.monotonic()+2
        key = 'a'*32
        def first():
            with parallel.request(None,dict(_task=key,_budget=2)):
                return queue.read(None,end)
        with ThreadPoolExecutor(3) as pool:
            a = pool.submit(first)
            job = queue.poll()
            b = pool.submit(queue.read,None,end)
            for _ in range(100):
                if queue.stats()['merged']:break
                time.sleep(.005)
            self.assertEqual(queue.stats()['merged'],1)
            parallel.cancel(key)
            with self.assertRaisesRegex(ValueError,'取消'):
                a.result(timeout=1)
            frame[0]+=1
            c = pool.submit(queue.read,None,end)
            self.assertTrue(queue.complete(dict(id=job['id'],frame=12)))
            self.assertEqual(b.result()['frame'],12)
            second = queue.poll()
            self.assertFalse(queue.complete(dict(id=job['id'],frame=12)))
            self.assertTrue(queue.complete(dict(id=second['id'],frame=13)))
            self.assertEqual(c.result()['frame'],13)

    def test_waits_never_merge_or_outlive_session(self):
        queue = ocr_mcp.FrameQueue(frame_number=lambda:12)
        with ThreadPoolExecutor(2) as pool:
            jobs = [pool.submit(queue.read,None,time.monotonic()+2,after=1) for _ in range(2)]
            for _ in range(100):
                if queue.stats()['pending']==2:break
                time.sleep(.005)
            self.assertEqual(queue.stats(),dict(merged=0,pending=2))
            queue.close()
            for job in jobs:
                with self.assertRaisesRegex(ValueError,'投屏已停止'):
                    job.result(timeout=1)

    def test_task_deadline_and_precancel(self):
        key = 'b'*32
        parallel.cancel(key)
        with self.assertRaisesRegex(ValueError,'取消'):
            with parallel.request(None,dict(_task=key,_budget=3)):
                self.fail()
        with self.assertRaisesRegex(ValueError,'超时'):
            with parallel.request(None,dict(_task='c'*32,_budget=.08)):
                ocr_mcp.FrameQueue().read(None,time.monotonic()+1)

    def test_client_scoping(self):
        x,y=cp.Scheduler(),cp.Scheduler()
        x.jobs[7]=dict(key='d'*32,id='a',cancelled=False)
        y.jobs[7]=dict(key='e'*32,id='b',cancelled=False)
        with patch('copilot_mcp.control') as remote:
            self.assertFalse(y.cancel(task_id='a'))
            x.submit(dict(method='notifications/cancelled',params=dict(requestId=7)))
            x.management.shutdown()
            self.assertEqual(remote.call_args.args[0]['params']['key'],'d'*32)
            self.assertFalse(y.jobs[7]['cancelled'])
        y.management.shutdown()
        x.pool.shutdown()
        y.pool.shutdown()


class WindowTests(unittest.TestCase):
    def setUp(self):
        self.root=server.App('unused','unused')
        self.root.ocr_token='ocr'
        self.root.control_token='control'
        self.root.record_token='record'
        self.root.actions_token='action'
        self.http=server.ThreadingHTTPServer(('127.0.0.1',0),server.Handler)
        self.http.app=self.root
        self.http.authority='127.0.0.1:'+str(self.http.server_port)
        threading.Thread(target=self.http.serve_forever,kwargs=dict(poll_interval=.03),daemon=True).start()
        work=tempfile.TemporaryDirectory()
        self.addCleanup(work.cleanup)
        m=patch.object(ocr_mcp,'DIRECTORY',Path(work.name))
        m.start()
        self.addCleanup(m.stop)
        for role,name in [('control','control'),('ocr','connection'),('record','record'),('action','actions')]:
            ocr_mcp.publish(self.http.server_port,role,name+'.json')
        self.child=self.root.resolve(self.web('/windows/open',{})['window_id'])
        for app,serial in [(self.root,'A'),(self.child,'B')]:
            app.session=server.Session(app,serial)
            app.session.control=Mock()
            app.diagnostics.ownership(dict(mode='test',client_id='test_'+serial+'_client',owner_revision=0))

    def tearDown(self):
        self.http.shutdown()
        self.http.server_close()
        for app in list(self.root.windows.values()):app.shutdown()

    def web(self,path,event):
        req=Request('http://'+self.http.authority+path,data=json.dumps(event).encode(),
                    headers={'X-Mirror-Token':self.root.token})
        with urlopen(req,timeout=2) as reply:
            return json.load(reply)

    def invoke(self,name,window='main',fail=False,**args):
        reply=cp.handle(dict(method='tools/call',id=1,jsonrpc='2.0',
                             params=dict(name='mirror_'+name,arguments=dict(args,window_id=window))))
        result=reply['result']
        self.assertEqual(bool(result.get('isError')),fail,result)
        return json.loads(result['content'][-1]['text'])

    def test_two_devices_isolate_input_ocr_records_and_shutdown(self):
        wid=self.child.window_id
        self.assertEqual([row['serial'] for row in self.invoke('windows')],['A','B'])
        with self.assertRaises(ValueError):
            self.child.check_device('A')
        self.assertEqual(self.invoke('capabilities',wid)['current']['stream']['serial'],'B')
        self.child.session.ocr.read=Mock(return_value=dict(frame=1,width=500,height=500,lines=[],recognition_ms=5))
        self.assertEqual(self.invoke('ocr',wid)['serial'],'B')
        with parallel.request(self.root,{},True):
            self.invoke('press_keys',fail=True,keys=[19])
            self.invoke('press_keys',wid,keys=[22])
        self.root.session.control.sendall.assert_not_called()
        self.child.session.control.sendall.assert_called_once()
        self.assertEqual(self.invoke('operation_history',wid)['operations'][-1]['serial'],'B')
        self.assertNotIn('B',[o['serial'] for o in self.invoke('operation_history')['operations']])
        self.child.diagnostics.ownership(dict(mode='readonly',client_id='test_B_client',owner_revision=1))
        self.invoke('press_keys',wid,fail=True,keys=[22])
        self.invoke('record_start',wid,fail=True)
        self.assertEqual(self.invoke('record_status',wid)['mode'],'readonly')
        self.assertEqual(self.invoke('record_status')['mode'],'test')
        self.web('/windows/close',dict(window_id=wid))
        self.invoke('press_keys',wid,fail=True,keys=[19])
        self.assertTrue(self.child.session.closed)
        self.assertFalse(self.root.session.closed)
        self.root.session.control.sendall.assert_not_called()

    def test_parallel_input_different_devices_same_device_conflict(self):
        barrier=threading.Barrier(2)
        for app in (self.root,self.child):
            app.session.control.sendall.side_effect=lambda _:barrier.wait(2)
        with ThreadPoolExecutor(2) as pool:
            jobs=[pool.submit(self.invoke,'press_keys',w,keys=[19]) for w in self.root.windows]
            self.assertEqual([j.result()['sent'] for j in jobs],[1,1])
        with parallel.request(self.root,{},True):
            self.invoke('press_and_read',fail=True,key=23)
        self.root.session.control.sendall.assert_called_once()

    def test_sequence_preflight_and_stop(self):
        session=self.root.session
        self.invoke('sequence',fail=True,steps=[dict(key=20),dict(key=21,condition='text')])
        self.invoke('sequence',fail=True,steps=[dict(key=20),dict(key=26)])
        self.invoke('sequence',fail=True,steps=[dict(key=20)]*9)
        session.control.sendall.assert_not_called()
        session.observations.read=Mock(side_effect=[dict(baseline_id='a'*24),
            dict(captured=10**14,matched=True),dict(baseline_id='b'*24),TimeoutError()])
        result=self.invoke('sequence',steps=[dict(key=20),dict(key=22),dict(key=23)])
        self.assertFalse(result['completed'])
        self.assertEqual(result['stopped_at'],2)
        self.assertEqual(len(result['results']),2)
        self.assertTrue(result['results'][1]['timed_out'])
        self.assertEqual(session.control.sendall.call_count,2)

    def test_sequence_owner_lost(self):
        def change(*args,**kwargs):
            self.root.diagnostics.ownership(dict(mode='readonly',client_id='test_A_client',owner_revision=1))
            return dict(baseline_id='a'*24)
        self.root.session.observations.read=change
        result=self.invoke('sequence',steps=[dict(key=19),dict(key=22)])
        self.assertFalse(result['completed'])
        self.root.session.control.sendall.assert_not_called()

    def test_timeline_read_target_window(self):
        child=self.child
        lane=child.session.snapshots.lanes['timeline']
        lane.read=Mock(return_value=dict(timeline=dict(enabled=True,captures=[])))
        value=self.invoke('timeline',child.window_id,limit=2)
        self.assertTrue(value['enabled'])
        self.assertEqual(lane.read.call_args.kwargs['external'],dict(limit=2))
        self.invoke('timeline',child.window_id,fail=True,limit=25)
        self.assertEqual(lane.read.call_count,1)

    def test_catalog_complete(self):
        self.assertEqual(len(cp.TOOLS),71)
        self.assertEqual(len(set(t['name'] for t in cp.TOOLS)),71)
        for t in cp.TOOLS:
            name=t['name']
            if name not in ('mirror_tasks','mirror_cancel','mirror_windows','mirror_capabilities'):
                self.assertIn('window_id',t['inputSchema']['properties'])
                self.assertIn(name,cp.ROUTES)
        self.assertFalse(set(cp.core.WRITES)&cp.READS)
        self.assertTrue(all('window_id' not in t['inputSchema']['properties'] for t in ocr_mcp.TOOLS))

    def test_all_control_tools_denied_in_readonly(self):
        self.child.diagnostics.ownership(dict(mode='readonly',client_id='test_B_client',owner_revision=1))
        inputs=dict(speed_status={}, speed_release=dict(run_id='0'*16), speed_stop=dict(run_id='0'*16),
                    speed_set=dict(run_id='0'*16,down_kbps=10,up_kbps=10,seconds=5,delay_ms=0),
                    case_record_start=dict(package='org.example.demo'),case_record_stop={},
                    regression_start=dict(plan={},confirm=True),regression_compare=dict(baselines=[]),
                    runtime=dict(package='org.example.demo'),profile_start=dict(package='org.example.demo'),
                    profile_status=dict(run_id='sample'),profile_report=dict(run_id='sample'),
                    profile_stop=dict(run_id='sample'),sequence=dict(steps=[dict(key=20)]),click_text=dict(text='确定'),act_and_verify=dict(action='key',key=19),
                    install_apk=dict(path='/demo.apk',confirm=True),push_file=dict(path='/demo.bin',confirm=True),
                    uninstall_apk=dict(package='org.example.demo',confirm=True),
                    clear_app_data=dict(package='org.example.demo',confirm=True),
                    start_app=dict(package='org.example.demo'),stop_app=dict(package='org.example.demo'),
                    send_text=dict(text='demo'),
                    log_sync=dict(enabled=True),adb_shell=dict(command='adb shell date'),
                    tap=dict(x=1,y=1,width=3,height=3),swipe=dict(x=0,y=0,end_x=1,end_y=1,width=3,height=3),
                    press_keys=dict(keys=[19]),launch_link=dict(uri='demo://page',package='com.example.app'),
                    mark=dict(label='test'),run_script=dict(script='keys 19'),stop_script=dict(run_id='invalid'),
                    press_and_read=dict(key=19),record_start={},record_stop={})
        guarded={t['name'] for t in cp.TOOLS if t['name'] not in cp.READS and t['name']!='mirror_cancel'}
        self.assertEqual(guarded,{'mirror_'+name for name in inputs})
        for name,args in inputs.items():
            with self.subTest(name=name):
                result=self.invoke(name,self.child.window_id,fail=True,**args)
                self.assertIn('自动测试',result['error'])
        self.child.session.control.sendall.assert_not_called()
        self.root.session.control.sendall.assert_not_called()
