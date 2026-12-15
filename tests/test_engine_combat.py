from collections import Counter
from pathlib import Path
import unittest
from unittest.mock import patch

from startup.engine import compare_combat
from startup.engine.combat import fingerprints, nearby
from startup.engine.compare_combat import ARMS, ORDER, summarize, timeline
from startup.oar.capture_oarfcl import components


class CombatComparison(unittest.TestCase):
    def test_reject_outdoor_world_diff(self):
        reference = dict(mode='control', evidence={})
        row = dict(world=dict(world_diff=['inventory']))
        with patch.object(compare_combat, 'replay', return_value=reference), \
             patch.object(compare_combat, 'engine_run', return_value=row), \
             self.assertRaisesRegex(ValueError, 'Outdoor world drift in A1.*inventory'):
            compare_combat.compare(Path('trial'))

    def test_indoor_project_count_does_not_relax_outdoor_timers(self):
        indoor = '  Adding mods: 10ms\n  Total: 11ms\n' + (
            '  Updating animations in submods: 1ms\n  Total: 2ms\n' * 7)
        self.assertEqual(len(components(indoor, 7)['submod_ms']),7)
        with self.assertRaises(ValueError):
            components(indoor)
        with self.assertRaises(ValueError):
            components(indoor.replace('  Total: 2ms','',1), 7)

    def test_combat_between_checkpoints(self):
        rows = [dict(second=i, elapsed_s=i+.05, combat=3 <= i < 8, health=280, magicka=100,
                     cell=1, hostile=[], actors=5, frame=30*i) for i in range(36)]
        world = dict(frames=1050, actor_in_combat=False,
                     initial_values=dict(health=dict(current=280), magicka=dict(current=100)))
        report = timeline(rows, world)
        self.assertFalse(any(s['combat'] for s in report['checkpoints']))
        self.assertEqual(report['combat_samples'],5)
        self.assertEqual([s['second'] for s in report['transitions']],[3,8])
        nearby_enemy = dict(ref='0xFF000917',distance=6500)
        rows[2]['hostile'] = [nearby_enemy]
        rows[3]['hostile'] = [dict(nearby_enemy,target='0x00000014',distance=4500)]
        attacker = timeline(rows,world)['attackers']['0xFF000917']
        self.assertEqual((attacker['first_seen'],attacker['first_targeting'],attacker['first_distance']),
                         (2.05,3.05,6500))
        for change in (dict(combat=None), dict(frame=0), dict(elapsed_s=4.1), dict(cell=2)):
            with self.subTest(change=change), self.assertRaises(ValueError):
                timeline(rows[:3]+[dict(rows[3],**change)]+rows[4:],world)
        with self.assertRaises(ValueError):
            timeline(rows[1:],world)

    def test_hostile_actors_only(self):
        actor = dict(hostileToPlayer=True,alive=True,loaded3D=False,attackState=0)
        ref = dict(formId='0x15',base=dict(formId='0x16'),actor=actor,position=[0,3,4])
        refs = dict(count=4,truncated=False,refs=[dict(formId='0x14'), ref,
                    dict(ref,actor=dict(actor,alive=False)),dict(ref,actor=dict(actor,hostileToPlayer=False))])
        scene = dict(position=[0,0,0])
        self.assertEqual(nearby(scene,refs),[dict(ref='0x15',base='0x16',distance=5,loaded=False,attack=0)])
        with self.assertRaises(ValueError):
            nearby(scene,dict(refs,truncated=True))
        del actor['hostileToPlayer']
        with self.assertRaises(ValueError):
            nearby(scene,refs)

    def test_hash_includes_duplicates(self):
        def fingerprint(values):
            return fingerprints(dict(quests=Counter(values)))
        self.assertEqual(fingerprint('aba'),fingerprint('baa'))
        self.assertNotEqual(fingerprint('aba'),fingerprint('abb'))

    def test_counterbalanced_outdoor_pairs_only(self):
        rows = {key:dict(start=f'2026-12-16T01:0{i}:00', end=f'2026-12-16T01:0{i}:30',
                         dll='x',snapshot=1,caches={},ini=key[0],live=dict.fromkeys(ARMS[key[0]]),t=t)
                for i,(key,t) in enumerate(zip(ORDER,[78,77,76,75,74,77,76,79,200,300],strict=True))}
        result = summarize(rows,('t',))
        self.assertEqual(result['M']['t'],dict(mean=76.5, saved=2, paired_savings=[1,3]))
        self.assertEqual(result['B']['t']['saved'],4)
        for k,v in [('live',{'locations':1}), ('ini','B'), ('dll','y'), ('snapshot',0), ('caches',1)]:
            with self.subTest(k=k), self.assertRaises(ValueError):
                summarize(dict(rows,M1=dict(rows['M1'],**{k:v})),('t',))
