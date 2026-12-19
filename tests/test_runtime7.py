from datetime import datetime, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from startup.suite import package_nexus as pn, package_suite as pkg
from startup.suite.harness.check_runtime import RUNTIMES, check_features, check_counters, check_windows


class Runtime7(unittest.TestCase):
    def test_pair_separation(self):
        base = (pkg.SUITE / 'Test6.ini').read_bytes()
        ini = base.replace(b'1.5.97 and 1.6.1170', b'1.5.97, 1.6.1170 and 1.7.104')
        self.assertEqual(pkg.digest(ini), pn.TEST7_INI)
        self.assertEqual(pkg.digest(base), pn.TEST6_INI)
        self.assertNotEqual(pn.BUILDS[pn.TEST6], pn.BUILDS[pn.TEST7])
        self.assertEqual(ini.splitlines()[1:], base.splitlines()[1:])
        with TemporaryDirectory() as tmp, patch.object(pkg, 'pe_exports', return_value=pkg.EXPORTS):
            folder = Path(tmp)
            (folder / 'ActiveStartupSuite.dll').write_bytes(b'wrong dll')
            for version, contents in ((pn.TEST7, base), (pn.TEST6, ini), (pn.TEST7, ini)):
                (folder / 'ActiveStartupSuite.ini').write_bytes(contents)
                reason = 'pinned pair' if contents == ini and version == pn.TEST7 else 'Wrong trial'
                with self.assertRaisesRegex(pkg.PackageError, reason):
                    pn.assemble(folder, version)

    def test_al5_and_native_probe(self):
        self.assertEqual(RUNTIMES['ae'][:3], ('1.7.104', '2.3.1', '01070680'))
        line = 'SUITE_RUNTIME version=1.7.104 address_library=5'
        skip = 'module=RaceModelProbe native=runtime_170104'
        check_features(Path(), line + ' ' + skip, 'ae')
        for text in (line, skip, line[:-1] + '2 ' + skip):
            with self.assertRaisesRegex(ValueError, '1.7.104'):
                check_features(Path(), text, 'ae')

    def test_compass_requires_both_se_objects(self):
        with TemporaryDirectory() as tmp:
            logs = Path(tmp)
            evidence = logs / 'ActiveStartupSuite.compass.log'
            suite = ('CNO_DONE skipped_waits=0 disable=0 CNO_EXIT installed=true '
                     'KID_DONE items=1041 candidates=968 total=2082 accepted=968 missed=0 fallback=0')
            for count in (0, 1, 3, 2):
                evidence.write_text('retired display object\n' * count)
                if count == 2:
                    check_features(logs, suite, 'se')
                    with self.assertRaisesRegex(ValueError, 'Compass'):
                        check_features(logs, suite.replace('true', 'false'), 'se')
                else:
                    with self.assertRaisesRegex(ValueError, 'Compass'):
                        check_features(logs, suite, 'se')

    def test_runtime_counters(self):
        good = ('Schedule1 armed=1 started=1 done=1 error=0\n'
                'Placement1 err=0 workererr=0 chosen=4 during=4 before=15 restored=15 workertarget=2 duringworker=2\n'
                'FONTEND1 fontsFallback=0 glyphsFallback=0 selfRejected=0 ioErrors=0 fontsHit=2\n'
                'CHILDEND1 6461 0 0 0 0 0 0 0 0 false 0 0 0 100 0 1\n')
        self.assertEqual(check_counters(good, 'ae')['child_direct'], 0)
        for old, new in [('err=0 workererr=0', 'err=3 workererr=0'), ('workererr=0', 'workererr=1'),
                         ('error=0', 'error=4'), ('fontsHit=2', 'fontsHit=0'), ('ioErrors=0', 'ioErrors=1'),
                         ('fontsFallback=0', 'fontsFallback=1'), ('0 0 false', '1 0 false'), ('false', 'true')]:
            with self.subTest(old=old), self.assertRaises(ValueError):
                check_counters(good.replace(old, new), 'ae')

    def test_windows_events(self):
        start = datetime.fromisoformat('2026-12-19T20:00:00+00:00')
        ready = start + timedelta(seconds=10)
        evidence = dict(from_utc=start.isoformat(), restored_utc=(ready+timedelta(minutes=1)).isoformat(),
                        through_utc=(ready+timedelta(minutes=5)).isoformat(), application_1000=0, wer_dumps=0)
        check_windows(evidence, start, ready)
        for key, value in [('application_1000', 1), ('wer_dumps', 1), ('through_utc', ready.isoformat())]:
            with self.subTest(key=key), self.assertRaises(ValueError):
                check_windows({**evidence, key: value}, start, ready)
