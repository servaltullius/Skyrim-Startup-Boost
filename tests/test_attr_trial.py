import unittest
from pathlib import Path
from unittest.mock import patch

from startup.attributes.capture_attr import measure, replay
from startup.attributes.compare_attr import audits
from startup.suite.compare_trials import load

ROOT = Path(__file__).resolve().parents[1]
BASE = """[I] ActiveStartupSuite v1-2-1-1
[I] SUITE_INIT1 pid=11
[I] SOURCE_DONE disable=0 different=0 digest=9095302068080396876
[I] SUITE_DATA1 pid=11 menu=1 trampoline=120
[I] SUITE_MENU1 pid=11"""
AUDIT = BASE.replace('[I] SUITE_DATA1', '[I] ATTR_START study=17 owner=7 installed=1 audit=1\n[I] SUITE_DATA1').replace(
    '[I] SUITE_MENU1', '''[I] ATTR_DONE active=1 restored=1 calls=2 native=2 skipped=0 file=2 directory=0 success=0 other=0 sync=2 async=0 size=0 unknown=0 checked=1 eligible=1 different=0 changed=0 total_us=25 api_us=17 repeat_us=8 probe_us=6 sample_us=1
[I] ATTR_PATH relative=2 absolute=0 parent=1 ini=2 json=0 nif=0 xml=0 txt=0 misc=0 samples=2
[I] ATTR_STACK seq=1 candidate=0 a=1 b=2 c=3 d=4 e=5 f=6 g=7
[I] ATTR_STACK seq=2 candidate=1 a=1 b=2 c=3 d=4 e=5 f=6 g=8
[I] SUITE_MENU1''')


class AttrTrialTests(unittest.TestCase):
    def test_control(self):
        self.assertNotIn('counts', measure(BASE, 11, 7, 0, 0))
        with self.assertRaises(ValueError):
            measure(AUDIT, 11, 7, 0, 0)

    def test_full_audit(self):
        live = measure(AUDIT, 11, 7, 1, 1)
        self.assertEqual(live['stacks']['sampled_pairs'], 1)
        self.assertEqual(live['counts']['checked'], 1)

    def test_replay_rejects_drift(self):
        with patch('startup.attributes.capture_attr.summarize', return_value={'calls': 2}), \
             patch('startup.attributes.capture_attr.load', return_value={'calls': 1}):
            with self.assertRaises(ValueError):
                replay(Path('B1'))

    def test_no_go_preserves_world_failure(self):
        report = load(ROOT/'verification/suitePhase3/attr.json')
        with patch('startup.attributes.compare_attr.compare', return_value=report):
            result = audits(Path('.local'))
            self.assertFalse(result['all_world_checks_pass'])
            self.assertEqual(result['runs']['Audit']['world']['world_diff'], ['player'])
            self.assertTrue(result['probe_more_expensive_both'])
            self.assertEqual([x['probe_minus_repeat_us'] for x in result['runs'].values()], [40065, 38619])
            result['runs']['Audit']['live']['counts']['different'] = 1
            with self.assertRaises(ValueError):
                audits(Path('.local'))

    def test_reject_bad_window_and_counts(self):
        for old, new in [('owner=7', 'owner=8'), ('restored=1', 'restored=0'), ('installed=1', 'installed=0'),
                         ('trampoline=120', 'trampoline=128'), ('eligible=1', 'eligible=2'), ('seq=2', 'seq=3'),
                         ('total_us=25', 'total_us=18'), ('native=2 skipped=0', 'native=1 skipped=1')]:
            with self.subTest(old=old), self.assertRaises(ValueError):
                measure(AUDIT.replace(old, new), 11, 7, 1, 1)

    def test_caller_pins(self):
        ref = load(ROOT/'verification/suitePhase3/attr-reference.json')
        source = (ROOT/'startup/attributes/AttrTrial.cpp').read_text()
        self.assertIn(ref['entries']['70164']['sha256'], source)
        self.assertIn(ref['caller_sha256'], source)
        self.assertEqual(ref['direct']['70164'], ['0xd0f987', '0xd0fbad', '0xd10087'])
        self.assertEqual(ref['wrapper']['0xd171d8'], 'je 0xd17201')
        self.assertEqual(ref['tables']['LooseFileLocation']['slots'], {'3': 69987, '4': 69988})
        for run in ref['prior'].values():
            self.assertEqual(run['counts']['misses'], 175844)
            self.assertEqual(run['counts']['adjacent'], 87922)
            self.assertEqual(sum(run['listener_windows'].values()), 175844)

    def test_default_build_excludes_trial(self):
        script = (ROOT/'startup/trace/build-msvc.ps1').read_text()
        for token in ('/DSTARTUP_ATTR_TRIAL', 'attributes\\AttrTrial.cpp', '[AttrTrial]'):
            line, = [s for s in script.splitlines() if token in s]
            self.assertTrue(line.strip().startswith('if ($AttrTrial)'))
        for name in ('ActiveStartupSuite.ini', 'Beta1.ini'):
            self.assertNotIn('AttrTrial', (ROOT/'startup/suite'/name).read_text())
