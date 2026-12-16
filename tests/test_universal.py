import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from startup.suite import package_suite as pkg
from startup.suite import package_nexus as nexus
from startup.suite.options import package_universal as full
from startup.suite.harness.check_exit import check_exit


class ExitEvidenceTests(unittest.TestCase):
    def test_zero_exit_with_crash_report_fails(self):
        with TemporaryDirectory() as folder:
            run = Path(folder)
            logs = run / 'result' / 'logs'
            logs.mkdir(parents=True)
            (logs / 'skse64.log').write_text('init complete')
            for name in ('before.json', 'restored.json'):
                (run / name).write_text('{"original":"digest"}')
            (run / 'status.txt').write_text('exit code=0\n')
            check_exit(run)
            (logs / 'crash-test.log').write_text('EXCEPTION_ACCESS_VIOLATION')
            with self.assertRaisesRegex(ValueError, 'New crash evidence'):
                check_exit(run)

class UniversalPackageTests(unittest.TestCase):
    def test_full_requires_both_verified_archives(self):
        with self.assertRaisesRegex(pkg.PackageError, 'Unknown Full'):
            full.build(b'changed manager', b'core')
        with patch.object(full, 'FULL_TEST1', pkg.digest(b'manager')):
            with self.assertRaisesRegex(pkg.PackageError, 'Unverified universal'):
                full.build(b'manager', b'changed core')

    def test_manifest_is_runtime_specific(self):
        files = {k: k.encode() for k in pkg.ENTRIES if k != pkg.MANIFEST_ENTRY}
        target = dict(runtime=['1.5.97', '1.6.1170'], skse=['2.0.20', '2.2.8'])
        files[pkg.MANIFEST_ENTRY] = pkg.manifest(files, nexus.UNIVERSAL, **target)
        pkg.check_manifest(files, nexus.UNIVERSAL, **target)
        with self.assertRaises(pkg.PackageError):
            pkg.check_manifest(files, nexus.UNIVERSAL)
        files[pkg.INI_ENTRY] += b'!'
        with self.assertRaises(pkg.PackageError):
            pkg.check_manifest(files, nexus.UNIVERSAL, **target)

    def test_default_is_still_ae(self):
        info = json.loads(pkg.manifest({}, nexus.BOOST))
        self.assertEqual((info['runtime'], info['skse']), ('1.6.1170', '2.2.8'))
        self.assertNotEqual(nexus.BUILDS[nexus.UNIVERSAL], nexus.BUILDS[nexus.BOOST])
