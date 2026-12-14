import unittest
from startup.formpages.verify import counters, FIELDS, CAP, stats


class FormPageReports(unittest.TestCase):
    def report(self,**changes):
        row=dict.fromkeys(FIELDS,0)
        row.update(pid=4,tid=42,cap=CAP,mode=1,reads=50,hits=18,updates=25,replacements=2,
                   pages=2,branches=1,allocated=6144,primes=10,erases=8,removed=3,
                   compared=92,spilled=1)
        row.update(changes)
        return '[I]: StartupFormPages1 data '+' '.join(str(row[k]) for k in FIELDS)+'\n'

    def test_exact_coverage(self):
        r=counters(self.report(),4,1,'data')
        self.assertEqual(r['compared']+r['spilled'],93)
        self.assertEqual(counters(self.report(mode=2,compared=0),4,2,'data')['reads'],50)

    def test_tamper(self):
        for change in [dict(pid=2),dict(mode=2),dict(different=1),dict(compared=91),dict(spilled=2),
                       dict(replacements=26),dict(hits=51),dict(allocated=2048),dict(removed=9),
                       dict(pages=CAP//2048,allocated=CAP+2048),dict(tid=0)]:
            with self.subTest(change=change),self.assertRaises(ValueError):
                counters(self.report(**change),4,1,'data')
        with self.assertRaises(ValueError):
            counters(self.report()*2,4,1,'data')
        with self.assertRaises(ValueError):
            counters(self.report(mode=0),4,0,'data')

    def test_pair_order(self):
        rows=[]
        for i,mode in enumerate((0,2,2,0,0,2)):
            seconds=dict.fromkeys(('mo_to_game','game_to_input','input_to_data','data_to_menu',
                                   'mo_to_ready','dispatch_cpu','dispatch_elapsed'),i+1)
            rows.append(dict(pages=dict(data=dict(mode=mode),to_data=i+1),seconds=seconds))
        self.assertEqual(stats(rows)['input_to_data']['pairs'],[1,-1,1])
        with self.assertRaises(ValueError):
            stats(rows[::-1])
