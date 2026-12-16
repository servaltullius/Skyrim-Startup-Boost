import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from startup.usvfsOptional2a import identity, compare, package


class Optional2A(unittest.TestCase):
    def test_no_parallel_directory_patch(self):
        data = (package.HERE/'optional.patch').read_bytes()
        self.assertEqual(data.count(b'diff --git '), 3)
        self.assertNotIn(b'usvfs.cpp', data)
        self.assertIn(b'bytes < 64 * MiB', data)
        self.assertNotIn(b'bytes <= 64 * MiB', data)
        self.assertNotIn(b'opt.2b', data)

    def test_added_runtime_symbol_fails(self):
        for dll in ('msvcp140.dll', 'vcruntime140.dll', 'api-ms-win-crt-runtime-l1-1-0.dll'):
            with self.assertRaisesRegex(ValueError,'Unexpected CRT/STL'):
                identity.check_imports(set(),{(dll,'new')},'x86')

    def test_app_local_missing_symbol_fails(self):
        imports = {('msvcp140.dll','expected')}
        with patch.object(identity, 'runtime', side_effect=[({'expected'},{}),(set(),{})]):
            with self.assertRaisesRegex(ValueError,'PG Patcher'):
                identity.check_imports(imports,imports,'x64')

    def test_wrong_linker_fails(self):
        fake = SimpleNamespace(OPTIONAL_HEADER=SimpleNamespace(MajorLinkerVersion=14, MinorLinkerVersion=50))
        with patch.object(identity,'STOCK',{'usvfs_x64.dll':identity.sha(b'data')}), \
             patch.object(Path,'read_bytes',return_value=b'data'), \
             patch.object(identity,'inspect',return_value=([],{})), \
             patch.object(identity.pefile,'PE',return_value=fake):
            with self.assertRaisesRegex(ValueError,'linker drift'):
                identity.compare(Path(),Path())

    def test_wrong_vfs_version_or_pid(self):
        text = ('usvfs dll {0} initialized in process 11\nusvfs dll {0} initialized in process 12\n'
                'inithooks in process 12 successful\nattached to mod_organizer_instance_1 with 1 nodes, size 4,194,304 B\n'
                'attached to mod_organizer_instance_5 with 10 nodes, size 268,435,456 B\n').format(identity.VERSION).encode()
        self.assertEqual(compare.vfs_log(text,11,12,True)['process_count'],2)
        for child,arm in ((12,False),(13,True)):
            with self.assertRaisesRegex(ValueError,'Wrong VFS'):
                compare.vfs_log(text,11,child,arm)

    def test_same_indoor_reference_despite_outdoor_inventory_delta(self):
        runs = compare.load(compare.EVIDENCE.parent/'suiteBeta2/comparison.json')['runs']
        reference, = [r for r in runs if r['tag']=='B1']
        world = dict(fingerprints=reference['fingerprints'].copy(),world_diff=['inventory','player'])
        compare.verify_indoor(world)
        world['fingerprints']['player']='changed'
        with self.assertRaisesRegex(ValueError,'fingerprint'):
            compare.verify_indoor(world)

    def test_kid_distribution_requires_corresponding_index(self):
        runs = compare.load(compare.EVIDENCE.parent/'suiteBeta2/comparison.json')['runs']
        for r in runs:
            if r['tag'] not in ('Cold','B1'):
                continue
            counts = [('HighHeel [test]',r['high_heel'],24607)]
            self.assertEqual(compare.verify_kid(r['live'],counts),r['high_heel'])
            r['live']['index']['accepted']+=1
            with self.assertRaisesRegex(ValueError,'KID'):
                compare.verify_kid(r['live'],counts)
