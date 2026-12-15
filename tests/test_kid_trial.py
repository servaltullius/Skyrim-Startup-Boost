import unittest
from pathlib import Path
from unittest.mock import Mock, patch
from hashlib import sha256

from startup.kid.capture_trial import LOGS, archive, encode, measure, replay
from startup.kid.compare_trial import FIELDS, MODES, paired


def log(enabled=True, audit=True):
    enabled = int(enabled)
    mode = str(audit).lower()
    rows = ['ActiveStartupSuite v1-2-1-2', f'SUITE_INIT1 modules={15+enabled} pid=1',
            'SUITE_DATA1 pid=1 menu=1 trampoline=120', 'SUITE_MENU1 pid=1',
            'SOURCE_DONE digest=9095302068080396876 disable=0 different=0', 'OAR_DONE disable=0',
            'D3DEND1 hits=118 compile=2 compile2=116 native=0 bypass=0 failed=0 ioErrors=0 outstanding=0',
            f'KID_INDEX installed=true audit={mode}',
            'KID_DONE items=91436 total=271716103 candidates=18 accepted=1 missed=0 fallback=0 disable=0']
    if enabled:
        rows += [f'KID_TRIAL active=1 audit={int(audit)}', 'QUERY_START installed=true',
                 f'QUERY_RESULT audit={mode} failed=false queries=48141 total=3 candidates=1 '
                 f'checks={48141 if audit else 100} different=0 roots=25764 visits=21 hits=20 '
                 f'verified={20 if audit else 10} lookup_us=1 reference_us=1 deps_us=1',
                 'QUERY_END disable=0',
                 f'KID_SEARCH paths=367 used=367 path_checks={367 if audit else 131} '
                 f'words=3719 indexed=3718 observed={3718 if audit else 180}']
        if audit:
            rows += ['KID_LOCK hits=91418']
            rows += [f'KID_KIND kind={i} forms={1 if i else 91419} before=2 after=1' for i in range(18)]
    return ''.join('[I] '+row+'\n' for row in rows)


class KidTrialTests(unittest.TestCase):
    def test_legacy_archive_field_order(self):
        result = measure(log(), 1, 1, 1)
        self.assertEqual(list(result), ['mode', 'index', 'query', 'trampoline', 'cache_hits',
                                        'extra', 'kinds', 'lock'])

    def test_modes(self):
        for enabled, audit, mode in [(0, 0, 'control'), (1, 1, 'audit'), (1, 0, 'fast')]:
            self.assertEqual(measure(log(enabled, bool(audit)), 1, enabled, audit)['mode'], mode)

    def test_missing_or_wrong_evidence(self):
        for old, new in [('trampoline=120','trampoline=128'), ('missed=0','missed=1'),
                         ('observed=3718','observed=3712'), ('path_checks=367','path_checks=1'),
                         ('different=0 roots','different=1 roots'), ('verified=20','verified=19'),
                         ('indexed=3718','indexed=3717'), ('paths=367','paths=368'),
                         ('forms=91419','forms=91418'), ('total=271716103','total=271716102')]:
            with self.subTest(old=old), self.assertRaises(ValueError):
                measure(log().replace(old,new), 1, 1, 1)

    def test_control_has_no_hook(self):
        with self.assertRaises(ValueError):
            measure(log(False,False)+'[I] KID_SEARCH words=1\n', 1, 0, 0)

    def test_byte_replay(self):
        with patch('startup.kid.capture_trial.summarize', return_value={'a': 1}):
            with patch.object(Path,'read_bytes',return_value=encode({'a': 1})):
                self.assertEqual(replay(Path('.')), {'a': 1})
            with patch.object(Path,'read_bytes',return_value=b'{"a":1}'):
                with self.assertRaises(ValueError):
                    replay(Path('.'))

    def test_protected_archive_requires_original_hash_and_freshness(self):
        raw = b'original'
        digest = sha256(raw).hexdigest().upper()
        manifest = {name+'.log': dict(current=True, sha256=digest) for name in LOGS}
        crypto = Mock()
        crypto.CryptUnprotectData.return_value = ('', raw)
        with patch.dict('sys.modules', win32crypt=crypto), patch.object(Path, 'read_bytes', return_value=raw), \
                patch.object(Path, 'stat', return_value=Mock(st_mtime=10)), \
                patch('startup.kid.capture_trial.load', return_value=manifest):
            self.assertEqual(archive(Path('.'), 10), (raw, dict.fromkeys(LOGS, digest)))
            with self.assertRaises(ValueError):
                archive(Path('.'), 11)
            crypto.CryptUnprotectData.return_value = ('', b'changed')
            with self.assertRaises(ValueError):
                archive(Path('.'), 10)

    def test_abba_excludes_audit(self):
        runs = {name: dict(start=f'2026-12-15T0{i}:00:00', end=f'2026-12-15T0{i}:01:00',
                           dll='x', snapshot='s', caches='c', ini=mode,
                           **dict.fromkeys(FIELDS, [901, 5, 3, 4, 7][i]))
                for i, (name,mode) in enumerate(MODES.items())}
        self.assertEqual(paired(runs)['lookup_s'], dict(off=6,on=3.5,pair1=-2,pair2=-3,delta=-2.5))
        for field in ('dll','snapshot','caches','ini','start'):
            with self.subTest(field=field), self.assertRaises(ValueError):
                paired(dict(runs, A2=dict(runs['A2'], **{field:'2026-12-15T00:00:00'})))
