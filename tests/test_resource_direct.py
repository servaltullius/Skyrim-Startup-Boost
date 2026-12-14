import unittest
from startup.resourcework import direct as run

class CurrentPack(unittest.TestCase):
    def setUp(self):
        self.build = {k:{'trial':{'sha':'build-'+k}} for k in run.CLIENTS}
        self.files = run.expected(self.build, 'confirmed')

    def test_only_validated_clients_and_marker(self):
        self.assertEqual(set(self.files), {*run.CLIENTS, run.FAST})
        self.assertEqual(self.files[run.FAST],'confirmed')
        for variant in ({}, {**self.build,'unknown.dll':{}}, {run.CLIENTS[0]:self.build[run.CLIENTS[0]]}):
            with self.assertRaises(ValueError):
                run.expected(variant,'confirmed')

    def test_both_clients_required_for_each_active_run(self):
        for tag in run.TAGS:
            stamp = dict(tag=tag, mode=2, files=self.files)
            run.validate_choice(stamp,tag,self.files)
            for bad in [dict(stamp,mode=1),dict(stamp,tag='exit'),dict(stamp,files={}),
                        dict(stamp,files={**self.files,run.REVIEW:'audit'}),
                        dict(stamp,files={**self.files,run.CLIENTS[0]:'changed'})]:
                with self.assertRaises(ValueError):
                    run.validate_choice(bad,tag,self.files)

    def test_restore_must_be_empty(self):
        run.validate_choice(dict(tag='exit',mode=0,files={}), 'exit', self.files)
        for tag in ('A1','B8','A2','other'):
            with self.assertRaises(ValueError):
                run.validate_choice(dict(tag=tag,mode=0,files={}),tag,self.files)
        with self.assertRaises(ValueError):
            run.validate_choice(dict(tag='exit',mode=0,files=self.files),'exit',self.files)
