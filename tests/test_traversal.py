import unittest
from startup.traversal.analyze import KEYS, costs
from startup.traversal.compare import FIELDS, index
from startup.traversal.verify import watcher, pair_summary


class TestStartupTraversal(unittest.TestCase):
    def sample(self, **changes):
        values=dict.fromkeys(KEYS,'0,0,0')
        values.update(listing='2,45,27',folder_snapshot='2,0,0',ready_stat='2,0,0',
                      bad_stat='1,0,0',read_record='1,0,0')
        values.update(changes)
        return 'STARTUPCOST1 5 1 100 '+' '.join(values.values())

    def test_groups(self):
        self.assertEqual(costs(self.sample(),5,1)['counters']['listing']['n'],2)
        for args in (dict(listing='2,101,23'),dict(listing='2,5,7'),dict(ready_stat='0,0,0'),
                     dict(bad_stat='0,0,0'),dict(read_record='5,0,0')):
            with self.assertRaises(ValueError):
                costs(self.sample(**args),5,1)

    def test_lifecycle(self):
        with self.assertRaises(ValueError):
            costs(self.sample(),5,2)
        with self.assertRaises(ValueError):
            costs(self.sample()+'\n'+self.sample(),5,1)
        with self.assertRaises(ValueError):
            costs(self.sample()[:-6],5,1)

    def test_dirty(self):
        s='STARTUPROOT1 5 1 1 0 280 8 3 3 2 43 40 0 11'
        self.assertEqual(len(index(s,5,1)),len(FIELDS))
        for bad in [s.replace('8 3','7 3'),s.replace('43 40','8 40'),s.replace('5 1','6 1')]:
            with self.assertRaises(ValueError):
                index(bad,5,1)

    def test_watch(self):
        s='STARTUPWATCH1 5 1 8 5 1 0'
        self.assertEqual(watcher(s,5,1,True)['hits'],5)
        for v in (s.replace('8 5','2 5'),s.replace('5 1 0','5 3 0'),s+'\n'+s):
            with self.assertRaises(ValueError):
                watcher(v,5,1,True)
        with self.assertRaises(ValueError):
            watcher(s,5,1,False)

    def test_pairs(self):
        keys='mo_to_game game_to_input postpost_to_d3d listing input_to_data data_to_menu mo_to_menu mo_to_ready'
        rows=[dict(seconds=dict.fromkeys(keys.split(),x)) for x in (5,3,4,2)]
        r=pair_summary(rows)['mo_to_ready']
        self.assertEqual(r['pairs'],[2,-2])
        self.assertEqual(r['saved'],0)
        with self.assertRaises(ValueError):
            pair_summary(rows[:3])
