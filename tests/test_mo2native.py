import unittest
from copy import deepcopy
from startup.mo2native.verify import STAGES, TAGS, VARIANTS, compare, validate_trace, same_inputs, SERIES


class LauncherTrial(unittest.TestCase):
    def test_snapshot_coverage(self):
        stats = dict(mo_pid=145, staged=12, entries=14, fallback=2, failed=0,
                     clean=11, compared=12, different=0, batch_ms=9, total_ms=45)
        validate_trace("check", stats, 145)
        validate_trace("trial", dict(stats, compared=0), 145)
        validate_trace("stock", None, 145)
        for change in (dict(mo_pid=2), dict(staged=11), dict(entries=12),
                       dict(compared=11), dict(failed=1), dict(different=1),
                       dict(batch_ms=99), dict(clean=13)):
            with self.subTest(change=change), self.assertRaises(ValueError):
                validate_trace("check", stats | change, 145)
        with self.assertRaises(ValueError):
            validate_trace("stock",stats,145)
        with self.assertRaises(ValueError):
            validate_trace("trial",None,145)

    def test_launcher_signatures_may_only_differ_between_versions(self):
        rows=[dict(label=tag,checks=dict(parts={'roots':'r','files':group}))
              for tag,group in zip(TAGS,SERIES)]
        for row in rows:
            same_inputs(row,rows)
        for idx,key,value in ((3,'files','other'),(2,'roots','wrong'),(6,'roots','wrong')):
            bad=deepcopy(rows)
            bad[idx]['checks']['parts'][key]=value
            with self.assertRaises(ValueError):
                same_inputs(bad[idx],bad)
        for row in rows:
            row['checks']['parts']['files']='constant'
        with self.assertRaises(ValueError):
            same_inputs(rows[2],rows)

    def test_pairing_and_direction(self):
        rows=[]
        for tag,mode in zip(TAGS[2:], VARIANTS[2:]):
            launcher=5 if mode=="trial" else 6
            intervals={k:10 for k in STAGES}
            intervals.update(launcher=launcher,ready=40+launcher)
            if tag in ("B3","B4"):intervals['ready']+=120
            rows.append(dict(label=tag,native=dict(mode=mode),
                             checks=dict(phase="CACHE" if tag in ("B3","B4") else "LOAD"),
                             intervals=intervals,roots=dict(method="try",first=1),
                             seconds=dict(mo_before_root=2,root_build=1,mappings_to_game=2)))
        stats=compare(rows)
        self.assertEqual(stats["ready"]["paired_delta"],[-1,-1])
        self.assertEqual(stats['ready']['stock'],[46,46])
        bad=deepcopy(rows)
        bad[0]['checks']['phase']='LOAD'
        with self.assertRaises(ValueError):
            compare(bad)
        self.assertEqual(stats["game_ready"]["delta"],0)
        for changed in (rows[::-1],rows[1:],rows[1:]+rows[:1]):
            with self.assertRaises(ValueError):
                compare(changed)
        bad=deepcopy(rows)
        bad[0]["roots"]["method"]="direct"
        with self.assertRaises(ValueError):
            compare(bad)
