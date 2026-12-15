"""Offline regression guards. No game, credentials, installation, or disk fixture required."""
from datetime import datetime, timedelta
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import patch
import json
from pathlib import Path

from startup.usvfsOptional.audit import recent_writes
from startup.usvfsOptional.compare import FIELDS, ORDER, summary, vfs_log
from startup.usvfsOptional.identity import BASE, VERSION, STOCK
from startup.usvfsOptional.offline import equal
from startup.usvfsOptional.package import encode, verify

ROOT = Path(__file__).resolve().parents[1]/'verification/usvfsOptional'


class OptionalUsvfsTests(TestCase):
    def test_in_place_writes_exclude_new_removed_old_and_directory_rows(self):
        root = Path('instance')
        def row(path, kind='F'):
            return f'{kind}\tdata\t{root/path}'.encode()

        common = {row('mods/A/config.ini'), row('overwrite/ShaderCache/82.pso'),
                  row('overwrite/old.json'), row('overwrite/ShaderCache', 'D')}
        before = common | {row('overwrite/nr_fg-20261216-034914.log')}
        after = common | {row('overwrite/nr_fg-20261216-051032.log')}
        cutoff = datetime(2026, 12, 16, 5).timestamp()
        offsets = {'config.ini':1, '82.pso':0, 'old.json':-1}
        def lookup(source):
            return SimpleNamespace(st_mtime=cutoff + offsets[Path(source).name])

        with patch('startup.usvfsOptional.audit.os.stat', side_effect=lookup) as stat:
            result = recent_writes(before, after, root, cutoff)
        self.assertEqual(stat.call_count, 3)
        self.assertEqual(result['recent_types'], {'.ini':1})
        self.assertEqual(result['existing_overwrite_files_checked'], 2)
        self.assertEqual(result['recent_overwrite_writes'], 1)
        self.assertEqual(list(result['overwrite_mtimes']), ['ShaderCache/82.pso'])

    def test_archived_overwrite_writes_are_separate_from_log_rotation(self):
        report = json.loads((ROOT/'audit.json').read_text())
        self.assertEqual(report['recent_active_mod_writes'], 53)
        self.assertEqual(report['recent_overwrite_writes'], 18)
        self.assertEqual(len(report['overwrite_mtimes']), 18)
        self.assertEqual(report['rotated_upscaler_logs'], {'removed':6, 'added':6})
        for label, names in report['upscaler_log_names'].items():
            self.assertEqual(len(set(names)), report['rotated_upscaler_logs'][label])
            self.assertTrue(set(names).isdisjoint(Path(p).name for p in report['overwrite_mtimes']))
        self.assertEqual(report['active_mod_files_checked'] + report['existing_overwrite_files_checked']
                         + report['rotated_upscaler_logs']['added'], report['after']['entries']['F'])

    def rows(self):
        t = datetime(2026, 12, 16)
        return [dict(tag=tag, start=(t+timedelta(minutes=i)).isoformat(),
                     end=(t+timedelta(minutes=i, seconds=40)).isoformat(),
                     world={},restoration={'saves':355},**dict.fromkeys(FIELDS,value))
                for i,(tag,value) in enumerate(zip(ORDER,[85,81,79,81,99,9]))]

    def test_summary_is_paired_and_excludes_indoor(self):
        result = summary(self.rows())
        self.assertEqual(result['abba']['menu_s'],dict(A=83,B=80,pair1=-4,pair2=-2,delta=-3))
        self.assertEqual((result['gap60'],result['gap20']),(20,60))

    def test_reordered_overlapping_and_changed_baselines(self):
        for key, value in (('tag','A1'), ('start','2026-12-16T00:00:05'), ('restoration',{})):
            rows = self.rows()
            rows[1][key]=value
            with self.assertRaises(ValueError):
                summary(rows)

    def test_world_difference_survives_aggregation(self):
        rows=self.rows()
        rows[5]['world']={'quests':1}
        self.assertFalse(summary(rows)['same_world_indoor'])

    def test_wrong_version_pid_unexpected_error_and_missing_hook(self):
        raw = (f'usvfs dll {VERSION} initialized in process 10\n'
               'attached to mod_organizer_instance_1 with 1 nodes, size 4,194,304 B\n'
               f'usvfs dll {VERSION} initialized in process 20\n'
               'attached to mod_organizer_instance_4 with 11 nodes, size 16,777,216 B\n'
               'inithooks in process 20 successful\n')
        self.assertEqual(vfs_log(raw.encode(),10,20,True)['attached_nodes'],[1,11])
        for text in [raw.replace(VERSION,BASE,1), raw.replace('process 10','process 11'),
                     raw.replace('successful','timeout'), raw+'failed to read file\n']:
            with self.assertRaises(ValueError):
                vfs_log(text.encode(),10,20,True)

    def test_replay_hashes_match_both_architectures_and_repeats(self):
        data=json.loads((ROOT/'offline.json').read_text())
        for name,count in [('trees',4),('edge',6),('api',6)]:
            rows=data[name]
            self.assertEqual(len(rows),count)
            self.assertEqual({r['arch'] for r in rows},{'x86','x64'})
            equal(rows)
            with self.assertRaises(ValueError):
                equal(rows+[dict(sha256='different')])

    def test_release_identities(self):
        report=json.loads((ROOT/'identity.json').read_text())
        self.assertEqual(set(report), set(STOCK))
        for name, expected in STOCK.items():
            a,b = report[name]['stock'], report[name]['candidate']
            self.assertEqual(a['sha256'],expected)
            self.assertEqual((a['version'],b['version']),(BASE,VERSION))
            self.assertEqual(a['count'],132 if name.endswith('.dll') else 0)
            for k in ['machine','count','exports_sha256']:
                self.assertEqual(a[k],b[k])

    def test_alias_tool_and_archive_evidence(self):
        alias=json.loads((ROOT/'alias.json').read_text())
        self.assertTrue(alias['same_file'])
        self.assertIn('~',alias['alias'])
        self.assertEqual(len(alias['rows']),4)
        equal(alias['rows'])
        smoke=json.loads((ROOT/'smoke.json').read_text())
        self.assertEqual({r['machine'] for r in smoke['rows']},{'0x14c','0x8664'})
        self.assertTrue(all(r['log']['version']==VERSION for r in smoke['rows']))
        report=json.loads((ROOT/'identity.json').read_text())
        receipt=json.loads((ROOT/'package.json').read_text())
        self.assertEqual(receipt['binaries'],{'manual/'+k:v['candidate']['sha256'] for k,v in report.items()})

    def test_six_game_archives_and_fallback(self):
        report=json.loads((ROOT/'comparison.json').read_text())
        self.assertEqual(summary(report['runs'])['abba'],report['abba'])
        for row in report['runs']:
            self.assertEqual(row['vfs']['version'],VERSION if row['tag'].startswith('B') else BASE)
            self.assertEqual(len(row['logs']),7)
            self.assertTrue(row['restoration']['restored_four'])
            self.assertLessEqual(row['background_cores'],2)
        stress=json.loads((ROOT/'stress.json').read_text())
        stock=json.loads((ROOT/'offline.json').read_text())['trees'][0]
        equal([stress['refusal'],stock])
        self.assertEqual(stress['refusal']['growth'],stock['growth'])
        self.assertEqual([r['mode'] for r in stress['controllers']],['stock','2A','2B','2B','2A','stock'])
        equal(stress['controllers'])

    def test_archive_tampering_missing_and_extra_members(self):
        files = {'manual/'+k:k.encode() for k in STOCK}
        files.update({'source/src/CMakeLists.txt':b'project','licenses/test/copyright':b'license'})
        self.assertEqual(verify(encode(files),files)['copyrights'],1)
        for changed in [dict(files, **{'../usvfs.dll':b'extra'}),
                        dict(files, **{'source/src/CMakeLists.txt':b'tampered'}),
                        {k:v for k,v in files.items() if not k.endswith('/copyright')}]:
            with self.assertRaises(ValueError):
                verify(encode(changed),files)
