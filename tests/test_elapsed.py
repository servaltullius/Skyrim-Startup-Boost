import unittest
from startup.stacks.elapsed import segment,STAGES
from copy import deepcopy
from datetime import datetime,timezone


def demo():
    iso=lambda t:datetime.fromtimestamp(t,tz=timezone.utc).isoformat()
    time=dict(zip(('mo','game','input','data','menu','loading_closed'),map(iso,(0,5,12,29,43,44))))
    run=dict(label="B3",timestamps=time,seconds=dict(dispatch_elapsed=15,mo_to_ready=45,mo_to_loading_closed=44))
    event=dict(label="B3",count=2,elapsed=15,rows=[
        dict(utc_ns=28*10**9,observed_ms=2000,min_ms=1998,max_ms=2002),
        dict(utc_ns=30*10**9,observed_ms=13000,min_ms=12998,max_ms=13002)])
    return run,event


class Elapsed(unittest.TestCase):
    def test_disjoint(self):
        run,event=demo()
        r=segment(run,event)
        self.assertEqual([r[k] for k in STAGES],[5,7,16,15,2])
        self.assertEqual(r['outside_launcher_listeners'],25)
        self.assertEqual(r['inside_before_data_marker'],1)

    def test_do_not_mix_or_duplicate(self):
        run,event=demo()
        for key,value in (('label','A2'),('count',1),('elapsed',16)):
            with self.assertRaises(ValueError):segment(run,dict(event,**{key:value}))
        changed=deepcopy(event)
        changed['rows'][0]['utc_ns']+=1000000
        with self.assertRaises(ValueError):segment(run,changed)
        run['seconds']['mo_to_ready']=43
        with self.assertRaises(ValueError):segment(run,event)
