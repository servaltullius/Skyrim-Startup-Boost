"""Report the same binary's audited reference and keep repeats separate."""
from copy import deepcopy
from unittest import TestCase
from startup.reference.verify_direct import mesh_reference, WARM, PROFILED
from startup.post.current import branch_note, counts_text

class BranchReport(TestCase):
    def test_explicit_build(self):
        self.assertEqual(mesh_reference(True).parts[-2:],('physicalBranchesTrial','B1'))
        self.assertIsNone(mesh_reference(False))

    def test_observations(self):
        rows={}
        for tag in ['B1','B2',*WARM,*PROFILED]:
            n=251 if tag not in WARM else 110+WARM.index(tag)
            rows[tag]=dict(branch=dict(mode=2,armed=1,fast=1,used=n,checked=3,game=n-30,
                           data=33,failed=0,different=0,pending=0))
        rendered=branch_note(rows)
        self.assertIn('110~112',rendered)
        self.assertNotIn('251',rendered)
        for k in ['mode','armed','fast','used','checked','game','data','failed','different','pending']:
            broken=deepcopy(rows)
            broken['B6']['branch'][k]^=1
            with self.assertRaises(ValueError):branch_note(broken)

    def test_proof_only_for_diagnostics(self):
        from startup.reference.verify_direct import check_diagnostic_fallback
        from startup.combo.verify_unified import storage_fallback
        from startup.post.current import diagnostic_note
        event=dict(pid=17,tid=27)
        msg=['[I] SkyrimStartupForms v0-1-2-0',
             '[W] StartupForms idle: no compatible SKSE storage. Retaining original lookups.',
             '[W] StartupForms idle: mode, module identity or call conflict']
        raw='\n'.join('[10:02:03.111] [17] '+s for s in msg)
        link=storage_fallback(raw,event)
        self.assertFalse(link['active'])
        for s in [raw+'\nFORM1 17 true 26',raw.replace('[17]','[7]',1),raw.replace('storage','test')]:
            with self.assertRaises(ValueError):storage_fallback(s,event)
        self.assertEqual(check_diagnostic_fallback(True,'B7'),['B7'])
        for b,t in [(True,'B1'),(True,'B3'),(True,'B5'),(False,'B7'),(True,'A2')]:
            with self.assertRaises(ValueError):check_diagnostic_fallback(b,t)
        ok=dict(links={'SkyrimStartupForms':dict(local=True,bytes=0)},resolver=dict(fast=1))
        rows={s:ok for s in ['B1','B2',*WARM,*PROFILED]}
        self.assertEqual(diagnostic_note(rows),'')
        miss=dict(links={'SkyrimStartupForms':link},resolver={'mode':'off'},
                  diagnostic_fallback='SkyrimStartupForms',seconds={'mo_to_ready':61.5})
        self.assertIn('61.50',diagnostic_note({**rows,'B7':miss}))
        with self.assertRaises(ValueError):diagnostic_note({**rows,'B4':miss})
        with self.assertRaises(ValueError):diagnostic_note({**rows,'B7':{**miss,'diagnostic_fallback':None}})

    def test_real_counts(self):
        rows={s:dict(kid=dict(order=dict(totals={'HighHeel':str(i)+'/107'})))
              for i,s in enumerate(['A1','B1','B2',*WARM,*PROFILED,'A2'])}
        note=counts_text(rows)
        self.assertIn('0 / 8건',note)
        self.assertIn('3 / 4 / 5건',note)
        rows['B4']['kid']['order']['totals']['HighHeel']='<x>'
        with self.assertRaises(ValueError):counts_text(rows)
