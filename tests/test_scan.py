from pathlib import Path
import sys
from unittest import TestCase

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'startup'/'scan'))
import summary as s


def example(mode):
    counts=dict.fromkeys(s.COLUMNS,0)
    counts.update(directories=2, dots=2, wildcard=2, initialSingle=2, entries=7, returns=11,
                  sources=3, sourceOpens=3-mode, primes=mode, primedFiles=2*mode,
                  namesHash=100, metadataHash=88, queryNs=200, buildNs=100)
    line='SCAN\t'+'\t'.join(str(v) for v in counts.values())+'\n'
    return f'log DIR1\t12\t15\t{mode}\n'+line*6+'ENDDIR\n'


def report(mode):
    _,g=s.parse(example(mode),12,15)
    a=s.totals(g)
    return dict(config={}, label=str(mode), mode=mode, usvfs_hash=str(mode), groups=g,
                total=a, ms=s.timings(a), pre_d3d=8, mo_to_menu=147)


class ScanTest(TestCase):
    def test_totals(self):
        x,y=report(0),report(1)
        self.assertEqual(x['total']['directories'],10)
        self.assertEqual(y['total']['sourceOpens'],10)
        self.assertEqual(x['ms']['listing_ms'],.0015)
        self.assertEqual(s.compare([x,y])['medians'][1]['n'],1)

    def test_invalid(self):
        for text in [example(0)*2,example(0).replace('ENDDIR',''),example(0).replace('SCAN','x'),
                     example(1).replace('DIR1\t12','DIR1\t15'),example(1).replace('\t1\n','\t0\n',1)]:
            with self.assertRaises(ValueError):
                s.parse(text,12,15)

    def test_fail_on_mismatch(self):
        for key in ('namesHash','metadataHash','directories','returns','queries'):
            x,y=report(0),report(1)
            y['groups']['meshes'][key]+=1
            with self.assertRaises(ValueError):
                s.compare([x,y])
        x,y=report(0),report(1)
        y['total']['sourceOpens']+=1
        with self.assertRaises(ValueError):
            s.compare([x,y])


    def test_metadata_only_across_save(self):
        from unittest.mock import patch
        from pathlib import Path
        from pairs import matched
        configs={'base1':0,'reuse1':1,'mapped1':2,'stable1':3,'base2':0,'stable2':3}
        trials={}
        for label,mode in configs.items():
            row=report(int(mode>1))
            row.update(mode=mode,usvfs_hash=str(mode),label=label,save=label=='stable1')
            if label.endswith('2'):
                row['groups']['interface']['metadataHash']+=10
            row['ms'].update(sourceOpen_ms=1,sourceRead_ms=1)
            trials[label]=row
        with patch('pairs.single',side_effect=lambda p:trials[p.name]),patch('pairs.read',return_value='{"sha256":"abc"}'):
            data=matched(Path('fake'))
            self.assertEqual(len(data['changes_between_sets']),1)
            trials['stable2']['groups']['interface']['metadataHash']+=1
            with self.assertRaises(ValueError):
                matched(Path('fake'))
            trials['base2']['groups']['interface']['metadataHash']+=1
            for label in ('stable2','base2'):
                trials[label]['groups']['meshes']['metadataHash']+=1
            with self.assertRaises(ValueError):
                matched(Path('fake'))

