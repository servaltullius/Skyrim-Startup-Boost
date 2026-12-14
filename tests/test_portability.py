import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from startup.kit.portability import assess, package, PACKAGES, rules
from startup.kit.manage import providers, sha


class Portability(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.specs={key:package(source) for key,source in PACKAGES.items()}

    def test_known_packages(self):
        shared,full=self.specs.values()
        self.assertFalse(shared['dependencies'])
        self.assertEqual(len(full['dependencies']),16)
        self.assertEqual(len(set(full['payload']) & set(full['dependencies'])),10)
        self.assertEqual(shared['loader'],full['loader'])
        required=rules(shared)[0]
        self.assertTrue(assess(shared,required,shared['loader'],set())['passed'])
        self.assertFalse(assess(full,required,full['loader'],set())['passed'])

    def test_eligible_profile_conflict_and_changed_file(self):
        full=self.specs['full']
        deps,blocked=rules(full)
        loader=full['loader']
        before=json.dumps(full)
        self.assertTrue(assess(full,deps,loader,[])['passed'])
        modified=deps|{'PGLite.dll':'unverified'}
        self.assertEqual(assess(full,modified,loader,[])['different'],['PGLite.dll'])
        self.assertFalse(assess(full,deps,loader,['PGLite.dll'])['passed'])
        self.assertFalse(assess(full,deps,{},[])['passed'])
        self.assertFalse(assess(full,deps|{next(iter(blocked)):'x'},loader,[])['passed'])
        self.assertEqual(before,json.dumps(full))

    def test_priority_is_taken_from_the_chosen_profile(self):
        with TemporaryDirectory() as tmp:
            root=Path(tmp).resolve()
            listings=root/'profiles'
            for name in ('첫 목록','other'):
                (listings/name).mkdir(parents=True)
            for mod in ('renamed','b'):
                folder=root/'mods'/mod/'SKSE/Plugins'
                folder.mkdir(parents=True)
                (folder/'test.DLL').write_bytes(mod.encode())
            (listings/'첫 목록'/'modlist.txt').write_text('+renamed\n+b\n',encoding='utf-8-sig')
            (listings/'other'/'modlist.txt').write_text('-renamed\n+b\n',encoding='utf8')
            win=lambda p:providers(root,p,{'Test.dll'})['Test.dll'].read_bytes()
            self.assertEqual(win('첫 목록'),b'renamed')
            self.assertEqual(win('other'),b'b')
            over=root/'overwrite/SKSE/Plugins'
            over.mkdir(parents=True)
            (over/'TEST.dll').write_bytes(b'over')
            self.assertEqual(win('첫 목록'),b'over')
            self.assertEqual(win('other'),b'over')
