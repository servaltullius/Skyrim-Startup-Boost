"""Guard version checks and the separation between the two measured configurations."""
from copy import deepcopy
import json
import unittest
from startup.commonpack.clients import GROUPS,ORIGINALS,selection
from startup.commonpack.verify import selected
from startup.kit.clients import contents,manifest
from startup.kit.manage import digest,VFS
from startup.kit.portability import assess,package,rules


class Clients(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.plan,_=selection()
        cls.common=package('commonLayer')
        cls.full=package('earlyViews')
        cls.files=contents()
        cls.meta=json.loads(cls.files['manifest.json'])

    def test_exact_files(self):
        expected={k for values in GROUPS.values() for k in values}
        self.assertEqual(set(self.plan['extra']),expected)
        self.assertEqual(len(expected),8)
        self.assertEqual({k:v['sha'] for k,v in self.common['payload'].items()},
                         self.plan['core']|self.plan['vfs'])
        names=set(self.meta['payload'])
        self.assertEqual(names,set(self.common['payload'])|expected)
        self.assertEqual(names & set(ORIGINALS.values()),{'po3_KeywordItemDistributor.dll','OpenAnimationReplacer.dll'})
        for name,row in self.meta['payload'].items():
            self.assertEqual(row['sha'],digest(self.files['payload/'+name]))
            self.assertEqual(row['layer'],'vfs' if name in VFS else 'clients' if name in expected else 'core')
        self.assertNotIn('payload/SkyPatcher.dll',self.files)
        self.assertNotIn('payload/PGLite.dll',self.files)

    def test_permissions(self):
        deps,blocked=rules(self.meta)
        self.assertEqual(set(deps),set(ORIGINALS.values())|set(self.common['required']))
        def check(files):
            return assess(self.meta,files,self.meta['loader'],set())['passed']
        self.assertTrue(check(deps))
        self.assertTrue(check(deps|{'PGLite.dll':'another version'}))
        for k in ORIGINALS.values():
            self.assertFalse(check({x:v for x,v in deps.items() if x!=k}))
            self.assertFalse(check(deps|{k:'wrong version'}))
        for k in set(self.plan['extra'])-set(deps):
            self.assertIn(k,blocked)
            self.assertFalse(check(deps|{k:'unrelated file'}))
        self.assertFalse(assess(self.meta,deps,self.meta['loader'],{'OpenAnimationReplacer.dll'})['passed'])

    def test_select(self):
        plan=self.plan
        for k,on in enumerate(plan['extended'],start=1):
            base=plan['core']|plan['vfs']
            proof=dict(label=f'B{k}',files=(base|plan['extra']) if on else base,
                       extended=on,originalExclusions=True)
            self.assertIs(selected(plan,proof['label'],proof),on)
            proof['files']['other-client.dll']='extra'
            with self.assertRaises((ValueError,RuntimeError,AssertionError)):selected(plan,proof['label'],proof)

    def test_require_post_load_marker_only_when_loading(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from unittest.mock import patch
        from startup.commonpack.verify import consumer_activity
        with TemporaryDirectory() as folder:
            p=Path(folder)
            (p/'arrival.json').write_text('{"pid":480,"tid":621}')
            (p/'OpenAnimationReplacer.log').write_text('OAR')
            (p/'po3_KeywordItemDistributor.log').write_text(
                '[I] OrderK1 480 1 0 40 2 2 2345 9 12 1 0 9 2\n'
                '[I] Startup Test records=4 audit=false mismatches=0\n')
            path=p/'SkyrimStartupForms.log'
            raw=('[I] SkyrimStartupForms v0-1-2-0\n[I] FORM1 480 false 26\n'
                 '[I] STARTUPLINK1 480 true 0\n'
                 '[I] FORMEND1 400 2 390 16 374 10 0 0 0 0 false 621 14123\n')
            with patch('ahead.verify.classify',return_value={'used':11}), \
                 patch('ties.verify.ties',return_value={'cumulative':{'fast':1}}):
                for mode in (False,True):
                    path.write_text(raw+('FORMSAVE1 false 374\n' if mode else ''))
                    self.assertEqual(consumer_activity(p,480,True,save=mode)['forms']['fast'],374)
                    with self.assertRaises(ValueError):consumer_activity(p,480,True,save=not mode)
                path.write_text(raw+'FORMSAVE1 true 374\n')
                with self.assertRaises(ValueError):consumer_activity(p,480,True,save=True)

    def test_manifest_and_cli(self):
        m=self.files['manage.py'].decode()
        self.assertIn("PIN='"+digest(self.files['manifest.json'])+"'",m)
        self.assertIn("MODES=('clients','core','vfs')",m)
        for name in ('검사.cmd','적용.cmd'):
            cli=self.files[name].decode()
            self.assertEqual(cli.count('--mode clients'),2)
            for flag in ('--photos','--wait','--mode shared'):self.assertNotIn(flag,cli)
        changed=deepcopy(self.plan)
        changed['extra']['OpenAnimationReplacer.dll']='0'*64
        with self.assertRaises(ValueError):manifest(self.common,self.full,changed)
        with self.assertRaises(ValueError):manifest(self.common,self.full|{'runtime':'other'},self.plan)

if __name__=='__main__':unittest.main()
