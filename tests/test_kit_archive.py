"""Rehearse a real archive on inert local prerequisites without loading a DLL."""
import json,os,sys,tempfile,unittest
from pathlib import Path
from zipfile import ZipFile
from io import BytesIO
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from startup.kit.manage import Kit,digest,sha,VFS,exists,photo_line,add_filter


@unittest.skipUnless(os.name=='nt','Windows ReplaceFileW')
class LocalArchive(unittest.TestCase):
    def rehearse(self,report,total,core):
        report=ROOT/'verification'/report/'package.json'
        if not report.exists():self.skipTest('no personal archive')
        record=json.loads(report.read_text('utf-8'))
        archive=ROOT/'dist'/record['archive']
        self.assertEqual(sha(archive),record['sha256'])
        with tempfile.TemporaryDirectory() as tmp,ZipFile(archive) as z:
            d=Path(tmp).resolve()
            user=d/'MO2 시험'
            kit=d/'압축 풀이'
            stock=user/'Stock Game'
            originals=user/'mods/기준/SKSE/Plugins'
            virtual=user/'overwrite/SKSE/Plugins'
            def put(name,data):
                name.parent.mkdir(parents=True,exist_ok=True)
                name.write_bytes(data)
                return sha(name)
            raw=z.read('manifest.json')
            meta=json.loads(raw)
            self.assertEqual(digest(raw),record['manifest'])
            self.assertIsNone(z.testzip())
            expected=(ROOT/'startup/kit/manage.py').read_text('utf8').replace('REPLACE_WITH_MANIFEST_DIGEST',record['manifest'])
            self.assertEqual(z.read('manage.py').decode('utf-8').replace('\r\n','\n'),expected)
            self.assertEqual({p[8:] for p in z.namelist() if p.startswith('payload/')},set(meta['payload']))
            for name in ('검사.cmd','적용.cmd'):
                cmd=z.read(name)
                self.assertEqual(cmd.count(b'--photos --wait'),2 if total in (29,31,36) or total>=37 else 0)
            if 'SkyrimStartupFormPages.fast' in meta['payload']:
                from startup.formpages.direct import PIN, ORIGINAL
                self.assertEqual(meta['payload']['EngineFixes.dll'],dict(layer='tested',sha=PIN))
                self.assertTrue(all(meta['dependencies'][k]==v for k,v in ORIGINAL.items()))
                self.assertIn('SkyrimStartupFormPages.audit',meta['blocked'])
                self.assertIn('licenses/EngineFixes/LICENSE',z.namelist())
            if total==37:
                from startup.kit.unified import FIXED,STAMP
                self.assertTrue(all(meta['payload'][k]['sha']==v for k,v in FIXED.items()))
                self.assertIn(STAMP,meta['payload'])
            if total>=37:
                from startup.meta.build_paired import require_matching_vfs
                with ZipFile(BytesIO(z.read('StartupCatalog.zip'))) as addon:
                    self.assertIsNone(addon.testzip())
                    cfg=json.loads(addon.read('catalog.json'))
                    contents={k:addon.read(k) for k in addon.namelist()}
                    if total==43:
                        from startup.shareddirs.render_auto import script,DLL
                        from startup.jointtables.direct import EXTRA
                        self.assertEqual(addon.read('catalog.py.txt'),script(None))
                        self.assertEqual(cfg['tested']['usvfs_x64.dll'],DLL.upper())
                        for x in EXTRA:
                            self.assertEqual(meta['payload'][x]['layer'],'tested')
                            self.assertIn(x.replace('.fast','.audit'),meta['blocked'])
                    payload=z.read('payload/usvfs_x64.dll')
                    require_matching_vfs(payload,contents)
                    with self.assertRaises(ValueError):
                        require_matching_vfs(payload+b'drift',contents)
                    with self.assertRaises(ValueError):
                        require_matching_vfs(payload,{**contents,'catalog.py':b"ADDON_PIN='wrong'"})
                    with self.assertRaises(ValueError):
                        require_matching_vfs(payload,{**contents,'catalog.json':contents['catalog.json']+b' '})
                    self.assertEqual(cfg['tested']['usvfs_x64.dll'],meta['payload']['usvfs_x64.dll']['sha'])
                    self.assertIn('metadata.py.txt',cfg['files'])
                    for name,expected_hash in cfg['files'].items():
                        self.assertEqual(digest(addon.read(name)),expected_hash)
            if total==36:
                add=json.loads((ROOT/'verification/mapper/package.json').read_text('utf8'))
                self.assertEqual(digest(z.read('StartupCatalog.zip')),add['sha256'])
                self.assertIn('PGLite.dll',meta['dependencies'])
                self.assertIn('SkyrimStartupIni.fast',meta['payload'])
                self.assertIn('SkyrimStartupPatterns.fast',meta['payload'])
                self.assertNotIn('SkyrimStartupBlocks.dll',meta['payload'])
            for name,rec in meta['payload'].items():
                self.assertEqual(Path(name).name,name)
                self.assertEqual(put(kit/'payload'/name,z.read('payload/'+name)),rec['sha'])
            # Replace only prerequisite digests in a private copy. Retain the payload
            # bytes, hashes, selections, and installed filenames exactly as packaged.
            meta['mo2']=put(user/'ModOrganizer.exe',b'mo')
            meta['runtime']=put(stock/'SkyrimSE.exe',b'game')
            for field,dst in (('prior',user),('dependencies',originals),('required',originals),('loader',stock)):
                for key in meta[field]:
                    self.assertEqual(Path(key).name,key)
                    meta[field][key]=put(dst/key,b'original:'+key.encode())
            pin=put(kit/'manifest.json',json.dumps(meta).encode())
            target=Kit(user,kit,pin)
            put(user/'profiles/프로필/modlist.txt','+기준\r\n'.encode())
            ini=('gameName=Skyrim Special Edition\r\nselected_profile=@ByteArray(프로필)\r\ngamePath=@ByteArray('+
                 stock.as_posix()+')\r\nRootBuilder\\exclusions="Data,Other"\r\ncounter=7\r\n').encode()
            put(user/'ModOrganizer.ini',ini)
            put(virtual/'무관.ini',b'unrelated')
            def prior():
                return {f.relative_to(user):sha(f) for f in user.rglob('*') if f.is_file() and
                        target.vault not in f.parents}
            if 'SkyrimStartupFormPages.fast' in meta['payload']:
                for f in ['EngineFixes.dll','EngineFixes.toml','EngineFixes_preload.txt']:
                    p=originals/f
                    backup=p.read_bytes()
                    p.write_bytes(backup+b'different')
                    with self.assertRaises(ValueError):target.check('tested',True)
                    p.write_bytes(backup)
                self.assertNotIn('EngineFixes.dll',target.choose('core',False))
            before=prior()
            for mode,wait,photos,n in (('tested',True,True,total),('tested',False,False,total-2),
                                       ('core',False,False,core),('vfs',False,False,len(VFS))):
                plan=target.check(mode,wait)
                self.assertEqual(len(plan['files']),n)
                target.enable(mode,wait,photos)
                self.assertEqual(plan['files'],target.verify()['files'])
                if photos:self.assertEqual(photo_line(target.config.read_bytes()),add_filter(photo_line(ini)))
                target.restore()
                self.assertEqual(before,prior())
                self.assertFalse(exists(target.live))

    def test_reference(self):
        self.rehearse('kit',26,11)

    def test_integrated(self):
        self.rehearse('integrated',29,13)

    def test_placed(self):
        self.rehearse('placement',31,13)

    def test_unified(self):
        self.rehearse('unified',37,14)

    def test_compiled(self):
        self.rehearse('compilerLocal',38,14)

    def test_physical_branches(self):
        self.rehearse('physicalBranches',39,15)

    def test_automatic_catalog(self):
        self.rehearse('catalogReady',43,15)

    def test_pages(self):
        self.rehearse('referencePages',41,15)

    def test_joint(self):
        self.rehearse('jointLoad',36,13)


if __name__=='__main__':unittest.main()
