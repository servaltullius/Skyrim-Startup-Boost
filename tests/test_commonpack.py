"""The common package must not smuggle in replacements for mod clients."""
import copy, json, tempfile, unittest
from pathlib import Path
from startup.commonpack import prepare as build
from startup.commonpack import verify as verify


def sample():
    return {k:dict(sha=('A'*64),layer='core' if k in build.BASE else
        'vfs' if k in build.VFS else 'wait' if k.startswith('SkyrimStartupWait.') else 'tested')
            for k in build.BASE|build.MORE|set(build.VFS)|{'SomeOptionalClient.dll'}}


class Package(unittest.TestCase):
    @staticmethod
    def fixture():
        from startup.kit import common as kit
        meta=dict(payload=sample(),dependencies={'SomeOptionalClient.dll':'x'},blocked=[])
        files={}
        for k,v in meta['payload'].items():
            files['payload/'+k]=raw=k.encode()
            v['sha']=kit.digest(raw)
        files['manifest.json']=body=json.dumps(meta).encode()
        script=(kit.ROOT/'startup/kit/manage.py').read_text(encoding='utf8')
        files['manage.py']=script.replace('REPLACE_WITH_MANIFEST_DIGEST',kit.digest(body)).encode()
        for name in ('검사','적용','확인','복원'):
            files[name+'.cmd']=(b'abc --photos --wait\nxyz --photos --wait' if name in ('검사','적용')else b'echo')
        return kit,build.choose(meta['payload']),files

    def test_generated_modes_have_no_client_or_extra_flags(self):
        kit,plan,raw=self.fixture()
        out=kit.contents(plan,raw)
        doc=json.loads(out['manifest.json'])
        self.assertEqual(doc['dependencies'],{})
        self.assertEqual({k[8:]for k in out if k.startswith('payload/')},build.BASE|build.MORE|set(build.VFS))
        self.assertNotIn(b'--photos',out['manage.py'])
        self.assertNotIn(b'--wait',out['manage.py'])
        namespace=dict(__name__='testing',__file__=__file__)
        exec(compile(out['manage.py'],'manage.py','exec'),namespace)
        self.assertEqual(namespace['PIN'],kit.digest(out['manifest.json']))
        cls=namespace['Kit']
        target=cls.__new__(cls)
        target.meta=doc
        for mode,n in [('shared',23),('core',15),('vfs',4)]:
            self.assertEqual(len(target.choose(mode,False)),n)
            with self.assertRaises(ValueError):target.choose(mode,True)
        with self.assertRaises(ValueError):target.choose('tested',False)

    def test_launcher_drift_is_rejected(self):
        kit,plan,files=self.fixture()
        files['적용.cmd']=b'--photos --wait'
        with self.assertRaisesRegex(ValueError,'launcher'):kit.contents(plan,files)

    def test_tampering_is_rejected(self):
        kit,plan,files=self.fixture()
        with self.assertRaisesRegex(ValueError,'template'):kit.standalone(files['manage.py'],'wrong','new')
        files['payload/ActiveStartup.dll']+=b'!'
        with self.assertRaisesRegex(ValueError,'file integrity'):kit.contents(plan,files)


