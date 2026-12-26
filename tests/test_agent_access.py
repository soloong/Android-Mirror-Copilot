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
