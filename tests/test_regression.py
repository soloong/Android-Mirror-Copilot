import unittest
from types import SimpleNamespace

import comparison
import parallel
import regression

PKG = 'org.example.player'


def row(kind, time, **detail):
    return dict(kind=kind, detail=detail, received_ms=time, finished_ms=time+1, status='sent')


class CaseTests(unittest.TestCase):
    def test_pair_inputs_without_text(self):
        point = dict(x=20,y=30,width=100,height=90)
        plan = regression.generate(PKG, [
            row('key',0,key=19,action='down'),row('key',90,key=19,action='up'),
            row('touch',200,**point,action=0),row('touch',240,**point,action=1),
            row('touch',500,**point,action=0),row('touch',680,**dict(point,x=55),action=1),
        ])
        self.assertEqual([s['action'] for s in plan['steps']],['key','tap','swipe'])
        self.assertEqual(plan['steps'][0]['delay_ms'],109)
        self.assertEqual(plan['steps'][2]['duration_ms'],180)

    def test_cancel_rejects_partial_plan(self):
        with self.assertRaises(ValueError):
            regression.generate(PKG,[row('key',0,key=20),row('touch',10,action=0)])

    def test_preflight_all_steps(self):
        for invalid in [dict(action='shell'),dict(action='key',key=True),
                        dict(action='tap',width=20,height=30,x=20,y=20),
                        dict(action='key',key=19,expect={'conditions':[{'shell':'date'}]})]:
            with self.assertRaises(ValueError):
                regression.prepare(dict(package=PKG,steps=[dict(action='key',key=20),invalid]))

    def test_limits_and_consent(self):
        for args in [dict(confirm=False),dict(rounds=True),dict(rounds=1001)]:
            with self.assertRaises(ValueError):
                regression.configure(None,dict(dict(confirm=True,plan=dict(package=PKG,steps=[dict(action='key',key=20)])),**args))

    def test_exclusive_control_and_takeover(self):
        profile = SimpleNamespace(data=dict(regression={},state='running'),event=dict(owner_revision=1))
        app = SimpleNamespace(profile=profile,diagnostics=SimpleNamespace(owner=dict(revision=1)))
        with self.assertRaises(ValueError):
            parallel.allow_input(app)
        app.diagnostics.owner['revision']=2
        parallel.allow_input(app)

    def test_focus_must_match_exact_package(self):
        for name in ['org.example.player2','org.example','']:
            profile = SimpleNamespace(package=PKG,read=lambda _: 'Window{a u0 '+name+'/.Main}')
            with self.assertRaises(ValueError):
                regression.focused(profile)


class CompareTests(unittest.TestCase):
    def setUp(self):
        self.base=dict(package=PKG,case_id='case',state='completed',assertions=1,
                       build=dict(device='Tablet / 31',version_name='1.0',version_code='1'),
                       metrics={'pss_kb':100000,'cpu_pct':50})
    def test_multiple_versions(self):
        bad=dict(self.base,metrics={'pss_kb':115000,'cpu_pct':49})
        fixed=dict(self.base,metrics={'pss_kb':99000,'cpu_pct':51})
        results=comparison.series([self.base,bad,fixed])['comparisons']
        self.assertEqual(results[0]['regressions'],['pss_kb'])
        self.assertEqual(results[1]['verdict'],'within_limits')
        self.assertIn('jank_pct',results[1]['unavailable'])

    def test_missing_values_and_failed_build(self):
        self.assertEqual(comparison.compare(self.base,dict(self.base,metrics={}))['verdict'],'insufficient_data')
        self.assertEqual(comparison.compare(dict(self.base,state='failed'),self.base)['verdict'],'recovered')

    def test_incompatible_baselines(self):
        for fields in (dict(case_id='different'),dict(package='other.app'),dict(metrics={'cpu_pct':float('nan')}),
                       dict(build=dict(self.base['build'],device='Other'))):
            with self.assertRaises(ValueError):
                comparison.compare(self.base,dict(self.base,**fields))

    def test_no_assertions_means_unverified(self):
        data=dict(package=PKG,regression=dict(assertions=0,case_id='case'),samples=[],state='completed')
        comparison.finish(data,None)
        self.assertEqual(data['regression']['verdict'],'unverified')

    def test_weighted_jank_and_minimum_samples(self):
        data=dict(package=PKG,regression=dict(assertions=1,case_id='case'),state='completed',
                  samples=[dict(frame_delta=5,jank_delta=5,threads=20),dict(frame_delta=95,jank_delta=5,threads=50)])
        self.assertEqual(comparison.baseline(data)['metrics'],{'jank_pct':10})
