import unittest
from startup.resourcework.guarded import healthy,validate_reader
from startup.resourcework.incident import scope
from startup.kit.resources import extend,CLIENTS,FAST,REVIEW,require
from startup.post.resources import notes


class GuardedLaunch(unittest.TestCase):
    def test_reject_incomplete_events_and_prior_check(self):
        good=dict(incidents=[],sessions=2,processes=4,checked='2026-12-13T23:30:15+09:00')
        then='2026-12-13T23:30:00+09:00'
        healthy(good,2,then)
        for bad in (dict(sessions=3),dict(processes=3),dict(checked=then),
                    dict(incidents=[{'tag':'B2','event':1000}]),dict(incidents=None)):
            with self.assertRaises(ValueError):
                healthy({**good,**bad},2,then)

    def test_only_observation(self):
        normal=[dict(event='init',active=False),dict(event='about'),dict(event='finished',code=0,meta=dict(count=10))]
        validate_reader(normal)
        for bad in (normal[:1],[dict(normal[0],active=True),*normal[1:]],
                    [*normal[:2],dict(event='released'),normal[2]],[*normal[:2],dict(normal[2],code=1)]):
            with self.assertRaises(ValueError):validate_reader(bad)

    def test_unrelated_windows_events_must_be_reported(self):
        normal={'catalog':dict(incidents=[])}
        self.assertEqual(scope(normal),{})
        with self.assertRaises(ValueError):
            scope({'catalog':dict(incidents=[dict(event=1002)])})

    def test_resource_files_are_tested_only(self):
        meta=dict(dependencies={},required={},payload={},blocked=[])
        build={k:dict(original=dict(sha='orig'+k),trial=dict(sha='new'+k)) for k in CLIENTS}
        extra={FAST:'marker',**{n:'new'+n for n in CLIENTS}}
        extend(meta,extra,build)
        self.assertEqual(meta['blocked'],[REVIEW])
        self.assertEqual(meta['dependencies'],{n:'orig'+n for n in CLIENTS})
        self.assertEqual(meta['payload'],{n:dict(sha=v,layer='tested') for n,v in extra.items()})
        with self.assertRaises((RuntimeError,ValueError)):
            extend(meta,extra,build)

    def test_post_carries_warning_and_checks_pairs(self):
        event=dict(baseline_mean=2.,optimized_mean=1.,mean_change=-1.,pairs=[-.8,-1.,-1.2])
        logs=dict(mo_to_ready=event,both=event)
        s=''.join(notes(logs))
        self.assertIn('힙 손상',s)
        self.assertIn('Photo Mode',s)
        with self.assertRaises((RuntimeError,ValueError)):
            notes(dict(logs,both=dict(event,pairs=[-1.,.01,-1.])))
