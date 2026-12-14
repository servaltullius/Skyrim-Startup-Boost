from pathlib import Path
import sys
from unittest import TestCase

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'startup'))
from batch.report import animation, check_projects, PROJECTS


def sample(active):
    out = []
    for name in PROJECTS:
        out.append(f"[I] OARB1 {str(active).lower()} {name} 100 150 60 55 20 124556 "
                   + ("50 20 1" if active else "0 0 0"))
        out.append(f"[I] Filtered out 5 duplicate animations in project {name}")
    return '\n'.join(out)


class AnimationTests(TestCase):
    def test_valid(self):
        runs=[dict(animations=animation(sample(b),b)) for b in (False,True,True,False)]
        check_projects(runs)

    def test_no_inactive_index_or_partial_logs(self):
        for invalid in (sample(False),sample(True).split('DefaultFemale')[0].splitlines()[0],
                        sample(True)+sample(True),sample(True).replace('50 20 1','0 20 1')):
            with self.assertRaises(ValueError):
                animation(invalid,True)

    def test_reject_output_change(self):
        for field in ('original','registered','queue','replacements','duplicates','fingerprint','submods'):
            runs=[dict(animations=animation(sample(b),b)) for b in (False,True)]
            runs[1]['animations']['DefaultFemale'][field]+=1
            with self.assertRaises(ValueError):
                check_projects(runs)

    def test_shadow_requires_same_input_checks(self):
        from batch.report import shadow_counts
        audit = '\n'.join(f'OARA1 {p} 50 0 10 60 200 0 0 100' for p in PROJECTS)
        results = animation(sample(True), True)
        self.assertTrue(shadow_counts(audit,results)['DefaultMale']['passed'])
        for bad in ('',audit.replace('200 0 0','200 1 0'),audit.replace('200 0 0','200 0 1'),
                    audit.replace('50 0','50 1'),audit.replace('50 0','49 0'),audit+audit):
            with self.assertRaises(ValueError):
                shadow_counts(bad,results)

    def test_exact_signatures_required_if_reference_is_stable(self):
        runs=[dict(animations=animation(sample(b),b)) for b in (False,True,True,False)]
        runs[1]['animations']['DefaultFemale']['fingerprint']+=1
        audit={p:{'passed':True} for p in PROJECTS}
        with self.assertRaises(ValueError):
            check_projects(runs,audit)
        runs[-1]['animations']['DefaultFemale']['fingerprint']+=2
        check_projects(runs,audit)
        with self.assertRaises(ValueError):
            check_projects(runs)
