import sys
import base64
import importlib.util
import hashlib
import io
import tempfile
from types import SimpleNamespace
from unittest.mock import Mock, patch
import json
from pathlib import Path
import socket
import struct
import subprocess
import shlex
import threading
import time
import unittest
from urllib.error import HTTPError
from urllib.request import Request, urlopen

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
spec = importlib.util.spec_from_file_location('mirror', Path(__file__).resolve().parents[1] / 'server.py')
mirror = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mirror)


class ProtocolTest(unittest.TestCase):
    def test_fragmented_socket_and_eof(self):
        left, right = socket.socketpair()
        try:
            left.sendall(b'ab'); left.sendall(b'cd'); left.shutdown(socket.SHUT_WR)
            self.assertEqual(mirror.exact(right,4), b'abcd')
            with self.assertRaises(ConnectionError): mirror.exact(right,1)
        finally:
            left.close(); right.close()

    def test_touch_matches_scrcpy_wire_format_and_releases_pressure(self):
        event = dict(action=0,x=2000,y=-1,width=1600,height=960)
        packet=mirror.touch_packet(event)
        self.assertEqual(len(packet),32)
        self.assertEqual(struct.unpack('>BBQiiHHHII',packet),
                         (2,0,0xfffffffffffffffe,1599,0,1600,960,65535,0,0))
        event['action']=1
        self.assertEqual(struct.unpack('>H',mirror.touch_packet(event)[22:24])[0],0)
        event['width']=0
        with self.assertRaises(ValueError): mirror.touch_packet(event)


class KeyControlTest(unittest.TestCase):
    def session(self):
        result=mirror.Session(mirror.App('/fake/adb','server'),'chosen-device')
        result.control=Mock()
        return result

    def test_custom_key_tap_supports_any_android_integer_without_whitelist(self):
        session=self.session()
        session.key_event(dict(key=999,action='tap'))
        self.assertEqual(session.control.sendall.call_args.args[0],mirror.key_packet(999,0)+mirror.key_packet(999,1))
        self.assertEqual(len(mirror.key_packet(24,0)),14)
        for invalid in (-1,2147483648,True,1.5,'1;reboot'):
            with self.subTest(key=invalid),self.assertRaises(ValueError):session.key_event(dict(key=invalid))

    def test_down_repeat_up_and_release_are_balanced(self):
        session=self.session()
        session.key_event(dict(key=23,action='down'));session.key_event(dict(key=23,action='down'))
        packets=[call.args[0] for call in session.control.sendall.call_args_list]
        self.assertEqual([struct.unpack('>BBIII',packet)[3] for packet in packets],[0,1])
        with self.assertRaises(ValueError):session.key_event(dict(key=23,action='tap'))
        session.key_event(dict(key=23,action='up'));session.key_event(dict(key=23,action='up'))
        self.assertEqual(session.control.sendall.call_count,3)
        session.key_event(dict(key=24,action='down'));session.key_event(dict(key=25,action='down'))
        session.release_keys()
        self.assertEqual(session.control.sendall.call_args.args[0],mirror.key_packet(24,1)+mirror.key_packet(25,1))
        self.assertEqual(session.pressed_keys,{})

    def test_longpress_uses_system_flag_sequence_on_selected_device(self):
        session=self.session()
        with patch.object(mirror.subprocess,'run',return_value=SimpleNamespace(stdout=b'',stderr=b'')) as run:
            session.key_event(dict(key=82,action='long'))
            self.assertEqual(run.call_args.args[0],['/fake/adb','-s','chosen-device','shell','input','keyevent','--longpress','82'])
            self.assertEqual(run.call_args.kwargs['timeout'],5)
        session.control.sendall.assert_not_called()
        session.key_event(dict(key=23,action='down'))
        with patch.object(mirror.subprocess,'run') as run:
            with self.assertRaises(ValueError):session.key_event(dict(key=82,action='long'))
            run.assert_not_called()

    def test_close_releases_held_keys_before_socket_shutdown(self):
        session=self.session();session.key_event(dict(key=23,action='down'));session.close()
        self.assertEqual(session.control.sendall.call_args.args[0],mirror.key_packet(23,1))
        self.assertEqual(session.pressed_keys,{})
        self.assertTrue(session.closed)


class BundledServerTest(unittest.TestCase):
    def test_bundled_server_matches_version_and_digest(self):
        manifest = json.loads((mirror.BUNDLED_SERVER.parent / 'manifest.json').read_text())
        self.assertEqual(manifest['version'], mirror.VERSION)
        self.assertEqual(hashlib.sha256(mirror.BUNDLED_SERVER.read_bytes()).hexdigest(), manifest['sha256'])

    def test_sessions_only_release_their_own_resources(self):
        app = mirror.App('/fake/adb', str(mirror.BUNDLED_SERVER), server_version='4.0')
        first, second = mirror.Session(app, 'same-device'), mirror.Session(app, 'same-device')
        calls = []
        ports = iter((30001, 30002))
        def fake_adb(session, *args, **kwargs):
            calls.append((session, args))
            return SimpleNamespace(stdout=str(next(ports)).encode() if args[:2] == ('forward', 'tcp:0') else b'')
        procs = [Mock(stdout=io.BytesIO()), Mock(stdout=io.BytesIO())]
        metadata = [b'\0', b'device'.ljust(64,b'\0'), struct.pack('>III',0x68323634,1600,960)]
        with patch.object(mirror.Session,'adb',autospec=True,side_effect=fake_adb), \
             patch.object(mirror.subprocess,'Popen',side_effect=procs) as popen, \
             patch.object(mirror.socket,'create_connection',side_effect=lambda *a,**kw:Mock()), \
             patch.object(mirror,'exact',side_effect=metadata*2):
            first.start(); second.start()
            self.assertNotEqual(first.remote, second.remote)
            starts = [call.args[0] for call in popen.call_args_list]
            self.assertIn(app.server_version, starts[0])
            scids = [next(arg for arg in args if arg.startswith('scid=')) for args in starts]
            self.assertNotEqual(scids[0], scids[1])
            first.close(); first.close()
            procs[0].terminate.assert_called_once()
            procs[1].terminate.assert_not_called()
            removed = [args for session,args in calls if args[:2]==('forward','--remove')]
            self.assertEqual(removed,[('forward','--remove','tcp:30001')])
            deletes = [args for session,args in calls if args[:3]==('shell','rm','-f')]
            self.assertEqual(deletes,[('shell','rm','-f',first.remote)])
            second.close()
            self.assertTrue(all('kill-server' not in args and '--remove-all' not in args for _,args in calls))


