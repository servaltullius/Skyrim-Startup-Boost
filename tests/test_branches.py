import unittest
from startup.branches.verify import values,stats,FIELDS,ORDER

def report(**fields):
    rec=dict(pid=17,mode=1,armed=1,examined=62,odd=12,relative=32,game=23,data=21,queries=7,
             absent=6,changes=1,checked=44)
    rec.update(fields)
    return '[test] STARTUPBRANCH1 '+' '.join(str(rec.get(k,0)) for k in FIELDS)+'\n'


class BranchCounts(unittest.TestCase):
    def test_switch(self):
        self.assertEqual(values(report(),17,1)['fast'],0)
        self.assertEqual(values(report(mode=2,used=22,checked=22),17,2)['fast'],1)
        zero=report(**{k:0 for k in FIELDS[1:]})
        self.assertEqual(values(zero,17,0)['checked'],0)

    def test_bad_reports(self):
        for row in ('',report()+report(),report(armed=0),report(pid=18),report(mode=2),
                    report(used=1),report(failed=1),report(pending=1),report(different=1),
                    report(queries=2),report(checked=43),report(checked=45),report(relative=45),
                    report(odd=23),report(wrongCwd=9),report(changes=-1),report()[:-2]):
            with self.assertRaises(ValueError):values(row,17,1)
        with self.assertRaises(ValueError):values(report(mode=2),17,2)
        with self.assertRaises(ValueError):values(report(mode=0),17,0)

    def test_chronological_pairs(self):
        rows=[dict(branch={'mode':m},seconds=dict(mo_to_ready=t,mo_to_game=5,game_to_input=12,
              input_to_data=17,data_to_menu=16),listeners_ms={}) for m,t in
              zip(ORDER[2:],[52,51,49,51,50,49])]
        self.assertEqual(stats(rows)['mo_to_ready']['pairs'],[-1,-2,-1])
        with self.assertRaises(ValueError):stats(rows[::-1])
