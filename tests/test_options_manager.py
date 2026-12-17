import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
import zipfile

from startup.suite import package_suite as pkg
from startup.suite.options import build_options, package_options, package_universal


class OriginalsTests(unittest.TestCase):
    def test_generated_pins_allow_both_usvfs_originals_and_one_mo2_exe(self):
        trials = build_options.release_trials()
        originals, labels = build_options.load_originals(trials)
        pins = build_options.pins_source('Full options', 'TEST 05', trials, originals, trials, labels)
        old_usvfs = json.loads(Path('verification/usvfsOptional2p/revision1/identity.json').read_bytes())
        old_mo2 = json.loads(Path('verification/mo2native/refresh-always.json').read_bytes())
        self.assertIn('public const string Release = "TEST 05";', pins)
        self.assertIn('Dictionary<string, string[]> Originals', pins)
        self.assertIn('Dictionary<string, string> Trial', pins)
        self.assertEqual(originals['ModOrganizer.exe'], [old_mo2['stock_sha256']])
        for name, item in old_usvfs.items():
            official, alpha = originals[name]
            self.assertEqual(item['stock']['sha256'], alpha)
            self.assertEqual(labels[alpha], 'USVFS 0.5.7.2-pr99-alpha.9')
            self.assertEqual(labels[official], 'MO2 2.5.2 official')
            self.assertIn(f'{{"{name}", new string[]{{"{official}", "{alpha}"}}}}', pins)
            self.assertIn(f'{{"{name}", "{item["candidate"]["sha256"]}"}}', pins)
        self.assertIn(f'{{"ModOrganizer.exe", new string[]{{"{old_mo2["stock_sha256"]}"}}}}', pins)
        self.assertIn('"USVFS 0.5.7.2-pr99-alpha.9"', pins)
        self.assertIn('"MO2 2.5.2 official"', pins)

    def test_source_verification_rejects_a_binary_with_the_wrong_hash(self):
        name, source = 'ModOrganizer.exe', 'mo2-2.5.2-official'
        original = b'expected original'
        with TemporaryDirectory() as folder:
            root = Path(folder)
            manifest = root / 'originals.json'
            manifest.write_text(json.dumps({
                'sources': {source: {'name': 'MO2 2.5.2 official'}},
                'files': {name: {source: pkg.digest(original)}},
            }), encoding='utf-8')
            binary = root / source / name
            binary.parent.mkdir()
            binary.write_bytes(original)
            trials = {name: pkg.digest(b'trial')}
            build_options.load_originals(trials, root, manifest=manifest)
            binary.write_bytes(b'tampered original')
            with self.assertRaisesRegex(ValueError, f'Unexpected original binary: {source}/{name}'):
                build_options.load_originals(trials, root, manifest=manifest)


class Test5PackageTests(unittest.TestCase):
    def test_manager_packages_include_originals_and_copy_core_byte_for_byte(self):
        universal = package_universal.UNIVERSAL
        files = {entry: entry.encode() for entry in pkg.ENTRIES if entry != pkg.MANIFEST_ENTRY}
        files[pkg.INI_ENTRY] = (pkg.SUITE / 'Universal.ini').read_bytes()
        files[pkg.MANIFEST_ENTRY] = pkg.manifest(files, universal,
                                                runtime=['1.5.97', '1.6.1170'], skse=['2.0.20', '2.2.8'])
        core = pkg.write_zip(files)
        with TemporaryDirectory() as folder:
            root = Path(folder)
            managers, sources, out = (root / part for part in ('build', 'sources', 'dist'))
            for kind in package_options.KINDS:
                manager = managers / kind
                manager.mkdir(parents=True)
                (manager / 'BoostManager.exe').write_bytes(kind.encode())
                (manager / 'Pins.cs').write_text('generated pins', encoding='utf-8')
            sources.mkdir()
            (sources / 'NOTICE.md').write_bytes(b'notice')
            for dep, name in package_options.DEPENDENCIES:
                (sources / f'{dep}-LICENSE.txt').write_bytes(b'license')
                (sources / name).write_bytes(pkg.write_zip({'licenses/dependency.txt': b'license'}))
            core_path = root / f'Skyrim-Startup-Boost-SKSE-{universal}-MO2.zip'
            core_path.write_bytes(core)
            with (patch.object(package_universal, 'CORE_TEST4', pkg.digest(core)),
                  patch.dict(package_universal.BUILDS, {universal: pkg.digest(files[pkg.DLL_ENTRY])}),
                  patch('builtins.print')):
                package_options.package(managers, out, sources, core_path, test5=True)
            for kind in package_options.KINDS:
                with self.subTest(kind=kind), zipfile.ZipFile(out / f'Boost-{kind}-Test5.zip') as archive:
                    self.assertIsNone(archive.testzip())
                    self.assertEqual(archive.read('BoostManager.exe'), kind.encode())
                    self.assertEqual(archive.read('Docs/Manager/originals.json'),
                                     build_options.ORIGINALS.read_bytes())
                    if kind == 'Full':
                        self.assertEqual(archive.read(core_path.name), core)
                    else:
                        self.assertNotIn(core_path.name, archive.namelist())
                    checksums = archive.read('SHA256.txt').decode().splitlines()
                    self.assertEqual(checksums, [
                        f'{pkg.digest(archive.read(name))}  {name}'
                        for name in sorted(archive.namelist()) if name != 'SHA256.txt'
                    ])
