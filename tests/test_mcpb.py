import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
import zipfile
from mcpb.build import build
from agent_access import SCHEMAS


class BundleTest(unittest.TestCase):
    @unittest.skipUnless(shutil.which('node'), 'needs Node.js')
    def test_read_only_bundle(self):
        with tempfile.TemporaryDirectory() as folder:
            home = Path(folder)
            with zipfile.ZipFile(build(home)) as archive:
                self.assertEqual(set(archive.namelist()), {'index.cjs','catalog.json','manifest.json','LICENSE'})
                archive.extractall(home)
            requests = [dict(method='initialize'),dict(method='tools/list'),dict(method='ping')]
            for name,args in [('mirror_press_keys',{'keys':[23]}),('mirror_record_start',{}),
                              ('mirror_shell',{}),('mirror_status',{'client_id':'fake'}),
                              ('mirror_find_text',{}),('mirror_wait_visual',{'conditions':'bad'}),
                              ('mirror_run_case',{'steps':[],'confirm':True}),
                              ('mirror_find_color',{'color':'abcdef','tolerance':True}),
                              ('mirror_windows',{}),('mirror_run_case',{'steps':[{'conditions':[{'ocr':'Ready'}]}]})]:
                requests.append(dict(method='tools/call',params=dict(name=name,arguments=args)))
            data=''.join(json.dumps(dict(r,id=i,jsonrpc='2.0'))+'\n' for i,r in enumerate(requests))
            result=subprocess.run(['node',str(home/'index.cjs')],env=dict(os.environ,HOME=folder,USERPROFILE=folder),
                                  input=data,text=True,capture_output=True,check=True,timeout=10)
            replies=list(map(json.loads,result.stdout.splitlines()))
            tools=replies[1]['result']['tools']
            self.assertEqual({t['name']:t['inputSchema'] for t in tools},SCHEMAS)
            self.assertEqual(len(tools),21)
            catalog = Path(__file__).resolve().parents[1] / "mcpb/catalog.json"
            self.assertEqual(tools, json.loads(catalog.read_text(encoding="utf-8"))["tools"])
            self.assertTrue(all(t['annotations']['readOnlyHint'] for t in tools))
            self.assertEqual(replies[2]['result'],{})
            self.assertEqual([r['error']['code'] for r in replies[3:]],[-32602]*8+[-32000]*2)
