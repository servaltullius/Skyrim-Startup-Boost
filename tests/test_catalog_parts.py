import hashlib
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from startup.shareddirs.key_parts import FIELDS, extend, parent, script


class CatalogKeys(unittest.TestCase):
    def test_version_and_renderer(self):
        base=parent(None)
        derived=script(None)
        self.assertEqual(extend(base),derived)
        self.assertEqual(derived.count(b'SETTINGS = None'),1)
        self.assertNotIn(b'from startup.',derived)
        with self.assertRaises(ValueError):extend(base.replace(b'key=hashlib',b'key=other'))

    def test_checked_parts(self):
        with TemporaryDirectory() as tmp:
            root=Path(tmp).resolve()
            prof=root/'profiles'/'Test'
            source=root/'mods'/'example'
            data=root/'game'/'Data'
            for d in (prof,source,data,root/'overwrite'):d.mkdir(parents=True)
            for f in (root/'ModOrganizer.exe',root/'usvfs_x64.dll',data.parent/'SkyrimSE.exe',
                      data.parent/'skse64_loader.exe',prof/'modlist.txt',source/'CRDW.dll',source/'CRDW.ini'):
                f.write_bytes(f.name.encode('ascii'))
            settings=root/'ModOrganizer.ini'
            settings.write_bytes(b'EndorseAll\\launchCount=1\r\nD=1\r\n')
            order=['example','second']
            active={'example':1,'second':0}
            api=SimpleNamespace(
                profilePath=lambda:prof, managedGame=lambda:api,dataDirectory=lambda:api,
                absolutePath=lambda:data,modsPath=lambda:source.parent,overwritePath=lambda:root/'overwrite',
                resolvePath=lambda path:source/Path(path).name,modList=lambda:api,
                allModsByProfilePriority=lambda:list(order),state=active.get)
            cfg=dict(profile=prof,instance=root,game=data.parent,ini=hashlib.sha256(b'CRDW.ini').hexdigest(),
                     sha256='fake',audit=True)
            inventory=dict(stamp='test',enabled=1,files=1)
            def function(raw):
                table={}
                exec(raw,table)
                table['PROVIDER']=hashlib.sha256(b'CRDW.dll').hexdigest()
                return table['disk_key']
            initial=function(parent(None))
            traced=function(script(None))
            def check():
                versions=[fn(api,cfg,lambda *_: inventory.copy()) for fn in (initial,traced)]
                self.assertEqual(versions[0][0],versions[1][0])
                parts=versions[1][1].pop('_parts')
                self.assertEqual(versions[0],versions[1])
                self.assertEqual(set(parts),set(FIELDS))
                self.assertNotIn('example',json.dumps(parts))
                for value in parts.values():self.assertRegex(value,'^[0-9a-f]{64}$')
                return versions[1][0],parts
            mod=SimpleNamespace(ModState=SimpleNamespace(ACTIVE=1))
            with patch.dict(sys.modules,{'mobase':mod}):
                ref=check()
                settings.write_bytes(b'EndorseAll\\launchCount=900\r\nD=1\r\n')
                self.assertEqual(ref,check())
                def diff(key):
                    result=check()
                    self.assertNotEqual(ref[0],result[0])
                    self.assertEqual([k for k,v in ref[1].items() if v!=result[1][k]],[key])
                order.reverse()
                diff('order')
                order.reverse()
                inventory['stamp']='changed'
                diff('inventory')
                inventory['stamp']='test'
                (prof/'modlist.txt').write_bytes(b'changed')
                diff('files')
                (prof/'modlist.txt').write_bytes(b'modlist.txt')
                settings.write_bytes(b'D=2\r\n')
                diff('preferences')
