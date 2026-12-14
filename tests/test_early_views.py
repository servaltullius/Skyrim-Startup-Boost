import unittest
from startup.earlyviews.verify import parse,PLAN,TAGS,effect,STAGES
from startup.earlyviews.render import PIN,script


def example(mode):
    end=f"STARTUPEARLYEND1 9 {mode} "
    if mode==0:return end+'0 '*14
    rows=[f'STARTUPEARLY1 9 {mode} {n} '+'0 '*11 for n in range(4)]
    checks='130 0 144 0 0' if mode==1 else '2 0 144 128 139'
    rows[1]=f'STARTUPEARLY1 9 {mode} 1 145 134 130 {checks} 4 59 30'
    return '\n'.join([*rows,end+'1 0 1150 146 292 2028 0 0 2500 43000 1 5 0 0'])


class EarlyViews(unittest.TestCase):
    def test_selection(self):
        self.assertEqual(parse(example(0),9,0),dict(mode=0))
        self.assertEqual(parse(example(1),9,1)['totals']['checked'],130)
        self.assertEqual(parse(example(2),9,2)['totals']['used'],128)
        self.assertEqual(script(None).count(PIN.encode()),1)

    def test_mixed(self):
        for i in range(3):
            raw=example(i)
            for x in [raw+'\n'+raw,raw.replace('9 ','8 '),raw.replace(f'9 {i} ',f'9 {3-i} ')]:
                with self.subTest(mode=i),self.assertRaises(ValueError):parse(x,9,i)

    def test_missed_comparison(self):
        raw=example(2)
        for x in (raw.replace('2 0 144','2 1 144'),raw.replace('2 0 144 128','1 0 144 129'),
                  raw.replace('5 0 0','5 2 0'),raw.replace('1 0 1150','0 0 1150'),raw.split('\n',1)[1]):
            with self.subTest(case=x),self.assertRaises(ValueError):parse(x,9,2)

    def test_deny_fast_in_audit(self):
        raw=example(1).replace('130 0 144 0 0','129 0 144 1 1')
        with self.assertRaises(ValueError):parse(raw,9,1)

    def test_crossover(self):
        rows=[]
        for tag,mode in zip(TAGS[2:],PLAN[2:]):
            v=10-mode
            rows.append(dict(label=tag,early=dict(mode=mode),
                             intervals=dict.fromkeys([*STAGES,'ready'],v),
                             seconds=dict.fromkeys(('game_to_skse_fcl','skse_fcl_to_postpost',
                                                    'postpost_to_input','dispatch_cpu'),v)))
        self.assertEqual(effect(rows)['ready']['paired_delta'],[-2]*3)
        with self.assertRaises(ValueError):effect(rows[::-1])
        with self.assertRaises(ValueError):effect(rows[:-1])
