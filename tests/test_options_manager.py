import json
from pathlib import Path
import random
import struct
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
import zipfile

from startup.suite import package_suite as pkg
from startup.suite.options import build_options, package_options, package_universal


class OriginalsTests(unittest.TestCase):
    def test_generated_pins_allow_the_public_usvfs_originals_and_one_mo2_exe(self):
        trials = build_options.release_trials()
        originals, labels = build_options.load_originals(trials)
        pins = build_options.pins_source('Full options', 'TEST 05', trials, originals, trials, labels, build_options.load_programs())
        old_usvfs = json.loads(Path('verification/usvfsOptional2p/revision1/identity.json').read_bytes())
        old_mo2 = json.loads(Path('verification/mo2native/refresh-always.json').read_bytes())
        self.assertIn('public const string Release = "TEST 05";', pins)
        self.assertIn('Dictionary<string, string[]> Originals', pins)
        self.assertIn('Dictionary<string, string> Trial', pins)
        self.assertEqual(originals['ModOrganizer.exe'], [old_mo2['stock_sha256']])
        for name, item in old_usvfs.items():
            official, alpha, *older = originals[name]
            self.assertEqual(item['stock']['sha256'], alpha)
            self.assertEqual(labels[official], 'MO2 2.5.2 official')
            self.assertEqual([labels[digest] for digest in (alpha, *older)],
                             [f'USVFS 0.5.7.2-pr99-alpha.{release}' for release in range(9, 0, -1)])
            accepted = ', '.join(f'"{digest}"' for digest in originals[name])
            self.assertIn(f'{{"{name}", new string[]{{{accepted}}}}}', pins)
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


def program(parts, entry=0x1010, built=7):
    """A minimal 64-bit program. parts: name -> (address, content), the resources are in .rsrc."""
    table = 0x80 + 24 + 240
    start = table + 40 * len(parts)
    head = bytearray(start)
    struct.pack_into("<I", head, 60, 0x80)
    struct.pack_into("<HHI", head, 0x80 + 4, 0x8664, len(parts), built)
    struct.pack_into("<H", head, 0x80 + 20, 240)
    struct.pack_into("<I", head, 0x80 + 24 + 16, entry)
    body = b""
    for i, (name, (address, content)) in enumerate(parts.items()):
        struct.pack_into("<8s4I", head, table + 40 * i, name.encode(), len(content), address, len(content), start + len(body))
        body += content
        if name == ".rsrc":
            struct.pack_into("<2I", head, 0x80 + 24 + 128, address, len(content))
    return bytes(head) + body


class ProgramHashTests(unittest.TestCase):
    """The value must ignore the icon and change with every part of the program that it covers."""

    def parts(self, rng):
        return {n: (0x1000 * (i + 1), rng.randbytes(rng.randrange(1, 200)))
                for i, n in enumerate((".text", ".rdata", ".data", ".rsrc", ".reloc"))}

    def test_only_the_resources_may_differ(self):
        rng = random.Random(52)
        for _ in range(60):
            parts = self.parts(rng)
            expected = build_options.program_hash(program(parts))
            # A larger icon also moves the sections behind it.
            icon = {**parts, ".rsrc": (parts[".rsrc"][0], rng.randbytes(500)), ".reloc": (0x9000, parts[".reloc"][1])}
            self.assertEqual(build_options.program_hash(program(icon)), expected)
            for name in set(parts) - {".rsrc"}:
                address, content = parts[name]
                at = rng.randrange(len(content))
                changed = content[:at] + bytes([content[at] ^ 1]) + content[at + 1:]
                self.assertNotEqual(build_options.program_hash(program({**parts, name: (address, changed)})), expected)
            self.assertNotEqual(build_options.program_hash(program(parts, entry=0x1011)), expected)
            self.assertNotEqual(build_options.program_hash(program(parts, built=8)), expected)

    def test_only_mo2_itself_may_have_another_icon(self):
        data = json.loads(build_options.ORIGINALS.read_bytes())
        self.assertEqual(set(data["programs"]), {"ModOrganizer.exe"})
        self.assertEqual(set(build_options.load_programs()), set(data["files"]["ModOrganizer.exe"].values()))

    def test_the_boosted_mo2_keeps_its_own_program_hash(self):
        name = "ModOrganizer.exe"
        trials = build_options.release_trials()
        boosted = build_options.load_boosted(trials)
        self.assertEqual(set(boosted), {trials[name]})
        self.assertFalse(set(boosted.values()) & set(build_options.load_programs().values()))
        with TemporaryDirectory() as folder:
            file = Path(folder) / name
            file.write_bytes(program(self.parts(random.Random(2))))
            with self.assertRaisesRegex(ValueError, f"Unexpected boosted program: {name}"):
                build_options.load_boosted(trials, {name: file})

    def test_manifest_must_match_the_original_program(self):
        name, source = "ModOrganizer.exe", "mo2-2.5.2-official"
        original = program(self.parts(random.Random(1)))
        with TemporaryDirectory() as folder:
            root = Path(folder)
            (root / source).mkdir()
            (root / source / name).write_bytes(original)
            manifest = root / "originals.json"
            manifest.write_text(json.dumps({"files": {name: {source: pkg.digest(original)}},
                                            "programs": {name: {source: build_options.program_hash(original)}}}), encoding="utf-8")
            self.assertEqual(len(build_options.load_programs(root, manifest=manifest)), 1)
            (root / source / name).write_bytes(original[:-1] + bytes([original[-1] ^ 1]))
            with self.assertRaisesRegex(ValueError, f"Unexpected original program: {source}/{name}"):
                build_options.load_programs(root, manifest=manifest)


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