class VersionSelectionTest(unittest.TestCase):
    def test_installed_versions_have_no_allowlist(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            binary, server = root / 'scrcpy', root / 'scrcpy-server'
            binary.touch(); server.touch()
            for version in ('2.4', '3.3.1', '4.0', '4.1-dev'):
                with self.subTest(version=version), patch.object(mirror.subprocess,'run',return_value=SimpleNamespace(
                        stdout=f'scrcpy {version} <https://github.com/Genymobile/scrcpy>\n',stderr='')) as run:
                    for selected in (root, binary):
                        self.assertEqual(mirror.resolve_scrcpy(str(selected)),(str(server.resolve()),version))
                    self.assertEqual(run.call_args.args[0],[str(binary),'--version'])

    def test_homebrew_symlink_uses_matching_share_directory(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            binary = root / 'Cellar/scrcpy/4.0/bin/scrcpy'
            server = root / 'Cellar/scrcpy/4.0/share/scrcpy/scrcpy-server'
            binary.parent.mkdir(parents=True); server.parent.mkdir(parents=True)
            binary.touch(); server.touch()
            link = root / 'bin/scrcpy'; link.parent.mkdir(); link.symlink_to(binary)
            with patch.object(mirror.subprocess,'run',return_value=SimpleNamespace(stdout='scrcpy 4.0\n',stderr='')):
                self.assertEqual(mirror.resolve_scrcpy(str(link)),(str(server.resolve()),'4.0'))

    def test_missing_server_does_not_silently_mix_in_bundled_server(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory); (root / 'scrcpy').touch()
            with patch.object(mirror.subprocess,'run',return_value=SimpleNamespace(stdout='scrcpy 4.0\n',stderr='')):
                with self.assertRaisesRegex(ValueError,'配套'):
                    mirror.resolve_scrcpy(str(root))

    def test_unreadable_version_fails_without_guessing(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory); (root / 'scrcpy').touch(); (root / 'scrcpy-server').touch()
            with patch.object(mirror.subprocess,'run',return_value=SimpleNamespace(stdout='not scrcpy',stderr='')):
                with self.assertRaisesRegex(ValueError,'读取'):
                    mirror.resolve_scrcpy(str(root))

    def test_default_bundle_and_explicit_server_version(self):
        self.assertEqual(mirror.resolve_scrcpy(),(str(mirror.BUNDLED_SERVER),mirror.VERSION))
        with tempfile.TemporaryDirectory() as directory:
            server = Path(directory) / 'scrcpy-server'; server.touch()
            with self.assertRaisesRegex(ValueError,'scrcpy-version'):
                mirror.resolve_scrcpy(server_override=str(server))
            self.assertEqual(mirror.resolve_scrcpy(server_override=str(server),version_override='4.0'),(str(server.resolve()),'4.0'))


class WebLinkTest(unittest.TestCase):
    def test_encoded_uri_command(self):
        uri="demo://page?id=4&m1=%E6%99%B4%E5%A4%A9%26a%2Bb&quote=O'Neil&literal=$(whoami)"
        command=mirror.launch_command('/path with spaces/adb','chosen-device','com.example.app',uri)
        self.assertEqual(command[:4],['/path with spaces/adb','-s','chosen-device','shell'])
        remote=shlex.split(command[4])
        self.assertEqual(remote[-1],uri)
        self.assertEqual(remote[remote.index('-p')+1],'com.example.app')

    def test_invalid_inputs_rejected_before_adb(self):
        for uri in ('http://example.com','file:///local','demo://page?x=%3Cid%3E','demo://page?x=%GG'):
            with self.subTest(uri=uri),self.assertRaises(ValueError):
                mirror.launch_command('adb','device','com.example.app',uri)

    def test_live_session_cannot_launch_on_another_device(self):
        app=mirror.App('adb','server');app.devices=lambda:[dict(serial='active',state='device')]
        self.addCleanup(app.diagnostics.shutdown.set)
        app.diagnostics.ownership(dict(client_id='client_A1',owner_revision=0,mode='user'))
        app.session=SimpleNamespace(id='session1',serial='active',closed=False)
        event=dict(serial='active',session='session1',package='com.example.app',uri='demo://page?id=0',
                   client_id='client_A1',owner_revision=1)
        with patch.object(mirror.subprocess,'Popen') as popen:
            for changed in ({'serial':'other'},{'session':'old'},{'session':None}):
                with self.assertRaises(ValueError):app.launch_link({**event,**changed})
            with self.assertRaises(PermissionError):app.launch_link({**event,'owner_revision':0})
            popen.assert_not_called()

    def test_launch_without_mirroring_and_adb_error_reporting(self):
        app=mirror.App('adb','server');app.devices=lambda:[dict(serial='selected',state='device')]
        self.addCleanup(app.diagnostics.shutdown.set)
        app.diagnostics.ownership(dict(client_id='client_A1',owner_revision=0,mode='user'))
        event=dict(serial='selected',package='com.example.app',uri='demo://page?id=100',
                   client_id='client_A1',owner_revision=1)
        with patch.object(mirror.subprocess,'Popen') as popen:
            process=popen.return_value
            process.returncode=0
            process.communicate.return_value=('Starting: Intent',None)
            self.assertTrue(app.launch_link(event)['ok'])
            self.assertEqual(popen.call_args.args[0][1:3],['-s','selected'])
            self.assertNotIn('-W',shlex.split(popen.call_args.args[0][-1]))
            process.communicate.return_value=('Error: Activity not started',None)
            self.assertFalse(app.launch_link(event)['ok'])
        with self.assertRaises(ValueError):app.launch_link({**event,'session':'stale'})
        with self.assertRaises(ValueError):app.launch_link({**event,'serial':'disconnected'})


class HttpTest(unittest.TestCase):
    def setUp(self):
        self.server=mirror.ThreadingHTTPServer(('127.0.0.1',0),mirror.Handler)
        self.server.app=mirror.App('/unused/adb','/unused/server')
        self.server.app.devices=lambda: [dict(serial='test-device',state='device',model='test')]
        self.server.authority='127.0.0.1:'+str(self.server.server_port)
        self.base='http://'+self.server.authority
        threading.Thread(target=self.server.serve_forever,daemon=True).start()

    def tearDown(self):
        self.server.shutdown(); self.server.server_close(); self.server.app.shutdown()

    def test_ocr_resources(self):
        with urlopen(self.base + '/') as response:
            self.assertEqual(response.headers['X-Frame-Options'], 'DENY')
            self.assertIn(b'open-ocr', response.read())
        with urlopen(self.base + '/ocr/index.html') as response:
            self.assertEqual(response.headers['X-Frame-Options'], 'SAMEORIGIN')
        with urlopen(self.base + '/ocr/worker.js') as response:
            self.assertEqual(response.headers.get_content_type(), 'text/javascript')
        for path in ('/ocr/prepare.py', '/ocr/../server.py', '/ocr/assets/other.onnx'):
            with self.assertRaises(HTTPError) as error:
                urlopen(self.base + path)
            self.assertEqual(error.exception.code, 403)

    def test_auth_origin_and_host(self):
        with self.assertRaises(HTTPError) as error: urlopen(self.base+'/devices')
        self.assertEqual(error.exception.code,403)
        headers={'X-Mirror-Token':self.server.app.token}
        with urlopen(Request(self.base+'/devices',headers=headers)) as response:
            self.assertEqual(json.load(response)[0]['serial'],'test-device')
        for extra in ({'Origin':'https://example.com'},{'Host':'evil.example'}):
            with self.assertRaises(HTTPError) as error:
                urlopen(Request(self.base+'/devices',headers={**headers,**extra}))
            self.assertEqual(error.exception.code,403)

    def test_stale_session_cannot_control_or_stop(self):
        request=Request(self.base+'/stop',data=b'{"session":"stale"}',
                        headers={'X-Mirror-Token':self.server.app.token})
        with self.assertRaises(HTTPError) as error: urlopen(request)
        self.assertEqual(error.exception.code,400)

    def test_page_close_allows_new_tab_to_claim_and_rejects_late_close(self):
        app = self.server.app
        diagnostics = app.diagnostics
        owner = diagnostics.ownership(dict(client_id='browser-123', owner_revision=0, mode='user'))
        app.session = session = mirror.Session(app, 'test-device')
        payload = dict(client_id=owner['client_id'], owner_revision=owner['revision'], session=session.id)
        request = Request(self.base + '/page-close', data=json.dumps(payload).encode(),
                          headers={'X-Mirror-Token': app.token})
        with urlopen(request) as response:
            self.assertTrue(json.load(response)['ok'])
        self.assertTrue(session.closed)
        self.assertIsNone(app.session)
        self.assertIsNone(diagnostics.owner['client_id'])
        reopened = diagnostics.ownership(dict(client_id='browser-456', owner_revision=2, mode='user'))
        with self.assertRaises(HTTPError) as error:
            urlopen(request)
        self.assertEqual(error.exception.code, 403)
        self.assertEqual(diagnostics.owner['client_id'], reopened['client_id'])

    def test_python_script_requires_test_mode_and_runs_startup_snapshot(self):
        original = self.server.app
        original.diagnostics.shutdown.set()
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder).resolve()
            script_dir = root / 'web-mirror-scripts'
            script_dir.mkdir()
            script = script_dir / 'check.py'
            (root / 'fixture.txt').write_text('fixture from working directory')
            script.write_text('import os, sys\nfrom pathlib import Path\n'
                              'print(os.environ["ANDROID_SERIAL"], sys.argv[0])\n'
                              'print(Path("fixture.txt").read_text())\n')
            app = self.server.app = mirror.App('/unused/adb', '/unused/server',
                                               python_script=script, selected_serial='test-device', python_workdir=root)
            script.write_text('raise RuntimeError("not the selected content")\n')
            owner = app.diagnostics.ownership(dict(client_id='browser-123', owner_revision=0, mode='user'))

            def run(revision, **extra):
                payload = dict(client_id='browser-123', owner_revision=revision, serial='test-device', **extra)
                request = Request(self.base + '/python-script', data=json.dumps(payload).encode(),
                                  headers={'X-Mirror-Token': app.token})
                with urlopen(request) as response:
                    return json.load(response)

            with self.assertRaises(HTTPError) as error:
                run(owner['revision'])
            self.assertEqual(error.exception.code, 403)
            test_owner = app.diagnostics.ownership(dict(client_id='browser-123', owner_revision=1, mode='test'))
            with self.assertRaises(HTTPError):
                run(test_owner['revision'])
            app.grants.update(dict(client_id='browser-123',owner_revision=2,serial='test-device',enabled=True,capability='python'))
            result = run(test_owner['revision'], script='/ignored/browser-path.py')
            self.assertEqual(result['exit_code'], 0)
            self.assertEqual(result['output'].splitlines(), [f'test-device {script}', 'fixture from working directory'])
            self.assertEqual(result['operation']['kind'], 'python-script')
            request = Request(self.base + '/diagnostics', headers={'X-Mirror-Token': app.token})
            with urlopen(request) as response:
                info = json.load(response)
            self.assertEqual(info['python_script'], str(script))
            self.assertEqual(info['python_workdir'], str(root))




class McpHttpTest(HttpTest):
    def rpc(self, method, params=None, notification=False, headers=None):
        request = dict(jsonrpc='2.0', method=method, params=params or {})
        if not notification:
            request['id'] = 1
        request_headers = {'Content-Type': 'application/json', 'Authorization': 'Bearer ' + self.server.app.token}
        request_headers.update(headers or {})
        return urlopen(Request(self.base + '/mcp', data=json.dumps(request).encode(), headers=request_headers))

    def call(self, name, args=None):
        with self.rpc('tools/call', dict(name=name, arguments=args or {})) as response:
            return json.load(response)['result']

    def web_script(self, action, payload):
        request = Request(self.base + '/test-script/' + action, data=json.dumps(payload).encode(),
                          headers={'X-Mirror-Token': self.server.app.token})
        with urlopen(request) as response:
            return json.load(response)

    def finish_script(self, run_id):
        deadline = time.monotonic() + 3
        while time.monotonic() < deadline:
            result = self.web_script('status', {'run_id': run_id})
            if result['state'] != 'running':
                return result
            time.sleep(0.01)
        self.fail('test script did not finish')

    def setup_script_session(self):
        app = self.server.app
        session = mirror.Session(app, 'test-device')
        session.control = Mock()
        app.session = session
        owner = app.diagnostics.ownership(dict(client_id='browser-123', owner_revision=0, mode='test'))
        return session, dict(client_id=owner['client_id'], owner_revision=owner['revision'],
                             session=session.id, serial=session.serial)

    def test_cli_to_control_bridge(self):
        import os
        session, ctx = self.setup_script_session()
        app = self.server.app
        app.grants.update(dict(ctx,capability='shell',enabled=True))
        session.android_user=Mock(return_value='10')
        session.adb=Mock(return_value=SimpleNamespace(stdout=b'package:org.demo\n'))
        cli=Path(__file__).resolve().parents[1]/'android-copilot'
        with tempfile.TemporaryDirectory() as folder:
            config=Path(folder)/'.android-mirror-ocr'
            config.mkdir()
            (config/'control.json').write_text(json.dumps(dict(port=self.server.server_port,token=app.token)))
            def run(*argv):
                return subprocess.run([sys.executable,str(cli),'--window','main',*argv],
                    env=dict(os.environ,HOME=folder,USERPROFILE=folder,ANDROID_MIRROR_SMOKE='0'),
                    capture_output=True,text=True,timeout=10)
            self.assertEqual(json.loads(run('list-apps','--json').stdout)['packages'],['org.demo'])
            self.assertEqual(json.loads(run('send-text','Hello').stdout)['method'],'direct')
            self.assertEqual(run('uninstall-apk','org.demo').returncode,2)
            with patch.object(app,'manage_app',return_value=dict(ok=True)) as manage:
                for cmd,tool in [('install-apk','install_apk'),('upload-file','push_file'),
                                 ('clean-apk','clear_app_data'),('start-app','start_app'),
                                 ('stop-app','stop_app'),('uninstall-apk','uninstall_apk')]:
                    options=[] if cmd in ('start-app','stop-app') else ['--confirm']
                    result=run(cmd,'org.demo',*options)
                    self.assertEqual(result.returncode,0,result.stderr)
                    self.assertEqual(manage.call_args.args[0],'mirror_'+tool)
                    self.assertEqual(manage.call_args.args[1]['session'],session.id)

    def test_app_permissions_and_text(self):
        session, ctx = self.setup_script_session()
        app = self.server.app
        args = dict(package='org.example.demo',confirm=True)
        for tool in ('mirror_clear_app_data','mirror_uninstall_apk','mirror_start_app','mirror_stop_app'):
            self.assertTrue(self.call(tool,args if 'app_data' in tool or 'uninstall' in tool else
                                      dict(package=args['package']))['isError'])
        app.grants.update(dict(ctx,capability='shell',enabled=True))
        with patch.object(app,'start_device_command') as start:
            for invalid in [dict(args,confirm=1),dict(args,package='org.example;id')]:
                self.assertTrue(self.call('mirror_clear_app_data',invalid)['isError'])
            self.assertTrue(self.call('mirror_push_file',dict(path='/missing',confirm=True))['isError'])
            start.assert_not_called()
        for text,kind in [('test %s',1),('汉字 🎵',9)]:
            self.assertFalse(self.call('mirror_send_text',dict(text=text))['isError'])
            data = text.encode()
            packet = session.control.sendall.call_args.args[0]
            self.assertEqual(packet, (struct.pack('>BI',1,len(data)) if kind==1 else
                                      struct.pack('>BQBI',9,0,1,len(data)))+data)
            self.assertNotIn(text,str(app.diagnostics.records))
        app.diagnostics.owner['mode']='readonly'
        self.assertTrue(self.call('mirror_send_text',dict(text='test'))['isError'])
        session.adb=Mock(side_effect=[SimpleNamespace(stdout=b'10\n'),SimpleNamespace(stdout=b'package:org.demo\npackage:org.test\n'),SimpleNamespace(stdout=b'unknown')])
        result=self.call('mirror_list_apps',dict(contains='demo'))
        self.assertEqual(json.loads(result['content'][0]['text'])['packages'],['org.demo'])

        self.assertEqual(session.adb.call_args.args[-2:],('--user','10'))
        self.assertTrue(self.call('mirror_list_apps')['isError'])

    def test_package_commands(self):
        import zipfile
        session, ctx = self.setup_script_session()
        app = self.server.app
        for key in ('shell','files'):
            app.grants.update(dict(ctx,capability=key,enabled=True))
        session.android_user=Mock(return_value='10')
        with tempfile.TemporaryDirectory() as folder, patch('server.subprocess.Popen') as start:
            proc=start.return_value.__enter__.return_value
            proc.returncode=0
            proc.communicate.return_value=(b'Success\n',None)
            apk=Path(folder)/'a b.apk'
            with zipfile.ZipFile(apk,'w') as archive:
                archive.writestr('AndroidManifest.xml','demo')
            data=dict(path=str(apk),confirm=True)
            self.assertFalse(self.call('mirror_install_apk',data)['isError'])
            self.assertEqual(start.call_args.args[0][1:],['-s',session.serial,'install','-R','--user','10',str(apk)])
            self.assertNotIn(folder,str(app.diagnostics.records))
            for name,verb in [('clear_app_data','clear'),('uninstall_apk','uninstall'),('start_app','start'),('stop_app','force-stop')]:
                args=dict(package='org.example.demo')
                if verb in ('clear','uninstall'): args['confirm']=True
                self.assertFalse(self.call('mirror_'+name,args)['isError'])
                self.assertIn(verb,start.call_args.args[0])
            proc.communicate.return_value=(b'Failure [INSTALL_FAILED_VERSION_DOWNGRADE]',None)
            self.assertTrue(self.call('mirror_install_apk',dict(data,replace=True))['isError'])
            self.assertIn('-r',start.call_args.args[0])

    @unittest.skipIf(sys.platform=='win32','Requires a POSIX shell')
    def test_push_bytes(self):
        session, ctx = self.setup_script_session()
        app = self.server.app
        for key in ('shell','files'):
            app.grants.update(dict(ctx,capability=key,enabled=True))
        with tempfile.TemporaryDirectory() as folder:
            source=Path(folder)/"测试 ' $(false).bin"
            source.write_bytes(bytes(range(256))*1024)
            dest=Path(folder)/'Download'/source.name
            args=dict(path=str(source),confirm=True)
            def local(event,command,**kwargs):
                self.assertEqual(command[1:5],['-s',session.serial,'shell','-T'])
                script=command[-1].replace('/sdcard/',folder+'/')
                return subprocess.Popen(['sh','-c',script],stdin=kwargs['stdin'],stdout=subprocess.PIPE,stderr=subprocess.STDOUT)
            with patch.object(app,'start_device_command',side_effect=local) as run:
                self.assertTrue(self.call('mirror_push_file',dict(args,destination='/sdcard/../x'))['isError'])
                run.assert_not_called()
                self.assertFalse(self.call('mirror_push_file',args)['isError'])
                self.assertEqual(dest.read_bytes(),source.read_bytes())
                source.write_bytes(b'replaced')
                self.assertTrue(self.call('mirror_push_file',args)['isError'])
                self.assertNotEqual(dest.read_bytes(),source.read_bytes())
                self.assertFalse(self.call('mirror_push_file',dict(args,overwrite=True))['isError'])
                self.assertEqual(dest.read_bytes(),source.read_bytes())
                self.assertEqual(list(dest.parent.iterdir()),[dest])

    def test_server_executes_whole_script_and_mcp_reads_same_results(self):
        app = self.server.app
        session, context = self.setup_script_session()
        app.device_shell = Mock(return_value=dict(exit_code=0, timed_out=False, truncated=False, output='device result'))
        with self.assertRaises(HTTPError) as failure:
            self.web_script('start', {**context, 'script': 'keys 20\npython test.py'})
        self.assertIn('第 2 行', failure.exception.read().decode())
        session.control.sendall.assert_not_called()
        with self.assertRaises(HTTPError):
            self.web_script('start', {**context,'script':'keys 20\nadb shell date'})
        session.control.sendall.assert_not_called()
        app.grants.update(dict(context,enabled=True,capability='shell'))
        run_id = self.web_script('start', {**context, 'script': '# note\r\nkeys 20, 23\r\nwait 0\r\nadb shell getprop ro.product.model',
                                           'interval_ms': 0})['run_id']
        result = self.finish_script(run_id)
        self.assertEqual(result['state'], 'completed')
        self.assertEqual([(step['line'], step['name']) for step in result['results']], [(2, 'keys'), (3, 'wait'), (4, 'adb')])
        self.assertEqual(session.control.sendall.call_count, 2)
        self.assertEqual(app.device_shell.call_args.args[0]['command'], 'shell getprop ro.product.model')
        mcp = self.call('mirror_script_status', {'run_id': run_id, 'from_step': 2})
        incremental = json.loads(mcp['content'][0]['text'])
        self.assertEqual(incremental['next_step'], 3)
        self.assertEqual(incremental['results'], [result['results'][-1]])

    def test_stop_interrupts_server_wait_and_does_not_send_remaining_keys(self):
        session, context = self.setup_script_session()
        started = self.call('mirror_run_script', {'script': 'wait 5000\nkeys 23'})
        run_id = json.loads(started['content'][0]['text'])['run_id']
        with self.assertRaises(HTTPError) as failure:
            self.web_script('stop', {**context, 'owner_revision': 0, 'run_id': run_id})
        self.assertEqual(failure.exception.code, 403)
        self.web_script('stop', {**context, 'run_id': run_id})
        self.assertEqual(self.finish_script(run_id)['state'], 'cancelled')
        session.control.sendall.assert_not_called()

    def test_press_read_isolated_mcp(self):
        import ocr_mcp
        app = self.server.app
        app.ocr_token, app.actions_token = 'read-only', 'nav-only'
        session, context = self.setup_script_session()
        request = {'method':'tools/call','params':{'name':'mirror_press_and_read',
                   'arguments':{'key':82, 'text':'音量', 'timeout_ms':1500, 'settle_ms':0}}}
        def display():
            job = session.ocr.poll()
            if job:
                session.ocr.complete(dict(id=job['id'], captured=job['after']+40, engine='vision',
                    frame=26, width=1600, height=960, recognition_ms=110,
                    lines=[dict(text='音量+',score=0.3, box=[100,500,90,38])]))
        with tempfile.TemporaryDirectory() as tmp, patch.object(ocr_mcp,'DIRECTORY',Path(tmp)):
            ocr_mcp.publish(self.server.server_port, app.ocr_token)
            ocr_mcp.publish(self.server.server_port, app.actions_token, 'actions.json')
            self.assertTrue(ocr_mcp.handle(request)['isError'])
            session.control.sendall.assert_not_called()
            thread = threading.Thread(target=display)
            thread.start()
            reply = ocr_mcp.handle(request, action=True)
            thread.join(2)
            self.assertFalse(reply['isError'], reply)
            value = json.loads(reply['content'][0]['text'])
            self.assertEqual(value['lines'][0]['text'], '音量+')
            self.assertEqual(session.control.sendall.call_count, 1)

    def test_separate_ocr_credentials(self):
        self.server.app.ocr_token = 'ocr-only'
        def read(token):
            return urlopen(Request(self.base+'/ocr/read', data=b'{"name":"mirror_press_keys"}',
                                   headers={'Authorization':'Bearer '+token}))
        with self.assertRaises(HTTPError) as error:
            read(self.server.app.token)
        self.assertEqual(error.exception.code, 403)
        with read('ocr-only') as response:
            self.assertTrue(json.load(response)['isError'])
        with self.assertRaises(HTTPError) as error:
            self.rpc('tools/list', headers={'Authorization':'Bearer ocr-only'})
        self.assertEqual(error.exception.code, 403)

    def test_copilot_gesture_cancelled_on_handover(self):
        session, event = self.setup_script_session()
        def handover(_):
            self.server.app.diagnostics.ownership({**event, 'mode': 'user'})
        with patch('mirror_mcp.time.sleep', side_effect=handover):
            reply = self.call('mirror_tap', dict(x=3, y=5, width=10, height=10, duration_ms=500))
        self.assertTrue(reply['isError'])
        self.assertIsNone(session.active_touch)
        self.assertEqual([call.args[0][1] for call in session.control.sendall.call_args_list], [0, 3])

    def test_copilot_routes_and_isolation(self):
        import copilot_mcp as cp
        import ocr_mcp
        session, event = self.setup_script_session()
        app = self.server.app
        def invoke(name, **args):
            return cp.handle(dict(jsonrpc='2.0', id=1, method='tools/call',
                                  params=dict(name=name, arguments=args)))['result']
        def read(name, **args):
            result = invoke(name, **args)
            self.assertFalse(result['isError'], result)
            return json.loads(result['content'][0]['text'])
        with tempfile.TemporaryDirectory() as tmp, patch.object(ocr_mcp,'DIRECTORY',Path(tmp)):
            for key, file in [('control', 'control'), ('ocr', 'connection'), ('actions','actions'), ('record','record')]:
                setattr(app, key + '_token', key)
                ocr_mcp.publish(self.server.server_port, key, file + '.json')
            catalog = cp.handle(dict(jsonrpc='2.0',id=1,method='tools/list'))['result']['tools']
            self.assertEqual(len(catalog), len({t['name'] for t in catalog}))
            self.assertEqual(read('mirror_capabilities')['current']['mode'], 'test')
            self.assertTrue(all(t['name']!='mirror_link_cases' for t in catalog))
            self.assertTrue(read('mirror_operation_history')['operations'])
            self.assertTrue(read('mirror_log_sync', enabled=False)['sync_log'] is False)
            self.assertTrue(invoke('mirror_operation_history',limit=-1)['isError'])
            self.assertTrue(invoke('mirror_tap',x=20,y=5,width=20,height=20)['isError'])
            read('mirror_swipe',x=2,y=5,end_x=6,end_y=9,width=20,height=20,duration_ms=0)
            self.assertIsNone(session.active_touch)
            self.assertEqual(session.control.sendall.call_count, 3)
            session.display = {'displayed_frames': 42}
            self.assertEqual(read('mirror_stream_health')['display'], session.display)
            for mode in ('user','readonly'):
                owner = app.diagnostics.ownership({**event, 'mode': mode})
                event['owner_revision'] = owner['revision']
                self.assertEqual(read('mirror_status')['mode'], mode)
                read('mirror_record_status')
                for name, args in [('mirror_log_sync',dict(enabled=True)),('mirror_adb_shell',dict(command='adb shell date')),
                                   ('mirror_tap',dict(x=2,y=3,width=8,height=9)), ('mirror_record_start',{}),
                                   ('mirror_press_and_read',dict(key=19)),('mirror_press_keys',dict(keys=[19]))]:
                    self.assertTrue(invoke(name, **args)['isError'],name)
            self.assertEqual(session.control.sendall.call_count, 3)
            for token in ('ocr','record','actions'):
                with self.assertRaises(HTTPError) as error:
                    self.rpc('tools/list', headers={'Authorization': 'Bearer ' + token})
                self.assertEqual(error.exception.code,403)

    def test_mcp_auth_and_handshake(self):
        for headers in ({'Authorization': ''}, {'Origin': 'https://example.com'}):
            with self.assertRaises(HTTPError) as error:
                self.rpc('initialize', headers=headers)
            self.assertEqual(error.exception.code, 403)
        with self.rpc('initialize', {'protocolVersion': '2025-06-18'}) as response:
            self.assertEqual(json.load(response)['result']['protocolVersion'], '2025-06-18')
        with self.rpc('notifications/initialized', notification=True) as response:
            self.assertEqual(response.status, 202)
            self.assertEqual(response.read(), b'')
        with self.rpc('tools/list') as response:
            self.assertIn('mirror_press_keys', [tool['name'] for tool in json.load(response)['result']['tools']])

    def test_browser_test_panel_binds_command_to_owner_and_current_stream(self):
        app = self.server.app
        session = mirror.Session(app, 'test-device')
        session.control = Mock()
        app.session = session
        diagnostics = app.diagnostics
        context = dict(client_id='browser-123', owner_revision=0)
        owner = diagnostics.ownership({**context, 'mode': 'user'})

        def send(owner_revision, session_id=session.id, client_id=context['client_id']):
            payload = dict(session=session_id, client_id=client_id, owner_revision=owner_revision,
                           tool='mirror_press_keys', arguments={'keys': [23]})
            request = Request(self.base + '/test-action', data=json.dumps(payload).encode(),
                              headers={'X-Mirror-Token': app.token})
            with urlopen(request) as response:
                return json.load(response)['result']

        self.assertTrue(send(owner['revision'])['isError'])
        test_owner = diagnostics.ownership({**context, 'owner_revision': owner['revision'], 'mode': 'test'})
        self.assertTrue(send(owner['revision'])['isError'])
        self.assertTrue(send(test_owner['revision'], session_id='stale')['isError'])
        self.assertTrue(send(test_owner['revision'], client_id='other-browser')['isError'])
        session.control.sendall.assert_not_called()
        self.assertFalse(send(test_owner['revision'])['isError'])
        session.control.sendall.assert_called_once_with(mirror.key_packet(23, 0) + mirror.key_packet(23, 1))
        self.assertEqual(diagnostics.snapshot()['operations'][-1]['detail']['source'], 'web-test')

    def test_batch_uses_active_socket_and_stops_on_control_handover(self):
        app = self.server.app
        session = mirror.Session(app, 'test-device')
        session.control = Mock()
        app.session = session
        diagnostics = app.diagnostics
        context = dict(client_id='browser-123', owner_revision=0)
        self.assertTrue(self.call('mirror_press_keys', {'keys': [23]})['isError'])
        session.control.sendall.assert_not_called()
        diagnostics.ownership({**context, 'mode': 'test'})
        with patch('mirror_mcp.time.sleep', side_effect=lambda _: diagnostics.ownership({
                **context, 'owner_revision': 1, 'mode': 'user'})):
            result = self.call('mirror_press_keys', {'keys': [20, 23]})
        self.assertTrue(result['isError'])
        self.assertEqual(json.loads(result['content'][0]['text'])['sent'], 1)
        session.control.sendall.assert_called_once_with(mirror.key_packet(20, 0) + mirror.key_packet(20, 1))
        self.assertIs(app.session, session)

    def test_screenshot_and_log_read_are_bound_to_current_device(self):
        app = self.server.app
        session = mirror.Session(app, 'test-device')
        session.control = Mock()
        app.session = session
        marker = 'WM-abc123-000001'
        logs = f'older\n12-05 12:00:00.000  100  100 I WebMirror : {marker} marked\nnewer\n'
        session.adb = Mock(return_value=SimpleNamespace(stdout=logs.encode()))
        session.screenshots.read = Mock(return_value=dict(width=1600,height=960,frame=7,captured=123,
            image_width=960,image_height=576,data=base64.b64encode(bytes.fromhex('ffd8ff00')).decode()))
        result = self.call('mirror_screenshot')
        self.assertEqual(result['content'][0]['mimeType'], 'image/jpeg')
        self.assertEqual(json.loads(result['content'][1]['text'])['frame'],7)
        self.assertEqual(session.screenshots.read.call_args.kwargs['engine'],'preview')
        session.adb.assert_not_called()
        result = self.call('mirror_read_log', {'marker_id': marker})
        text = json.loads(result['content'][0]['text'])['output']
        self.assertIn('newer', text)
        self.assertNotIn('older', text)
        self.assertEqual(session.adb.call_args.args[0], 'logcat')

    def test_screenshot_queue_cropped_png_no_adb_fallback(self):
        session, event = self.setup_script_session()
        session.adb = Mock()
        def respond():
            job = session.screenshots.poll()
            self.assertEqual(job['box'],[5,6,20,40])
            self.assertEqual(job['engine'],'png')
            self.assertFalse(session.ocr.complete(job))
            session.screenshots.complete(dict(id=job['id'],frame=20,width=100,height=200,captured=42,
                image_width=20,image_height=40,data=base64.b64encode(bytes.fromhex('89504e470d0a1a0a')).decode()))
        from concurrent.futures import ThreadPoolExecutor
        with ThreadPoolExecutor() as pool:
            future=pool.submit(respond)
            reply=self.call('mirror_screenshot',dict(mode='png',box=[5,6,20,40]))
            future.result()
        self.assertEqual(reply['content'][0]['mimeType'],'image/png')
        session.screenshots.read = Mock(side_effect=TimeoutError('timeout'))
        self.assertTrue(self.call('mirror_screenshot')['isError'])
        for args in [dict(mode='adb'), dict(box=[0,0,1,0]), dict(box=[True,2,3,4])]:
            self.assertTrue(self.call('mirror_screenshot',args)['isError'])
        self.assertEqual(session.screenshots.read.call_count,1)
        def change(*args,**kwargs):
            self.server.app.session = None
            return {}
        session.screenshots.read.side_effect=change
        self.assertTrue(self.call('mirror_screenshot')['isError'])
        session.adb.assert_not_called()

    def test_log_sync_stops_on_handover(self):
        session,event = self.setup_script_session()
        diag = self.server.app.diagnostics
        self.assertTrue(diag.configure({**event,'enabled':True})['sync_log'])
        diag.ownership({**event,'mode':'readonly'})
        self.assertFalse(diag.sync_log)
        self.assertIsNone(diag.log_serial)

    def test_ui_state_filters_nodes_and_keeps_focused_element(self):
        app = self.server.app
        session = mirror.Session(app, 'test-device')
        session.control = Mock()
        app.session = session
        session.adb = Mock(return_value=SimpleNamespace(stdout=(
            '<hierarchy><node text="列表" focused="true"/><node text="唱这首歌" '
            'resource-id="test:id/sing" bounds="[1,2][3,4]"/></hierarchy>'.encode())))
        result = json.loads(self.call('mirror_ui_state', {'contains': 'id/sing'})['content'][0]['text'])
        self.assertEqual(result['focused'][0]['text'], '列表')
        self.assertEqual([entry['text'] for entry in result['nodes']], ['唱这首歌'])

    def test_ui_state_falls_back_to_activity_views_with_hidden_ancestors_filtered(self):
        app = self.server.app
        session = mirror.Session(app, 'test-device')
        session.control = Mock()
        app.session = session
        dump = ('  ACTIVITY com.example.app/.Main 1\n    View Hierarchy:\n'
                '      android.widget.FrameLayout{abcd V.E...... ........ 0,0-2000,1200}\n'
                '        android.widget.FrameLayout{abcd G.E...... ........ 0,0-2000,1200}\n'
                '          android.widget.TextView{abcd V.E...... ........ 0,0-20,20 #1 app:id/hidden}\n'
                '        android.widget.TextView{abcd V.E...... .F...... 0,0-20,20 #2 app:id/focus}\n')
        session.adb = Mock(side_effect=[subprocess.TimeoutExpired('uiautomator', 4),
                                       SimpleNamespace(stdout=dump.encode())])
        result = json.loads(self.call('mirror_ui_state')['content'][0]['text'])
        self.assertEqual(result['source'], 'activity_views')
        self.assertEqual(result['focused'][0]['resource-id'], 'app:id/focus')
        self.assertEqual([entry['resource-id'] for entry in result['nodes']], ['app:id/focus'])

    def test_stdio_resolves_connection_again_on_each_call(self):
        import mcp_stdio
        with tempfile.TemporaryDirectory() as folder, patch.object(mcp_stdio, 'MCP_DIRECTORY', Path(folder)):
            connection = Path(folder) / 'connection.json'
            request = dict(jsonrpc='2.0', id=1, method='ping')
            opener = mcp_stdio.build_opener(mcp_stdio.ProxyHandler({}), mcp_stdio.NoRedirect())
            connection.write_text(json.dumps(dict(port=self.server.server_port, token='stale')))
            self.assertIn('error', mcp_stdio.forward(opener, request))
            connection.write_text(json.dumps(dict(port=self.server.server_port, token=self.server.app.token)))
            self.assertEqual(mcp_stdio.forward(opener, request)['result'], {})


class DiagnosticHttpTest(HttpTest):
    def request(self,path,body=None):
        headers={'X-Mirror-Token':self.server.app.token}
        data=json.dumps(body).encode() if body is not None else None
        with urlopen(Request(self.base+path,data=data,headers=headers),timeout=5) as response:return json.load(response)

    def test_grants_require_local_ui_and_current_scope(self):
        app=self.server.app
        _,event=McpHttpTest.setup_script_session(self)
        data=dict(event,capability='shell',enabled=True)
        with self.assertRaises(HTTPError):
            self.request('/permissions',data)
        def change(**updates):
            request=Request(self.base+'/permissions',json.dumps(dict(data,**updates)).encode(),
                            {'X-Mirror-Token':app.token,'Origin':self.base})
            with urlopen(request,timeout=3) as response:
                return json.load(response)['grants']
        with self.assertRaises(HTTPError):
            change(serial='other')
        self.assertEqual(set(change()),{'shell'})
        self.assertEqual(change(enabled=False),{})
        change()
        app.diagnostics.ownership(dict(client_id=event['client_id'],owner_revision=1,mode='user'))
        self.assertEqual(app.grants.snapshot(),{})

    def test_link_checks_only_after_explicit_valid_launch(self):
        app=self.server.app
        session=app.session=mirror.Session(app,'test-device')
        self.addCleanup(session.close)
        app.diagnostics.ownership(dict(client_id='client_A1',owner_revision=0,mode='user'))
        event=dict(serial=session.serial,session=session.id,package='com.example.app',uri='demo://detail?id=1',
                   title='打开详情',steps=[dict(conditions=[dict(color='#66AAFF')])],client_id='client_A1',owner_revision=1)
        with patch.object(mirror.subprocess,'Popen') as popen:
            self.assertIn('demo://detail',self.request('/links/check',event)['command'])
            for changed in [dict(steps=[dict(command='invalid')]),dict(session='other'),dict(owner_revision=0)]:
                with self.assertRaises(HTTPError):
                    self.request('/launch-link',{**event,**changed})
            popen.assert_not_called()
            popen.return_value.returncode=0
            popen.return_value.communicate.return_value=('Starting: Intent',None)
            session.pixels.read=Mock(side_effect=[dict(geometry_version=1,frame=i,captured=t,
                result=dict(checks=[dict(passed=True)])) for i,t in enumerate([10,10**14])])
            result=self.request('/launch-link',event)
            self.assertTrue(result['report']['passed'])
            self.assertEqual(result['report']['steps'][0]['attempts'],2)
            popen.assert_called_once()

    def test_notices_and_visible_case(self):
        notices=self.request('/notices')
        self.assertIn('MIT License',notices['mit'])
        self.assertIn('Apache License',notices['apache'])
        session=self.server.app.session=mirror.Session(self.server.app,"test-device")
        session.running_cases[1]=dict(title='双屏回归',index=1,total=2,state='执行中')
        self.assertEqual(self.request('/diagnostics')['case']['title'],'双屏回归')
        session.close()
        self.assertIsNone(self.request('/diagnostics')['case'])

    def test_lan_endpoints_with_local_adb_fixture(self):
        app=self.server.app
        event=dict(client_id='client_A1',owner_revision=1,address='10.1.2.3:2024')
        with tempfile.TemporaryDirectory() as tmp, patch.object(mirror.lan,'MCP_DIRECTORY',Path(tmp)):
            adb=Path(tmp)/'test adb'
            adb.write_text('''#!/bin/sh
case "$1" in
  mdns) echo 'TV _adb._tcp. 10.1.2.3:2024';;
  devices) echo 'List of devices attached'
           if test -f "$0.connected"; then echo "10.1.2.3:2024 device model:TV"; fi;;
  connect) test "$2" = '10.1.2.3:2024' && touch "$0.connected";;
  *) exit 1;;
esac
''')
            adb.chmod(0o700)
            app.adb=str(adb)
            with patch.object(mirror.lan,'read_neighbors',return_value=['10.1.2.3']):
                rows=self.request('/lan-devices')['rows']
            self.assertEqual(len(rows),1)
            self.assertEqual(rows[0]['source'],'ADB 服务')
            self.request('/ownership',dict(client_id='client_A1',mode='readonly',owner_revision=0))
            with self.assertRaises(HTTPError) as error:
                self.request('/lan-connect',event)
            self.assertEqual(error.exception.code,403)
            self.assertFalse(Path(str(adb)+'.connected').exists())
            self.request('/ownership',dict(client_id='client_A1',mode='user',owner_revision=1))
            response=self.request('/lan-connect',dict(event,owner_revision=2))
            self.assertEqual(response['serial'],event['address'])
            self.assertEqual(response['devices'][0]['state'],'device')
            self.assertEqual(mirror.lan.history(),[event['address']])
            with self.assertRaises(HTTPError) as rejected:
                urlopen(Request(self.base+'/lan-devices',headers={'Authorization':'Bearer '+app.access.lite}))
            self.assertEqual(rejected.exception.code,403)

    def test_control_owner_gate_and_audit_response(self):
        app=self.server.app
        self.request('/ownership',dict(client_id='client_A1',owner_revision=0,mode='user'))
        session=mirror.Session(app,'test-device');session.control=Mock();app.session=session
        event=dict(session=session.id,client_id='client_A1',owner_revision=0,type='key',key=23)
        with self.assertRaises(HTTPError) as rejected:self.request('/control',event)
        self.assertEqual(rejected.exception.code,403);session.control.sendall.assert_not_called()
        result=self.request('/control',{**event,'owner_revision':1})
        self.assertEqual(result['operation']['status'],'sent');self.assertEqual(result['operation']['detail']['key'],23)
        snapshot=self.request('/diagnostics')
        self.assertFalse(snapshot['sync_log']);self.assertEqual(snapshot['owner']['mode'],'user')
        self.assertTrue(any(row['status']=='rejected' for row in snapshot['operations']))

    def test_web_shell_binds_device_and_requires_current_owner(self):
        app = self.server.app
        self.request('/ownership', dict(client_id='client_A1', owner_revision=0, mode='user'))
        session = mirror.Session(app, 'test-device')
        app.session = session
        command = 'adb shell dumpsys usb | head -20'
        event = dict(client_id='client_A1', owner_revision=1, session=session.id,
                     serial=session.serial, command=command)
        with patch.object(mirror.subprocess, 'Popen') as popen:
            for invalid in ({'owner_revision': 0}, {'serial': 'other-device'}, {'command': 'adb kill-server'}):
                with self.assertRaises(HTTPError):
                    self.request('/adb-shell', {**event, **invalid})
            popen.assert_not_called()

            def start(argv, **kwargs):
                self.assertEqual(argv, ['/unused/adb', '-s', session.serial,
                                        'shell', '-T', 'dumpsys usb | head -20'])
                kwargs['stdout'].write(b'USB device status')
                return process

            process = popen.return_value
            process.wait.return_value = 0
            popen.side_effect = start
            with self.assertRaises(HTTPError):
                self.request('/adb-shell',event)
            app.grants.update(dict(event,enabled=True,capability='shell'))
            result = self.request('/adb-shell', event)
            self.assertEqual((result['exit_code'], result['output']), (0, 'USB device status'))
            self.assertNotIn(command, json.dumps(result['operation']))

    def test_input_is_delivered_while_external_link_waits_for_adb(self):
        from concurrent.futures import ThreadPoolExecutor
        app=self.server.app
        self.request('/ownership',dict(client_id='client_A1',owner_revision=0,mode='user'))
        session=mirror.Session(app,'test-device');session.control=Mock();app.session=session
        access=dict(client_id='client_A1',owner_revision=1,session=session.id)
        waiting, finish=threading.Event(),threading.Event()

        def wait_for_adb(timeout):
            waiting.set()
            if not finish.wait(5):
                raise AssertionError('test did not finish')
            return 'Starting: Intent', None

        with patch.object(mirror.subprocess,'Popen') as popen, ThreadPoolExecutor(2) as workers:
            process=popen.return_value
            process.returncode=0
            process.communicate.side_effect=wait_for_adb
            link=workers.submit(self.request,'/launch-link',dict(
                **access,serial='test-device',package='com.example.app',uri='demo://page?id=18'))
            try:
                self.assertTrue(waiting.wait(2))
                control=workers.submit(self.request,'/control',dict(**access,type='key',key=22))
                self.assertEqual(control.result(timeout=2)['operation']['status'],'sent')
                session.control.sendall.assert_called_once()
                self.assertFalse(link.done())
            finally:
                finish.set()
            self.assertTrue(link.result(timeout=2)['ok'])

    def test_video_envelope_contains_bridge_receive_time(self):
        self.request('/ownership',dict(client_id='client_A1',owner_revision=0,mode='user'))
        payload=b'video-packet';header=struct.pack('>QI',12345,len(payload))
        video,writer=socket.socketpair()
        self.addCleanup(video.close)
        with writer:
            writer.sendall(header+payload)
        def start(session):
            session.video=video;session.control=Mock()
            return dict(session=session.id,name='test',width=100,height=100)
        with patch.object(mirror.Session,'start',start):
            path='/stream?serial=test-device&client_id=client_A1&owner_revision=1&token='+self.server.app.token
            with urlopen(self.base+path,timeout=5) as response:
                data=response.read()
        metadata_size=struct.unpack('>I',data[:4])[0];offset=4+metadata_size
        self.assertEqual(data[offset:offset+12],header)
        self.assertGreater(struct.unpack('>Q',data[offset+12:offset+20])[0],1000000000000)
        self.assertEqual(data[offset+20:],payload)


class DiagnosticsTest(unittest.TestCase):
    def app(self):
        app=mirror.App('/fake/adb','server');self.addCleanup(app.diagnostics.shutdown.set)
        app.devices=lambda:[dict(serial='device',state='device')]
        return app

    # Match the native launcher so the subprocess spy only observes device work.
    @patch.dict('os.environ', MIRROR_SYSTEM_LANGUAGE='en')
    def test_default_telemetry_and_ownership_do_not_call_adb(self):
        with patch.object(mirror.subprocess,'run') as run:
            app=self.app();diag=app.diagnostics
            self.assertFalse(diag.snapshot()['sync_log'])
            owner=diag.ownership(dict(client_id='client_A1',owner_revision=0,mode='user'))
            self.assertEqual(owner['revision'],1);diag.snapshot();run.assert_not_called()

    def test_takeover_releases_input_and_rejects_old_owner(self):
        app=self.app();diag=app.diagnostics
        diag.ownership(dict(client_id='client_A1',owner_revision=0,mode='user'))
        session=mirror.Session(app,'device');session.control=Mock();app.session=session
        session.key_event(dict(key=23,action='down'));session.touch_event(dict(action=0,x=10,y=20,width=100,height=100))
        with self.assertRaises(PermissionError):diag.ownership(dict(client_id='client_B2',owner_revision=1,mode='test'))
        diag.ownership(dict(client_id='client_B2',owner_revision=1,mode='test',takeover=True))
        self.assertEqual(session.key_state(),[]);self.assertIsNone(session.active_touch)
        self.assertTrue(session.closed);self.assertIsNone(app.session)
        with self.assertRaises(PermissionError):diag.require_owner(dict(client_id='client_A1',owner_revision=1))
        diag.require_owner(dict(client_id='client_B2',owner_revision=2))
        diag.ownership(dict(client_id='client_B2',owner_revision=2,mode='readonly'))
        with self.assertRaises(PermissionError):diag.require_owner(dict(client_id='client_B2',owner_revision=3))

    def test_same_page_role_switch_keeps_video_session(self):
        app=self.app();diag=app.diagnostics
        diag.ownership(dict(client_id='client_A1',owner_revision=0,mode='user'))
        session=mirror.Session(app,'device');session.control=Mock();app.session=session
        result=diag.ownership(dict(client_id='client_A1',owner_revision=1,mode='readonly'))
        self.assertFalse(result['stream_stopped']);self.assertIs(app.session,session);self.assertFalse(session.closed)

    def test_apk_channel_extraction_has_explicit_pull_and_hash(self):
        import zipfile
        diag=self.app().diagnostics
        def adb(serial,*args,**kwargs):
            if args[0]=='pull':
                with zipfile.ZipFile(args[2],'w') as archive:archive.writestr('assets/channel.ini','CHANNEL=80000\n')
                return SimpleNamespace(stdout=b'')
            return SimpleNamespace(stdout=b'package:/data/app/pkg/base.apk\n')
        with patch.object(diag,'inspect',return_value=dict(serial='device',package='com.example.app',channel=None,commit=None)),patch.object(diag,'adb',side_effect=adb) as run:
            result=diag.inspect_apk(dict(serial='device',package='com.example.app'))
            self.assertEqual(result['channel'],'80000');self.assertIsNone(result['commit']);self.assertEqual(len(result['apk_sha256']),64)
            self.assertEqual(run.call_count,2);self.assertEqual(run.call_args.args[1],'pull')

    def test_apk_cache_bound_to_install_and_session(self):
        import zipfile
        app=self.app()
        app.devices=Mock()
        app.session=mirror.Session(app,'device')
        app.session.control=Mock()
        diag=app.diagnostics
        event=dict(serial='device', package='com.example.app')
        updates=['first']
        pulls=[]
        def adb(serial,*args,**kwargs):
            if args[0]=='pull':
                pulls.append(args[1])
                with zipfile.ZipFile(args[2],'w') as archive:
                    archive.writestr('assets/channel.ini','CHANNEL=42')
                return SimpleNamespace(stdout=b'')
            if args[1].startswith('pm path'):
                return SimpleNamespace(stdout=b'package:/data/app/pkg/base.apk')
            return SimpleNamespace(stdout=('codePath=/data/app/pkg\nversionCode=1\nversionName=one\nlastUpdateTime='+updates[0]).encode())
        with patch.object(diag,'adb',side_effect=adb) as run:
            diag.inspect_apk(event)
            self.assertTrue(diag.inspect_apk(event)['cached'])
            self.assertEqual(len(pulls),1)
            run.reset_mock()
            diag.inspect(event)
            run.assert_not_called()
            updates[0]='second'
            diag.inspect_apk(event)
            diag.inspect_apk({**event,'refresh':True})
            app.session=mirror.Session(app,'device')
            app.session.control=Mock()
            diag.inspect_apk(event)
            self.assertEqual(len(pulls),4)
            app.devices.assert_not_called()

    def test_bounded_audit_keeps_identifiers_and_results_without_device_writes(self):
        diag=self.app().diagnostics
        with patch.object(mirror.subprocess,'run') as run:
            for i in range(1502):
                record=diag.begin(dict(client_sent_ms=i),'device','key',dict(key=23));diag.finish(record,'sent','not app acknowledgement')
            rows=diag.snapshot(limit=1500)['operations']
            self.assertEqual(len(rows),1500);self.assertEqual(rows[-1]['sequence'],1502)
            self.assertEqual(rows[-1]['marker'],'off');self.assertEqual(diag.markers.qsize(),0);run.assert_not_called()

    def test_manual_device_info_is_cached_and_unknown_build_fields_stay_unknown(self):
        diag=self.app().diagnostics
        props=b'[ro.product.model]: [Box]\n[ro.build.version.sdk]: [21]\n'
        package=b'codePath=/data/app/app\nversionCode=63 targetSdk=28\nversionName=6.3\nlastUpdateTime=2026-12-03\n'
        with patch.object(diag,'adb',side_effect=[SimpleNamespace(stdout=props),SimpleNamespace(stdout=package)]) as adb:
            result=diag.inspect(dict(serial='device',package='com.example.app'));diag.inspect(dict(serial='device',package='com.example.app'))
            self.assertEqual(adb.call_count,2);self.assertEqual(result['version_name'],'6.3');self.assertEqual(result['sdk'],'21')
            self.assertIsNone(result['commit']);self.assertIsNone(result['channel'])

    def test_dex_uses_named_static_field_not_arbitrary_hash(self):
        import diagnostics as diag
        data=bytearray(198);data[:8]=b'dex\n035\0'
        def put(offset,value):struct.pack_into('<I',data,offset,value)
        for offset,value in ((56,5),(60,112),(64,1),(68,132),(80,2),(84,136),(96,1),(100,152)):put(offset,value)
        put(132,0)
        struct.pack_into('<HHI',data,136,0,0,1)
        struct.pack_into('<HHI',data,144,0,0,2)
        struct.pack_into('<8I',data,152,0,1,0xffffffff,0,0xffffffff,0,184,192)
        data[184:192]=bytes([2,0,0,0,0,25,1,25])
        data[192:197]=bytes([2,23,3,23,4])
        build_time='2026_06_04 09:35:45'
        strings=['Lcom/example/app/BuildConfig;','BUILD_DATETIME','GIT_COMMIT',build_time,'a'*40]
        for index,string in enumerate(strings):
            put(112+index*4,len(data));data.extend(bytes([len(string)])+string.encode()+b'\0')
        self.assertEqual(diag.dex_build_fields(bytes(data),'com.example.app'),dict(commit='a'*40,build_time=build_time))
        self.assertEqual(diag.dex_build_fields(b'a'*40,'com.example.app'),{})
        self.assertEqual(diag.dex_build_time_candidates(bytes(data)),{build_time})
        self.assertEqual(diag.dex_build_time_candidates(b'\x132026_02_30 09:35:45\x00'),set())

if __name__=='__main__': unittest.main()
