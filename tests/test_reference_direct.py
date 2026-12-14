"""Preserve the original benchmark boundaries when adding diagnostics."""
from datetime import datetime,timedelta,timezone
from unittest import TestCase

from startup.reference.verify_direct import compare,TAGS,validate_times,METRICS


def trials():
    t=datetime(2026,12,1,0,0,tzinfo=timezone.utc)
    sequence=['A1',*TAGS,'A2']
    for tag,n in zip(sequence,(101,75,65,61,62,60,10,200,103),strict=True):
        sec={k:float(n) for k in METRICS}
        sec.update(mo_to_game=1.,game_to_input=1.,input_to_data=2.,data_to_menu=n-4.)
        yield dict(label=tag,seconds=sec,menu=dict(main=True,controls=True,message_box=False),
                   timestamps=dict(mo=t.isoformat(),loading_closed=(t+timedelta(seconds=n)).isoformat()))
        t+=timedelta(seconds=n+5)


class ReferenceChecks(TestCase):
    def test_control_and_repeats_only(self):
        rows=list(trials())
        validate_times(rows)
        groups,change=compare(rows)
        self.assertEqual(groups['warm']['mo_to_ready']['mean'],61)
        self.assertEqual(groups['diagnostic']['mo_to_ready']['mean'],105)
        self.assertEqual(groups['stock']['mo_to_ready']['mean'],102)
        self.assertEqual(change['mo_to_ready']['seconds'],41)
        self.assertAlmostEqual(change['mo_to_ready']['percent'],100*41/102)
        for i in range(len(rows)):
            with self.assertRaises(ValueError):compare(rows[:i]+rows[i+1:])
        rows[3],rows[6]=rows[6],rows[3]
        with self.assertRaises(ValueError):compare(rows)

    def test_interaction_and_time(self):
        a=list(trials())
        a[2]['menu']['controls']=False
        with self.assertRaises(ValueError):validate_times(a)
        a=list(trials())
        a[-1]['timestamps']['mo']=a[0]['timestamps']['mo']
        with self.assertRaises(ValueError):validate_times(a)
        a=list(trials())
        a[1]['seconds']['mo_to_ready']-=1.
        with self.assertRaises(ValueError):validate_times(a)
