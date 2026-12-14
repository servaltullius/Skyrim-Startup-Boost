from pathlib import Path
import json,tempfile,unittest
from unittest.mock import Mock
from startup.shareddirs.render_auto import script,REFERENCE,DLL


class AutoSnapshot(unittest.TestCase):
    def setUp(self):
        ctx=tempfile.TemporaryDirectory()
        self.addCleanup(ctx.cleanup)
        self.base=Path(ctx.name).resolve()
        self.opts=dict(storage=str(self.base),sha256=REFERENCE,audit=True)
        self.env={}
        raw=script(self.opts)
        self.assertEqual(raw,script(None).replace(b'SETTINGS = None',b'SETTINGS = '+ascii(self.opts).encode('ascii')))
        self.assertNotIn(b'selection',raw)
        exec(raw,self.env)
        self.view=dict(files=72,subfolders=4,enabled=7,stamp='2'*64)
        self.disk=Mock(return_value=self.view)
        self.short=Mock(return_value=(0,dict(self.view,reused=6)))
        self.key='4'*64
        def actual(org,options,runner):
            result=runner(options,()).copy()
            return self.key,result,b'approved',Path('not_written')
        self.env.update(inventory=self.disk,present_inventory=self.short,disk_key=actual)
        self.call=self.env['fingerprint']
        self.proof=self.env['snapshot_record'](self.key,self.view)

    def checked(self,count=2,key=None,**changes):
        key=key or self.key
        for name in ('one','two')[:count]:
            d=self.base/'trees'/key/name
            d.mkdir(parents=True)
            data=dict(key=key,snapshot=dict(self.proof,**changes))
            (d/'proof.json').write_text(json.dumps(data),encoding='utf8')

    def test_first_verification(self):
        answer=self.call(None,self.opts)
        self.assertEqual(answer[1],dict(self.view,_snapshot=self.proof))
        self.disk.assert_called_once()
        self.assertEqual(self.short.call_args.args[0]['snapshot_dll'],DLL)

    def test_second_verification(self):
        self.checked(1)
        self.assertEqual(self.call(None,self.opts)[1]['_snapshot'],self.proof)
        self.disk.assert_called_once()

    def test_reuse_after_both(self):
        self.checked()
        self.assertEqual(self.call(None,self.opts)[1]['reused'],6)
        self.disk.assert_not_called()
        self.short.assert_called_once()

    def test_different_profile(self):
        self.checked(key='a'*64)
        self.call(None,self.opts)
        self.disk.assert_called_once()

    def test_fallback(self):
        self.checked()
        self.short.return_value=(3,None)
        self.assertEqual(self.call(None,self.opts)[1],self.view)
        self.disk.assert_called_once()

    def test_mismatch(self):
        self.short.return_value=(0,dict(self.view,reused=4,stamp='c'*64))
        ans=self.call(None,self.opts)[1]
        self.assertEqual(ans,self.view)
        self.assertNotIn('_snapshot',ans)
        self.disk.assert_called_once()

    def test_same_order_different_counts(self):
        self.checked(files=73)
        self.call(None,self.opts)
        self.disk.assert_called_once()

    def test_missing_or_malformed_proof(self):
        self.checked()
        (self.base/'trees'/self.key/'one/proof.json').write_text('{',encoding='ascii')
        self.call(None,self.opts)
        self.disk.assert_called_once()

    def test_unexpected_dll(self):
        self.checked(dll='a'*64)
        self.call(None,self.opts)
        self.disk.assert_called_once()

    def test_error_keeps_disk(self):
        self.checked()
        self.short.side_effect=ValueError('unavailable')
        self.assertEqual(self.call(None,self.opts)[1],self.view)

    def test_cannot_audit(self):
        self.checked()
        self.env['exclusive']=Mock(side_effect=OSError())
        self.assertEqual(self.call(None,self.opts)[1],self.view)
        self.disk.assert_called_once()

    def test_request_without_fresh_record(self):
        self.checked()
        self.short.return_value=(4,None)
        self.call(None,self.opts)
        self.disk.assert_called_once()

    def test_unknown_helper(self):
        with self.assertRaises(ValueError):script(dict(self.opts,sha256='5'*64))
