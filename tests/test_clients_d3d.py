"""Guard the 32-file common + 3-framework + StartupD3DCache package contract."""
import json
import unittest
from startup.commonpack.clients import GROUPS,ORIGINALS
from startup.kit.clients_d3d import (D3D_NAME,D3D_SHA,DIRECT,MINHOOK_LICENSE_KEY,MINHOOK_LICENSE_SHA,
                                     SHADER_SOURCES,contents,extend_manifest)
from startup.kit.manage import digest,VFS
from startup.kit.portability import assess,package,rules


class ClientsWithD3DCache(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.files=contents()
        cls.meta=json.loads(cls.files['manifest.json'])

    def test_exact_32_files_and_layers(self):
        client_names={k for values in GROUPS.values() for k in values}
        self.assertEqual(len(self.meta['payload']),32)
        self.assertIn(D3D_NAME,self.meta['payload'])
        self.assertEqual(self.meta['payload'][D3D_NAME],{'layer':'core','sha':D3D_SHA})
        counts={'vfs':0,'core':0,'clients':0}
        for name,row in self.meta['payload'].items():
            self.assertEqual(row['sha'],digest(self.files['payload/'+name]))
            expected='vfs' if name in VFS else 'clients' if name in client_names else 'core'
            self.assertEqual(row['layer'],expected)
            counts[row['layer']]+=1
        self.assertEqual(counts,{'vfs':4,'core':20,'clients':8})
        self.assertEqual(digest(self.files[MINHOOK_LICENSE_KEY]),MINHOOK_LICENSE_SHA)
        for src in SHADER_SOURCES:
            self.assertIn('source/shaders/'+src,self.files)

    def test_permissions_and_conflicts(self):
        deps,blocked=rules(self.meta)
        self.assertEqual(set(self.meta['dependencies']),set(ORIGINALS.values()))
        self.assertNotIn(D3D_NAME,deps)
        self.assertIn(D3D_NAME,blocked)
        self.assertNotIn(D3D_NAME,self.meta['blocked'])
        self.assertTrue(assess(self.meta,deps,self.meta['loader'],set())['passed'])
        # Preexisting StartupD3DCache.dll in another mod must conflict because it is in payload.
        self.assertFalse(assess(self.meta,deps|{D3D_NAME:'conflict'},self.meta['loader'],set())['passed'])
        for k in ORIGINALS.values():
            self.assertFalse(assess(self.meta,{x:v for x,v in deps.items() if x!=k},self.meta['loader'],set())['passed'])
            self.assertFalse(assess(self.meta,deps|{k:'wrong'},self.meta['loader'],set())['passed'])
        self.assertFalse(assess(self.meta,deps,self.meta['loader'],{'OpenAnimationReplacer.dll'})['passed'])

    def test_pin_and_reject_duplicate(self):
        m=self.files['manage.py'].decode('utf8')
        self.assertIn("PIN='"+digest(self.files['manifest.json'])+"'",m)
        self.assertIn("MODES=('clients','core','vfs')",m)
        with self.assertRaises(ValueError):
            extend_manifest(self.meta)

    def test_verified_comparison_present(self):
        comp=DIRECT/'comparison.json'
        if not comp.is_file():
            self.skipTest('comparison.json not yet generated')
        doc=json.loads(comp.read_text(encoding='utf-8'))
        self.assertEqual(doc['dll_sha256'],D3D_SHA)
        self.assertEqual(len(doc['reuse_pairs']['runs']),8)
        self.assertEqual(len(doc['cold_commit_check']['runs']),2)
        self.assertTrue(all(p['pbr_saved']>2.0 for p in doc['reuse_pairs']['pairs']))
        self.assertTrue(all(p['game_input_saved']>0.0 for p in doc['reuse_pairs']['pairs']))
        self.assertGreater(doc['reuse_pairs']['effects']['ready']['mean_saved'],0.0)
        self.assertGreater(doc['reuse_pairs']['effects']['ready']['median_saved'],0.0)
        self.assertEqual(doc['reuse_pairs']['restoration']['incidents'],0)
        self.assertEqual(doc['cold_commit_check']['restoration']['incidents'],0)


if __name__=='__main__':unittest.main()
