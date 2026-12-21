"""Run the public CI selection and require the tests backed by public fixtures."""
import os
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from startup.suite import package_nexus as nexus, package_suite as pkg


class Test7DLL(unittest.TestCase):
    def test_test7_dll_exports(self):
        # Only the published binary has a reproducible size and SHA-256.
        release = Path(os.environ['SKYRIM_TEST7_DLL']).read_bytes()
        pin = pkg.Pin(1_796_096, nexus.BUILDS[nexus.TEST7])
        self.assertEqual(pkg.check_dll(release, pin), list(pkg.EXPORTS))

        # Require the exact export set and the matching Test 7 INI from this build.
        build = Path(os.environ['SKYRIM_TEST7_OUTPUT'])
        self.assertEqual(pkg.pe_exports((build / 'ActiveStartupSuite.dll').read_bytes()),
                         list(pkg.EXPORTS))
        self.assertEqual(pkg.digest((build / 'ActiveStartupSuite.ini').read_bytes()),
                         nexus.TEST7_INI)


REQUIRED = {
    'test_nexus_trial.NexusTrialTests.test_refresh_without_local_marker',
    'test_shared_dirs.SharedPhysical.test_exact',
    'test_shared_dirs.SharedPhysical.test_lifetime',
    'test_shared_dirs.SharedPhysical.test_notifications',
    'test_shared_dirs.SharedPhysical.test_preloaded_export',
    'test_suite_package.Documents.test_vendored_licenses_match_build_trees',
    'test_suite_package.Documents.test_notices_match_the_real_dll',
    'test_suite_package.Documents.test_readme_numbers_match_trial_summary',
    Test7DLL('test_test7_dll_exports').id(),
}


class PublicResult(unittest.TextTestResult):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.passed = set()

    def addSuccess(self, test):
        super().addSuccess(test)
        self.passed.add(test.id())


if __name__ == '__main__':
    suite = unittest.defaultTestLoader.loadTestsFromNames(sys.argv[1:])
    suite.addTests(unittest.defaultTestLoader.loadTestsFromTestCase(Test7DLL))
    result = unittest.TextTestRunner(verbosity=2, resultclass=PublicResult).run(suite)
    missing = REQUIRED - result.passed
    if missing:
        sys.exit('Required public tests did not pass: ' + ', '.join(sorted(missing)))
    sys.exit(0 if result.wasSuccessful() else 1)
