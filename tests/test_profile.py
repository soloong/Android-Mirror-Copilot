import json
import unittest
from unittest.mock import Mock, patch

import agent_access
import mirror_mcp
import profile_report
import runtime_metrics
import runtime_profile
import server

PKG = 'org.demo.app'
RAW = """__mc_pid__
73
__mc_process__
VmRSS: 512 kB
Threads: 3
__mc_states__
TID S
73 R
75 S
76 S
__mc_ticks__
73 (a b) S 1 2 3 4 5 6 7 8 9 10 80 20 0 0 0 0 0 0 580
100
800.00
__mc_memory__
 TOTAL PSS: 412
__mc_cpu__
 9.8% 73/org.demo.app: ...
__mc_activity__
 ActivityRecord{a u0 org.demo.app/.Home t13}
__mc_window__
 mCurrentFocus=Window{a u0 org.demo.app/.Home}
__mc_services__
 * ServiceRecord{a u0 org.demo.app/.Local}
__mc_events__
100.2  12  34 I am_anr: [0,73,org.demo.app,SECRET]
100.4  12  34 I am_crash: [0,10,org.demo.app.other,SECRET]
__mc_gfx__
Stats since: 43ns
Total frames rendered: 100
Janky frames: 10 (10%)
Flags,IntendedVsync,FrameCompleted,
0,10,12000010,
0,123,
__mc_end__
73
"""


class MetricTests(unittest.TestCase):
    def test_snapshot(self):
        row = runtime_metrics.parse(RAW, PKG)
        self.assertEqual(row['pss_kb'], 412)
        self.assertEqual(row['recent_p95_ms'], 12)
        self.assertEqual(row['thread_states'], {'S':2, 'R':1})
        self.assertEqual(row['services'], ['.Local'])
        self.assertEqual(row['recent_events'], [dict(device_epoch='100.2',event='am_anr')])
        self.assertNotIn('SECRET', json.dumps(row))
        self.assertNotIn('fps', row)

    def test_counter_deltas_and_resets(self):
        before = runtime_metrics.parse(RAW, PKG)
        after = RAW.replace('rendered: 100','rendered: 140').replace('frames: 10 (','frames: 12 (')
        after = after.replace('800.00','801.00').replace('80 20','110 20')
        with patch('runtime_metrics.time.time', return_value=(before['at_ms']+1000)/1000):
            row = runtime_metrics.parse(after, PKG, before)
            self.assertEqual(row['fps'],40)
            self.assertEqual(row['jank_pct'],5)
            self.assertEqual(row['cpu_pct'],30)
            self.assertIsNone(runtime_metrics.parse(RAW, PKG, before)['jank_pct'])
            for changed in (after.replace('43ns','9ns'),after.replace('73','77'),after.replace('140','20')):
                self.assertNotIn('fps', runtime_metrics.parse(changed, PKG, before))

    def test_invalid_snapshot(self):
        with self.assertRaises(ValueError):
            runtime_metrics.parse('', PKG)
        changed = runtime_metrics.parse(RAW[:-3]+'75\n',PKG)
        self.assertTrue(changed['changed_during_sample'])
        self.assertNotIn('pss_kb',changed)

    def test_html_is_inert(self):
        report = dict(package=PKG, state='completed', incidents=[], samples=[], summary={}, error='<script>bad()</script>')
        self.assertNotIn('<script>',profile_report.render(report))


class ProfileGuardTests(unittest.TestCase):
    def setUp(self):
        self.app = server.App('unused','unused')
        self.addCleanup(self.app.diagnostics.shutdown.set)
        self.app.session = server.Session(self.app,'lab')
        self.app.session.control = Mock()
        self.app.diagnostics.ownership(dict(mode='test', client_id='test_client', owner_revision=0))
        self.event = dict(client_id='test_client', owner_revision=1, serial='lab',session=self.app.session.id)
        self.grant = dict(self.event,capability='shell',enabled=True)

    def test_all_routes_guarded(self):
        for name in mirror_mcp.PROFILE_NAMES:
            self.assertNotIn(name,agent_access.SCHEMAS)
            self.assertIn(name,mirror_mcp.WRITES)
            with self.assertRaises(PermissionError):
                mirror_mcp.call_tool(self.app,name,{'package':PKG})

    def test_grant_session_and_window(self):
        self.app.grants.update(self.grant)
        job = runtime_profile.Profile(self.app,self.event,PKG)
        job.check()
        self.app.grants.update(dict(self.grant,enabled=False))
        with self.assertRaises(PermissionError):
            job.check()
        self.app.grants.update(self.grant)
        with self.assertRaises(PermissionError):
            job.check()
        with self.assertRaises(ValueError):
            mirror_mcp.call_tool(self.app,'mirror_profile_report',dict(run_id=job.id))

    def test_reject_input_before_adb(self):
        self.app.grants.update(self.grant)
        for extra in [dict(package='a.b;id'),dict(interval_s=False),dict(seconds=121),
                      dict(trace_seconds=5),dict(trace_seconds=16,archive=True),dict(archive=1)]:
            with self.assertRaises(ValueError):
                mirror_mcp.call_tool(self.app,'mirror_profile_start',dict({'package':PKG},**extra))

    def test_deduplicate_anr(self):
        job = runtime_profile.Profile(self.app,self.event,PKG)
        seen = set()
        for text in (RAW,RAW,RAW.replace('100.2','105.1')):
            job.record(runtime_metrics.parse(text,PKG),seen)
        self.assertEqual(len(job.data['incidents']),1)
        self.assertEqual(job.data['incidents'][0]['sample'],3)
