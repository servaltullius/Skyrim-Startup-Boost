"""Evidence checks for tkl.2 and startup stage analysis."""
import copy
from datetime import datetime,timedelta
from pathlib import Path
import hashlib
import json
import sys
import unittest
from zipfile import ZipFile
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'startup'))
import early
from lookup.measure import PROGRAM, replay, summarize


class EarlyTests(unittest.TestCase):
    @unittest.skipUnless(PROGRAM.is_file(),'Build tree_lookup first')
    def test_different_roots(self):
        paths=[r'D:\Data\mesh\long-file-name_123456789.nif',r'E:\textures\한글\사람 이름.dds',
               r'C:\path\foo\..\other.txt',r'B:\data\README',r'S:\space dir\testing\test.esm',
               r'w:/mods/path/file.esp',r'F:\file in root',r'Z:\Data\case\한글 äöü.dds',
               r'a:\long\.\comp\test.esp',r'd:\folder\folder\end',r'k:\data\test\abc.def',
               r'D:\Data\mesh\long-file-name_123456789.nif',r'F:\another.ext',r'Y:\지형\모드 파일.esl',
               r'C:\dir\child',r'p:\pack\Mesh\B.NIF']
        with TemporaryDirectory(dir=ROOT/'.local') as tmp:
            target=Path(tmp)/'different-root.tsv'
            target.write_text(''.join(f'F\t{p}\tfile{n}\n' for n,p in enumerate(paths)),
                              encoding='utf8',newline='\n')
            stats=replay(target)
            self.assertEqual((stats['matched'],stats['missing']),(18,4))

    def test_plugin_set(self):
        alpha='plugin Alpha.dll (x 1) loaded correctly (handle 1)\n'
        beta='plugin Beta.dll (y 2) loaded correctly (handle 2)\n'
        crc='plugin SkyrimFastCRC.dll (c 3) loaded correctly (handle 3)\n'
        inv=early.plugin_inventory
        self.assertEqual(inv(alpha+beta),inv(beta+crc+alpha.replace('handle 1','handle 4')))
        self.assertNotEqual(inv(alpha+beta),inv(alpha))
        self.assertNotEqual(inv(alpha+beta),inv(alpha+beta.replace('y 2','y 3')))
        with self.assertRaises(ValueError):
            inv(alpha+alpha)

    def test_boundaries(self):
        base=datetime.fromisoformat('2026-12-12T00:00:00+09:00')
        samples=[dict(time=base+timedelta(seconds=n),cpu=n*2.,kernel=.1*n,
                      size=n*2**20,reads=100*n, threads={'1':.5*n,'2':.25*n}) for n in range(3)]
        out=early.segment(samples,{'main':'1'},base,base+timedelta(seconds=2))
        self.assertEqual((out['cpu_s'],out['main_s'],out['read_mib'],out['reads']),(4.,1.,2.,200))
        late=early.segment(samples[1:],{'main':'1'},base,base+timedelta(seconds=2))
        self.assertEqual(late,{'wall_s':2.})
        samples[-1]['reads']=0
        with self.assertRaises(ValueError):
            early.segment(samples,{},samples[1]['time'],samples[2]['time'])

    def test_file_replay(self):
        report=json.loads((ROOT/'verification/lookup/replay.json').read_text())
        source=json.loads((ROOT/'verification/mo2/inventory.json').read_text())
        self.assertEqual(source['manifest'],report['input_sha256'])
        lines=[f"{kind} {name} {run['queries']} {run['hits']} {run['ms']}"
               for kind,sets in report['runs'].items() for name,runs in sets.items() for run in runs]
        n=source['entries']['F']+source['entries']['D']
        self.assertEqual(summarize(lines,n)['summary'],report['summary'])
        with self.assertRaises(ValueError):
            summarize(lines[1:],n)
        with self.assertRaises(ValueError):
            summarize([lines[0].replace(str(report['matched']),'99')]+lines[1:],n)

    def test_archive(self):
        out=json.loads((ROOT/'verification/lookup/package.json').read_text())
        path=ROOT/'dist'/out['archive']
        self.assertEqual(hashlib.sha256(path.read_bytes()).hexdigest().upper(),out['sha256'])
        with ZipFile(path) as z:
            self.assertIsNone(z.testzip())
            self.assertEqual([s for s in z.namelist() if s.endswith(('.dll','.exe'))],['manual/usvfs_x64.dll'])
            self.assertIn(b'lookupDrivePath',z.read('source/usvfs/src/shared/directory_tree.h'))
            self.assertEqual(hashlib.sha256(z.read('manual/usvfs_x64.dll')).hexdigest().upper(),out['x64'])

    def test_real_game(self):
        summary=early.REPORT/'comparison.json'
        if not summary.is_file():
            self.skipTest('No paired report')
        stored=json.loads(summary.read_text())
        trials=stored['trials']
        self.assertEqual(stored['medians'],early.comparison(trials))
        with self.assertRaises(ValueError):
            early.comparison(trials+[trials[0]])
        probe=copy.deepcopy(trials)
        test=next(t for t in probe if 'independent' in t['crc'])
        test['starting_mo_to_menu']=99999.
        self.assertEqual(early.comparison(probe),stored['medians'])
        with self.assertRaises(ValueError):
            early.comparison([t for t in trials if 'independent' not in t['crc']])
        if (early.TRIAL/'process.csv').is_file():
            self.assertEqual(early.paired([early.TRIAL/t['label'] for t in trials]),stored)


if __name__=='__main__':
    unittest.main()
