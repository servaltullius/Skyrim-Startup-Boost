"""Run every test that a public checkout can run. A test that skips itself counts as a failure."""
import os
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from startup.suite import package_nexus as nexus, package_suite as pkg

LOCAL = (  # Classes and tests that need builds, archives, the Qt of MO2 or trial records that are not public.
    'test_beta1_common.MeasuredAssets',
    'test_clients_d3d.ClientsWithD3DCache',
    'test_early.EarlyTests.test_archive',
    'test_early.EarlyTests.test_different_roots',
    'test_inventory.Inventory',
    'test_kit_archive.LocalArchive',
    'test_mo2.MO2Reports.test_archive',
    'test_mo2.MO2Reports.test_local_launches',
    'test_mo2_settings_lock.SettingsLock.test_every_use_of_the_settings_is_locked',
    'test_mo2_settings_lock.SettingsLock.test_one_thread_at_a_time_uses_the_settings',
    'test_mo2_settings_lock.SettingsLock.test_only_adds_the_lock_to_the_released_build',
    'test_ordered.Ordered.test_transform_scope',
    'test_portability.Portability',
    'test_portable_clients.Clients',
    'test_suite_package.Beta2Release.test_release_receipt_and_default_cli',
    'test_suite_package.PeExports.test_real_dll_exports',
    'test_suite_package.RealPackage.test_current_tree_reproduces_archive',
    'test_suite_package.RealPackage.test_every_distributed_archive_verifies',
    'test_suite_package.RealPackage.test_receipt_archive_verifies',
)

REQUIRED = {  # The public fixtures and documents are there for these.
    'test_nexus_trial.NexusTrialTests.test_refresh_without_local_marker',
    'test_shared_dirs.SharedPhysical.test_exact',
    'test_shared_dirs.SharedPhysical.test_lifetime',
    'test_shared_dirs.SharedPhysical.test_notifications',
    'test_shared_dirs.SharedPhysical.test_preloaded_export',
    'test_suite_package.Documents.test_vendored_licenses_match_build_trees',
    'test_suite_package.Documents.test_notices_match_the_real_dll',
    'test_suite_package.Documents.test_readme_numbers_match_trial_summary',
}


class ReleaseCore(unittest.TestCase):
    def test_release_and_fresh_build(self):
        release, build = (Path(os.environ[name]) for name in ('SKYRIM_RELEASE_DLL', 'SKYRIM_FRESH_DLL'))
        # Only the published binary has a reproducible SHA-256.
        dll = release.read_bytes()
        pin = pkg.Pin(len(dll), nexus.BUILDS[nexus.RCS[-1]])
        self.assertEqual(pkg.check_dll(dll, pin), list(pkg.EXPORTS))
        self.assertEqual(pkg.pe_exports(build.read_bytes()), list(pkg.EXPORTS))
        self.assertEqual(build.with_suffix('.ini').read_bytes(), release.with_suffix('.ini').read_bytes())


def flat(suite):
    for test in suite:
        if isinstance(test, unittest.TestSuite):
            yield from flat(test)
        else:
            yield test


if __name__ == '__main__':
    found = list(flat(unittest.defaultTestLoader.discover(str(Path(__file__).parent))))
    names = {name for test in found for name in (test.id(), test.id().rpartition('.')[0])}
    missing = sorted((REQUIRED | set(LOCAL)) - names)
    if missing:
        sys.exit('No test has these names: ' + ', '.join(missing))
    suite = unittest.TestSuite(test for test in found
                               if test.id() not in LOCAL and test.id().rpartition('.')[0] not in LOCAL)
    suite.addTests(unittest.defaultTestLoader.loadTestsFromTestCase(ReleaseCore))
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    if result.skipped:
        sys.exit('Skipped public tests: ' + ', '.join(f'{test.id()} ({why})' for test, why in result.skipped))
    sys.exit(0 if result.wasSuccessful() else 1)
