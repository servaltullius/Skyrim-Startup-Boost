from collections import Counter
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from startup.stacks.plugin_symbols import summary, images, readable


class PluginSamples(unittest.TestCase):
    def test_disambiguate_nested_maps(self):
        for value in ['TESForm','TESObjectREFR']:
            text='tbb::concurrent_hash_map<unsigned int,RE::'+value+' *,opts<x>>::lookup<fn(void *)>'
            self.assertEqual(readable(text),'tbb::concurrent_hash_map<'+value+'>::lookup<>')
        self.assertEqual(readable('X:/private/Cpp'),'unresolved')

    def test_reconciliation(self):
        raw = Counter({('mod.dll', 125, 'data','primary','VFS','ntdll.dll'):7,
                       ('mod.dll', 50, 'data','primary','mod.dll','ntdll.dll'):2,
                       ('mod.dll', 50, 'data','primary','mod.dll','mod.dll'):1,
                       ('mod.dll', 33, 'data','other','VFS','ntdll.dll'):1})
        table = {'mod.dll':{125:('files',''),50:('heaps',''),33:('??','')}}
        report = summary(raw,table)['mod.dll']['data']
        row=report['primary']
        self.assertEqual((row['inclusive'],row['classified_here'],row['leaf']),(10,3,1))
        self.assertEqual(row['nearest_function'],{'files':7,'heaps':3})
        self.assertEqual(row['classified_function'],{'heaps':3})
        self.assertEqual(report['other']['resolved'],0)

    def test_provider_paths(self):
        with TemporaryDirectory() as d:
            root=Path(d)
            self.assertEqual(images(root,{'Demo':'Local'})['demo.dll'].name,'Demo.dll')
            for record in ({'x':'..'}, {'x':'..\\Path'}, {'a':'one','A':'two'}, {'x/y':'pkg'}):
                with self.subTest(kind=record),self.assertRaises(ValueError):
                    images(root,record)
