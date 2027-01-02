import shutil
import json
import threading
import time
import unittest
from unittest.mock import Mock,patch
from urllib.error import HTTPError
from urllib.request import Request,urlopen

import agent_access as access
import copilot_mcp as cp
import server


class AgentAccessTest(unittest.TestCase):
    def setUp(self):
        self.http=server.ThreadingHTTPServer(('127.0.0.1',0),server.Handler)
        self.app=self.http.app=server.App('unused','unused')
        self.http.authority='127.0.0.1:'+str(self.http.server_port)
        self.url='http://'+self.http.authority
        self.app.control_token='full'
        self.app.ocr_token='ocr'
        self.app.session=server.Session(self.app,'test-pad')
        self.app.session.control=Mock()
        self.app.session.adb=Mock(side_effect=AssertionError('no input or shell'))
        self.app.diagnostics.ownership(dict(client_id='test_client',mode='test',owner_revision=0))
        threading.Thread(target=self.http.serve_forever,daemon=True).start()

    def tearDown(self):
        self.http.shutdown()
        self.http.server_close()
        self.app.diagnostics.shutdown.set()

    def post(self,path,data,token=None,**extra):
        headers={'Content-Type':'application/json',**extra}
        if token: headers['Authorization']='Bearer '+token
        else: headers['X-Mirror-Token']=self.app.token
        with urlopen(Request(self.url+path,data=json.dumps(data).encode(),headers=headers),timeout=4) as r:
            return json.load(r) if r.status==200 else r.status

    def test_token_bound_profiles_and_expiry(self):
        rpc=dict(jsonrpc='2.0',method='tools/list',id=1)
        def forbidden(path,token,**extra):
            with self.assertRaises(HTTPError) as e:self.post(path,rpc,token,**extra)
            self.assertEqual(e.exception.code,403)
        forbidden('/agent/mcp','full')
        self.post('/agent/http',dict(action='enable'))
        key=self.post('/agent/http',dict(action='copy'))['token']
        for other in [self.app.token,'full','ocr',self.app.access.lite]:
            forbidden('/agent/mcp',other)
        forbidden('/mcp',key)
        forbidden('/agent/mcp',key,Origin='https://example.org')
        forbidden('/agent/mcp',key,Host='other')
        for path,token in [('/agent/mcp',key),('/mcp',self.app.access.lite)]:
            names={t['name'] for t in self.post(path,rpc,token)['result']['tools']}
            self.assertEqual(names,set(access.DESCRIPTIONS))
            self.assertTrue(names <= cp.READS)
            self.assertEqual(self.post(path,dict(jsonrpc='2.0',method='notifications/initialized'),token),202)
            for name in set(cp.ROUTES)-cp.READS:
                msg=dict(rpc,method='tools/call',params=dict(name=name,arguments={},_window='main'))
                self.assertEqual(self.post(path,msg,token)['error']['code'],-32602)
            msg=dict(rpc,method='tools/call',params=dict(name='mirror_status',arguments={}))
            self.assertIn('"mode": "test"',self.post(path,msg,token)['result']['content'][0]['text'])
            msg['params']['arguments']['key']=23
            self.assertIn('error',self.post(path,msg,token))
        self.app.session.control.sendall.assert_not_called()
        self.app.session.adb.assert_not_called()
        self.post('/agent/http',dict(action='disable'))
        forbidden('/agent/mcp',key)
        self.post('/agent/http',dict(action='enable'))
        forbidden('/agent/mcp',key)

    def test_lite_validation_and_window_routing(self):
        message=dict(jsonrpc='2.0',id=2,method='tools/call')
        def call(**fields):
            return self.post('/mcp',dict(message,**fields),self.app.access.lite)
        self.assertIn('error',call())
        for args in [{},{'text':5},{'text':'菜单','box':[]},{'text':'菜单','window_id':False}]:
            self.assertIn('error',call(params=dict(name='mirror_find_text',arguments=args)))
        self.assertIn('error',call(method='tasks/cancel',params={'key':'0'*32}))
        with patch.object(access.ocr,'recognize',return_value={'lines':[]}) as read:
            params=dict(name='mirror_find_text',arguments={'text':'菜单'},_window='unknown',_task='invalid')
            self.assertFalse(call(params=params)['result'].get('isError'))
            read.assert_called_once_with(self.app,'mirror_find_text',{'text':'菜单'})
            params['arguments']['window_id']='unknown'
            self.assertTrue(call(params=params)['result']['isError'])
            self.assertEqual(read.call_count,1)

    def test_statistics_are_bounded_and_do_not_keep_payloads(self):
        for i in range(110):
            self.app.access.record('mirror_status',time.monotonic(),dict(isError=i%2==0,secret='private-data'))
        self.app.access.record('untrusted-name',0,{})
        rows=self.app.access.stats()
        self.assertEqual(len(rows),1)
        self.assertNotIn('private-data',str(rows))
        self.assertEqual((rows[0]['calls'],rows[0]['errors']),(100,50))

    def test_lite_visual_checks_and_isolation(self):
        def call(tool, **args):
            request = dict(jsonrpc='2.0', id=1, method='tools/call',
                           params=dict(name='mirror_'+tool, arguments=args))
            return self.post('/mcp', request, self.app.access.lite)

        def data(reply):
            return json.loads(reply['result']['content'][0]['text'])

        caps = data(call('capabilities'))
        self.assertEqual(set(caps['tools']), set(access.SCHEMAS))
        self.assertTrue(caps['read_only'])
        self.assertEqual(caps['current']['mode'], 'test')
        for name in ('tap', 'press_keys', 'regression_compare', 'adb_shell', 'record_start',
                     'sequence', 'speed_set', 'case_record_start', 'act_and_verify'):
            self.assertEqual(call(name)['error']['code'], -32602)
        for args in (dict(color='abcdef', tolerance=True), dict(color='ffffff', _task='fake'),
                     dict(color='123456', window_id=1)):
            self.assertEqual(call('find_color', **args)['error']['code'], -32602)
        for step in (dict(action='tap', conditions=[dict(ocr='Ready')]),
                     dict(conditions=[dict(ocr='Ready', key=23)]),
                     dict(conditions=[dict(vision=dict(tool='tap', color='ffffff'))]),
                     dict(conditions=[dict(vision=dict(tool='find_color', color='ffffff', action='tap'))])):
            self.assertTrue(call('run_case', steps=[step])['result']['isError'])
        with patch.object(self.app.session.pixels, 'read') as read:
            read.return_value = dict(geometry_version=0, result=dict(pixels=10))
            self.assertEqual(data(call('find_color', color='abcdef', box=[0,0,5,5]))['pixels'],10)
        self.app.ocr_token = None
        self.assertTrue(call('inspect')['result']['isError'])
        self.assertTrue(call('wait_text', text='Ready')['result']['isError'])
        self.app.session.control.sendall.assert_not_called()
        self.app.session.adb.assert_not_called()

    @unittest.skipUnless(shutil.which('node'), 'needs Node.js')
    def test_lite_bundle_visual_pipeline(self):
        """Real bundle, desktop HTTP dispatcher and pixel worker, with a fixed RGBA source."""
        import os
        from pathlib import Path
        import subprocess
        import tempfile
        import zipfile
        from mcpb.build import build

        root = Path(__file__).resolve().parents[1]
        worker = """
        const {processFrame} = require('./web/vision.js');
        const data = new Uint8ClampedArray(64 * 48 * 4).fill(255);
        for (let y=8; y<24; y++) for (let x=16; x<48; x++)
          data.set([36,86,206,255],(y*64+x)*4);
        const live={width:64,height:48,data,geometry_version:1,frame:7,captured:123};
        require('node:readline').createInterface({input:process.stdin}).on('line', line=>{
          const options=JSON.parse(line);
          console.log(JSON.stringify(processFrame({live, options, version:1,
            id:'a'.repeat(24), expires:Date.now()+5000})));
        });
        """
        with tempfile.TemporaryDirectory() as tmp, subprocess.Popen(
            ['node','-e',worker], cwd=root, text=True, stdin=subprocess.PIPE, stdout=subprocess.PIPE
        ) as pixels:
            home = Path(tmp)
            with zipfile.ZipFile(build(home)) as bundle:
                bundle.extractall(home)
            config = home / '.android-mirror-ocr'
            config.mkdir()
            (config / 'lite.json').write_text(json.dumps(dict(
                port=self.http.server_port, token=self.app.access.lite)))

            def sample(*args, external, **kwargs):
                pixels.stdin.write(json.dumps(external)+'\n')
                pixels.stdin.flush()
                return json.loads(pixels.stdout.readline())

            color = dict(color='2456ce')
            frame = 'a' * 24
            checks = [('compare', {}), ('find_color', color), ('visual_focus', color),
                      ('find_image', dict(template_id=frame, template_box=[14,6,8,8])),
                      ('compare', dict(reference_id=frame)), ('wait_visual', dict(conditions=[dict(vision=dict(tool='find_color',
                           color='2456ce', region=[16,8,32,16], min_pixels=512))])),
                      ('run_case', dict(steps=[dict(conditions=[color]),
                                               dict(conditions=[dict(color='ff0000')],timeout_ms=150),
                                               dict(conditions=[color])]))]
            messages = [dict(jsonrpc='2.0', method='tools/call', id=i,
                             params=dict(name='mirror_'+name, arguments=args))
                        for i,(name,args) in enumerate(checks)]
            with patch.object(self.app.session.pixels, 'read', side_effect=sample):
                result = subprocess.run(['node', str(home/'index.cjs')], text=True,
                    env=dict(os.environ, HOME=tmp, USERPROFILE=tmp), capture_output=True,
                    input=''.join(json.dumps(m)+'\n' for m in messages), timeout=15, check=True)
            replies = [json.loads(line)['result'] for line in result.stdout.splitlines()]
            self.assertFalse(any(r.get('isError') for r in replies), replies)
            saved, found, focus, image, diff, wait, case = [
                json.loads(r['content'][0]['text']) for r in replies]
            self.assertEqual(saved['frame_id'], frame)
            self.assertEqual(found['pixels'], 512)
            self.assertEqual(focus['candidates'][0]['box'], [16,8,32,16])
            self.assertTrue(image['matched'] and diff['identical'] and wait['matched'])
            self.assertEqual((case['succeeded'], case['failed'], case['skipped']), (1,1,1))
            self.app.session.control.sendall.assert_not_called()
            self.app.session.adb.assert_not_called()
