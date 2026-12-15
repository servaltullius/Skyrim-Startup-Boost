import unittest

from startup.oar.capture_oarfcl import engine_settings, measure
from startup.engine.compare_trial import ORDER, check_population, summarize
from test_combo_trial import suite


def ini(loc=1, master=1, verify=1):
    return (f'base\n[FclCompletion]\nEnabled=1\nAudit=0\n[OarBatch]\nEnabled=1\nAudit=0\n'
            f'VerifyEnd={verify}\n[KidTrial]\nEnabled=1\nAudit=0\n'
            f'[GlobalLocations]\nEnabled={loc}\nAudit={verify}\n[MasterSize]\nEnabled={master}\nAudit=0').encode()


def trial(loc=1, master=1, verify=1):
    text = suite(1, verify).replace('1-2-1-4', '1-2-1-5').replace('modules=18', f'modules={18+loc+master}')
    if master:
        text += 'MASTER_START installed=1\nMASTER_DONE calls=100 skipped=100 other=0 disable=0\n'
    if loc:
        text += (f'LOCATION_START installed=1 audit={verify}\nLOCATION_DONE loops=12 empty=2 single=5 '
                 f'multi=5 peak=2 visits=15 misses={5+5*verify} nodes=2 objects=2 prefixes=1 pairs=5 same_loop=5 '
                 'same_node=0 adjacent=5 same_object=0 same_pointer=5 same_text=5 different=0 invalid=0 disable=0 '
                 f'eligible=5 checked={5*verify} skipped={5-5*verify} native={10+5*verify} restored=1\n')
    return text


class EngineTrial(unittest.TestCase):
    def test_directory_is_not_a_missing_file(self):
        audit = dict(checked=5,eligible=5,directories=4,misses=10,skipped=0,single=1,native=15)
        fast = dict(audit,checked=0,misses=5,skipped=5,native=10)
        check_population(audit, audit)
        check_population(audit, fast)
        for changed in (dict(directories=0),dict(native=9),dict(misses=6),dict(skipped=4)):
            with self.subTest(changed=changed), self.assertRaises(ValueError):
                check_population(audit,dict(fast,**changed))

    def test_three_pairs_exclude_probe_and_verify(self):
        rows = {key:dict(start=f'2026-12-15T10:0{i}:00',end=f'2026-12-15T10:0{i}:10',
                         ini=key[0],dll='probe' if i==0 else 'final',snapshot=1,caches={},duration=n)
                for i,(key,n) in enumerate(zip(ORDER,[200,300,10,8,9,13,11,11],strict=True))}
        abba, all_pairs = summarize(rows,('duration',))
        self.assertEqual(abba['duration']['delta'],-3)
        self.assertEqual(all_pairs['duration']['delta'],-2)
        self.assertEqual(all_pairs['duration']['deltas'],[-2,-4,0])
        for key in ('dll','ini','caches','snapshot'):
            with self.subTest(key=key), self.assertRaises(ValueError):
                summarize(dict(rows,B3=dict(rows['B3'],**{key:'other'})),('duration',))

    def test_modes(self):
        for flags, mode in [((0,0,0),'control'), ((0,1,0),'fast'), ((1,0,0),'fast'), ((1,1,0),'fast'), ((1,1,1),'verify')]:
            self.assertEqual(measure(trial(*flags),1,*engine_settings(ini(*flags),b'base'))['mode'],mode)

    def test_legacy_alias_and_current_pairs(self):
        old = trial()
        new = old.replace(' same_loop=5', '')
        self.assertEqual(measure(old,1,1,0,1,(1,1))['locations']['same_loop'],5)
        self.assertNotIn('same_loop', measure(new,1,1,0,1,(1,1))['locations'])
        with self.assertRaises(ValueError):
            measure(new.replace('pairs=5','pairs=4'),1,1,0,1,(1,1))

    def test_combo_required(self):
        for bad in (ini().replace(b'Enabled=1',b'Enabled=0',3), ini(loc=0), ini(master=0),
                    ini().replace(b'Audit=1',b'Audit=0')):
            with self.assertRaises(ValueError):
                engine_settings(bad,b'base')

    def test_no_hooks_in_control(self):
        for tag in ('LOCATION_START', 'MASTER_START'):
            with self.assertRaises(ValueError):
                measure(trial(0,0,0)+tag+' installed=1\n',1,1,0,0,(0,0))

    def test_reject_incomplete_hook(self):
        for a,b in [('installed=1','installed=0'), ('skipped=100 ','skipped=99 '), ('other=0','other=1'),
                    ('loops=12','loops=13'), ('nodes=2','nodes=0'), ('modules=20','modules=19'),
                    ('same_loop=5','same_loop=4'), ('restored=1','restored=0'), ('eligible=5','eligible=6')]:
            with self.subTest(a=a), self.assertRaises(ValueError):
                measure(trial().replace(a,b),1,1,0,1,(1,1))
