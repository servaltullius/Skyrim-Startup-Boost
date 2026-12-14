import unittest
from copy import deepcopy

from startup.kit.early_views import FLAGS, PIN, VFS, upgrade, replace_once, repin, digest


def fixture():
    return dict(payload={VFS:dict(sha='old',layer='vfs'),
                         'SkyrimStartupBulk.fast':dict(sha='marker',layer='core'),
                         'other':dict(sha='same',layer='tested')},blocked=['conflict'])


class EarlyKitTest(unittest.TestCase):
    def setUp(self):
        self.base=fixture()
        self.run={VFS:PIN.upper(),FLAGS[1]:'marker','other':'same','SkyrimStartupBulk.fast':'marker'}

    def test_only_tested_marker_and_vfs(self):
        upgrade(self.base,self.run)
        self.assertEqual({k:v['sha'] for k,v in self.base['payload'].items()},self.run)
        self.assertEqual(self.base['payload'][FLAGS[1]]['layer'],'tested')
        self.assertEqual(set(self.base['blocked']),{FLAGS[0],'conflict'})
        self.assertEqual(self.base['payload']['SkyrimStartupBulk.fast']['layer'],'core')
        with self.assertRaises(ValueError):upgrade(self.base,self.run)

    def test_other_files_fail_closed(self):
        for name in (VFS,'other',FLAGS[1],'unexpected'):
            old=deepcopy(self.base)
            with self.assertRaises(ValueError):upgrade(self.base,{**self.run,name:'different'})
            self.assertEqual(old,self.base)
        with self.assertRaises(ValueError):upgrade(self.base,{k:v for k,v in self.run.items() if k!='other'})

    def test_reject_competing_modes(self):
        for flag in FLAGS:
            src=fixture()
            src['blocked'].append(flag)
            with self.assertRaises(ValueError):upgrade(src,self.run)
            src=fixture()
            src['payload'][flag]=dict(sha='same',layer='core')
            with self.assertRaises(ValueError):upgrade(src,self.run)

    def test_manifest_once(self):
        files={'a.py':f"PIN='{digest(b'first')}'".encode(),'m':b'first'}
        repin(files,'a.py','m',b'second')
        self.assertIn(digest(b'second').encode(),files['a.py'])
        for v in (b'',b'xx'):
            with self.assertRaises(ValueError):replace_once(v,b'x',b'y')