class Compare(unittest.TestCase):
    def setUp(self):
        self.plan=build.choose(sample())
        self.trial=dict(label='B3',extended=True,originalExclusions=True,
                        files={k:v for phase in ['core','vfs','extra'] for k,v in self.plan[phase].items()})

    def test_common_restore_checks_prior_absence(self):
        with tempfile.TemporaryDirectory() as d:
            source=Path(d)/'direct.ps1'
            source.write_text('  $k=Get-FileDigest $cacheFile\n  $k|Set-Content "$t\\cache.sha"\n')
            build.restore_controller(source)
            new=source.with_name('direct-common122.ps1')
            generated=new.read_text()
            self.assertIn('$proof.absent -ne $true',generated)
            self.assertIn('Confirm-SharedLayer $false',generated)
            self.assertNotIn('Get-FileDigest $cacheFile',generated)
            new.write_text('unexpected')
            with self.assertRaisesRegex(ValueError,'restoration script'):build.restore_controller(source)
            source.write_text('no checks')
            with self.assertRaisesRegex(ValueError,'cache handling'):build.restore_controller(source)

    def test_omits_unrelated_clients(self):
        self.assertNotIn('SomeOptionalClient.dll',self.trial['files'])
        self.assertEqual(len(self.trial['files']),23)
        self.assertTrue(verify.selected(self.plan,'B3',self.trial))

    def test_renamed_layer(self):
        a=sample()
        a['SomeOptionalClient.dll']['layer']='core'
        with self.assertRaisesRegex(ValueError,'unverified layers'):build.choose(a)
        a=sample()
        a['ActiveStartup.dll']['layer']='wait'
        with self.assertRaisesRegex(ValueError,'incorrect additional group'):build.choose(a)

    def test_bad_selection(self):
        for x in [dict(label='B1'),dict(extended=False),dict(originalExclusions=False)]:
            with self.subTest(x=x),self.assertRaises(ValueError):
                verify.selected(self.plan,'B3',{**self.trial,**x})
        self.trial['files']['Other.dll']='A'*64
        with self.assertRaises(ValueError):verify.selected(self.plan,'B3',self.trial)

    def test_content(self):
        x=copy.deepcopy(self.trial)
        x['files']['SkyrimChildWalk.dll']='B'*64
        with self.assertRaises(ValueError):verify.selected(self.plan,'B3',x)
        x=copy.deepcopy(self.trial)
        x.update(label='B5',extended=False)
        with self.assertRaises(ValueError):verify.selected(self.plan,'B5',x)
        for key in self.plan['extra']:x['files'].pop(key)
        self.assertFalse(verify.selected(self.plan,'B5',x))

    def test_order_and_pairing(self):
        rows=[]
        for tag,val in zip(verify.TAGS,[140,90,111,105,102,106,114,113,138],strict=True):
            kind='stock' if tag.startswith('A') else ('extended' if tag in verify.EXT else 'core')
            timeline={k:val for k in ['launcher','game_input','before_listeners','listeners','remaining','ready']}
            rows.append(dict(label=tag,kind=kind,timeline=timeline))
        v=verify.deltas(rows)['ready']
        self.assertEqual(v['stock'],139)
        self.assertEqual(v['core_minus_extended'],[6,4,1])
        self.assertEqual(v['core_median'],111)
        with self.assertRaises(ValueError):verify.deltas(rows[:-1])
        rows[3]['kind']='core'
        with self.assertRaises(ValueError):verify.deltas(rows)

    def test_duplicate_and_missing_tags(self):
        labels=[dict(label=t,kind='core') for t in verify.TAGS]
        with self.assertRaises(ValueError):verify.deltas(labels+labels[:1])
        with self.assertRaises(ValueError):verify.deltas(labels[1:])

    def test_saved_game_identity(self):
        with tempfile.TemporaryDirectory()as f:
            p=Path(f)
            x=dict(pid=32,playerLoaded=True,earlierFrame=100,frame=350,checked=True,
                   inputReady=True,controlsReady=True,keyboardReady=False,messageBoxOpen=False,
                   menus=['HUD Menu'],main=False)
            (p/'movement.json').write_text(json.dumps(dict(pid=32,indices=[0,1,0],held=[])))
            (p/'save.json').write_text(json.dumps(x))
            self.assertEqual(verify.verify_save(p,32)['frames'],250)
            with self.assertRaises(ValueError):verify.verify_save(p,23)
            for y in [dict(menus=['HUD Menu','Loading Menu']),dict(messageBoxOpen=True),dict(frame=300)]:
                (p/'save.json').write_text(json.dumps({**x,**y}))
                with self.assertRaises(ValueError):verify.verify_save(p,32)
