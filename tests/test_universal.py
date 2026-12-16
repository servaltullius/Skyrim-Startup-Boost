import json
import unittest
from unittest.mock import patch
from startup.suite import package_suite as pkg
from startup.suite import package_nexus as nexus
from startup.suite.options import package_universal as full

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
