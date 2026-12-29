"""ActiveStartupSuite packager: determinism, PE checks, rejections and the real archive."""
from contextlib import redirect_stderr, redirect_stdout
import configparser
import io
import json
import os
from pathlib import Path
import re
import struct
import sys
import tempfile
import unittest
from unittest import mock
import zipfile
import zlib

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from startup.suite import package_suite as suite  # noqa: E402

SUMMARY = ROOT / '.local/suitePhase1Trial/summary.json'
PUBLIC_SUMMARY = ROOT / 'verification/suitePhase1/readme-summary.json'
RESULTS = suite.RECEIPT.with_name('RESULTS.md')

SECTION_RVA, SECTION_RAW = 0x1000, 0x200
EAT = SECTION_RAW + 40  # file offset of AddressOfFunctions[0]; the export directory opens the section
SECTION_HEADER = 0x40 + 24 + 240  # file offset of the only section header in make_pe()


def make_pe(exports=suite.EXPORTS, *, machine=0x8664, magic=0x20B, characteristics=0x2022, extra=b'',
            export_size=None, virtual_size=None):
    """Minimal x64 PE32+ DLL with one .rdata section laid out like an MSVC export section:
    IMAGE_EXPORT_DIRECTORY, AddressOfFunctions, AddressOfNames, AddressOfNameOrdinals and the name
    strings (all inside the export data directory), then one byte of "code" per export outside it.
    VirtualSize is the unpadded content size; SizeOfRawData is rounded up to 0x200."""
    names = [name if isinstance(name, bytes) else name.encode() for name in exports]
    count = len(names)
    pointers_at = 40 + 4 * count
    ordinals_at = pointers_at + 4 * count
    strings, cursor = [], ordinals_at + 2 * count
    for name in names:
        strings.append(cursor)
        cursor += len(name) + 1
    code_at = cursor
    directory = struct.pack('<IIHHIIIIIII', 0, 0, 0, 0, 0, 1, count, count,
                            SECTION_RVA + 40, SECTION_RVA + pointers_at, SECTION_RVA + ordinals_at)
    body = (directory +
            b''.join(struct.pack('<I', SECTION_RVA + code_at + i) for i in range(count)) +
            b''.join(struct.pack('<I', SECTION_RVA + at) for at in strings) +
            b''.join(struct.pack('<H', i) for i in range(count)) +
            b''.join(name + b'\0' for name in names) + b'\xC3' * count + extra)
    content = len(body)
    body += b'\0' * (-len(body) % 0x200)
    optional = bytearray(240)
    struct.pack_into('<H', optional, 0, magic)
    struct.pack_into('<I', optional, 108, 16)
    struct.pack_into('<II', optional, 112, SECTION_RVA, code_at if export_size is None else export_size)
    section = struct.pack('<8sIIII16x', b'.rdata', content if virtual_size is None else virtual_size,
                          SECTION_RVA, len(body), SECTION_RAW)
    headers = (b'MZ' + b'\0' * 0x3A + struct.pack('<I', 0x40) + b'PE\0\0' +
               struct.pack('<HHIIIHH', machine, 1, 0, 0, 0, len(optional), characteristics) +
               bytes(optional) + section)
    return headers + b'\0' * (SECTION_RAW - len(headers)) + body


def export_layout(count=len(suite.EXPORTS)):
    """File offsets of the ordinal table and of the first name string in make_pe()."""
    ordinals = SECTION_RAW + 40 + 8 * count
    return ordinals, ordinals + 2 * count


def patched(data, offset, fmt, value):
    out = bytearray(data)
    struct.pack_into(fmt, out, offset, value)
    return bytes(out)


def pin(data):
    return suite.Pin(len(data), suite.digest(data))


def custom_zip(files, tweak=lambda info: None, comment=b''):
    """write_zip with a hook on every ZipInfo, for building archives the verifier must reject."""
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, 'w') as archive:
        for name in sorted(files):
            info = zipfile.ZipInfo(name, suite.ZIP_TIME)
            info.compress_type = zipfile.ZIP_DEFLATED
            info.create_system = 0
            info.external_attr = suite.ZIP_ATTR
            tweak(info)
            archive.writestr(info, files[name], compresslevel=suite.ZIP_LEVEL)
        archive.comment = comment
    return buffer.getvalue()


def deflate(data):
    """Raw deflate data exactly as zipfile writes it at ZIP_LEVEL."""
    compressor = zlib.compressobj(suite.ZIP_LEVEL, zlib.DEFLATED, -15)
    return compressor.compress(data) + compressor.flush()


def entry(name, data):
    return name, deflate(data), zlib.crc32(data), len(data)


def raw_zip(entries):
    """Lay out (name, raw deflate data, declared CRC, declared size) records the way write_zip does,
    for archives whose compressed data zipfile cannot be made to write."""
    time, date = suite.ZIP_DOS_TIME
    local, central = bytearray(), bytearray()
    for name, raw, crc, size in entries:
        encoded = name.encode('ascii')
        central += struct.pack('<4s4B4H3L5H2L', b'PK\x01\x02', 20, 0, 20, 0, 0, 8, time, date, crc, len(raw), size,
                               len(encoded), 0, 0, 0, 0, suite.ZIP_ATTR, len(local)) + encoded
        local += suite.LOCAL_HEADER.pack(b'PK\x03\x04', 20, 0, 8, time, date, crc, len(raw), size,
                                         len(encoded), 0) + encoded + raw
    return bytes(local + central + suite.END_RECORD.pack(b'PK\x05\x06', 0, 0, len(entries), len(entries),
                                                         len(central), len(local), 0))


def with_manifest(files):
    """Recompute manifest.json over the other entries, as someone tampering with the archive would."""
    files = {name: data for name, data in files.items() if name != suite.MANIFEST_ENTRY}
    files[suite.MANIFEST_ENTRY] = suite.manifest(files)
    return files


class Fixture(unittest.TestCase):
    def setUp(self):
        self.temp = Path(self.enterContext(tempfile.TemporaryDirectory(prefix='suite-package-')))
        self.build_dir = self.temp / 'build'
        self.build_dir.mkdir()

    def stage(self, dll=None, ini=None, repo=None):
        dll = make_pe() if dll is None else dll
        ini = suite.REPO_INI.read_bytes() if ini is None else ini
        repo_ini = self.temp / 'repo.ini'
        repo_ini.write_bytes(ini if repo is None else repo)
        (self.build_dir / 'ActiveStartupSuite.dll').write_bytes(dll)
        (self.build_dir / 'ActiveStartupSuite.ini').write_bytes(ini)
        return suite.Payload(dll=pin(dll), ini=pin(ini)), repo_ini

    def build(self, payload, repo_ini, tag='a'):
        return suite.build(self.build_dir, self.temp / f'dist-{tag}', self.temp / f'receipt-{tag}.json',
                           payload, repo_ini)

    def built_files(self, payload, repo_ini, tag='a'):
        target, _ = self.build(payload, repo_ini, tag)
        with zipfile.ZipFile(target) as archive:
            return {name: archive.read(name) for name in archive.namelist()}

    def valid_files(self):
        payload, repo_ini = self.stage()
        return self.built_files(payload, repo_ini), payload, repo_ini


class BetaPackage(Fixture):
    def test_separate_beta_manifest_and_docs(self):
        payload, ini = self.stage(ini=suite.BETA_INI.read_bytes())
        candidate = suite.Payload(payload.dll, payload.ini, suite.BETA_VERSION)
        target, receipt = self.build(candidate, ini)
        self.assertEqual(receipt['version'], suite.BETA_VERSION)
        self.assertIn(suite.BETA_VERSION, target.name)
        self.assertEqual(suite.verify_file(target, candidate, ini)['sha256'], receipt['sha256'])
        with self.assertRaises(suite.PackageError):
            suite.verify_file(target, payload, ini)
        files = suite.read_archive(target.read_bytes())
        self.assertIn(b'ReuseFileAttributes=1', files[suite.INI_ENTRY])
        self.assertIn(b'AuditFileAttributes=0', files[suite.INI_ENTRY])
        self.assertIn(b'[OarProjects]', files[suite.README_ENTRY])
        self.assertIn(suite.BETA_VERSION.encode(), files[suite.NOTICES_ENTRY])
        self.assertEqual(suite.digest(files[suite.INI_ENTRY]), suite.BETA.ini.sha256)

    def test_beta2_defaults_and_identity(self):
        config = configparser.ConfigParser()
        config.read(suite.BETA_INI, encoding='ascii')
        before = {section: dict(config[section]) for section in config}
        config.read(suite.BETA2_INI, encoding='ascii')
        self.assertEqual({k:dict(config[k]) for k in before}, before)
        self.assertEqual(set(config)-set(before), {'KidTrial','FclCompletion','OarBatch'})
        isolated = configparser.ConfigParser()
        isolated.read(suite.BETA2_INI, encoding='ascii')
        self.assertEqual(dict(isolated), dict(config))
        self.assertEqual(len(isolated.sections()), 17)
        for section in isolated.sections():
            self.assertTrue(isolated.getboolean(section, 'Enabled'))
            self.assertFalse(isolated.getboolean(section, 'Audit', fallback=False))
        self.assertFalse(isolated.getboolean('OarBatch', 'VerifyEnd'))
        suite.check_pin(suite.BETA2_INI.read_bytes(), suite.BETA2.ini, 'Beta2.ini')
        self.assertNotEqual(suite.BETA.dll, suite.BETA2.dll)
        self.assertNotEqual(suite.BETA_RECEIPT, suite.BETA2_RECEIPT)

    def test_beta2_package_isolated_and_reproducible(self):
        fake, ini = self.stage(ini=suite.BETA2_INI.read_bytes())
        candidate = suite.Payload(fake.dll, fake.ini, suite.BETA2_VERSION)
        target, receipt = self.build(candidate, ini)
        self.assertIn('v1.2.0-beta.2-', target.name)
        self.assertEqual(target.read_bytes(), suite.assemble(self.build_dir, candidate, ini)[0])
        files = suite.read_archive(target.read_bytes())
        self.assertEqual(set(files), set(suite.ENTRIES))
        self.assertIn(b'Beta 2', files[suite.README_ENTRY])
        self.assertIn(b'KidLoops.asm', files[suite.NOTICES_ENTRY])
        self.assertIn(b'MinHook', files[suite.NOTICES_ENTRY])
        self.assertEqual(suite.verify_file(target, candidate, ini)['sha256'], receipt['sha256'])
        with self.assertRaises(suite.PackageError):
            suite.verify_file(target, suite.Payload(fake.dll, fake.ini, suite.BETA_VERSION), ini)
        with redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
            suite.main(['--beta1', '--beta2', 'verify', str(target)])

    def test_beta2_rejects_experiments_and_extra_exports(self):
        for dll in (make_pe(extra=b'GlobalLocations'), make_pe(extra=b'WheelerPixels'),
                    make_pe(extra=b'MasterSize'), make_pe(extra='OverlapStudy'.encode('utf-16le')),
                    make_pe(exports=suite.EXPORTS+('Unexpected',))):
            fake, ini = self.stage(dll=dll, ini=suite.BETA2_INI.read_bytes())
            with self.assertRaises(suite.PackageError):
                self.build(suite.Payload(fake.dll, fake.ini, suite.BETA2_VERSION), ini)

    def test_beta_rejects_build_paths(self):
        for encoding in ('utf-8', 'utf-16-le'):
            self.assertFalse(suite.has_build_path('https://example.org/project\0'.encode(encoding)))
            dll = make_pe(extra='C:\\private\\폴더\\plugin.pdb\0'.encode(encoding))
            payload, ini = self.stage(dll=dll, ini=suite.BETA_INI.read_bytes())
            with self.assertRaisesRegex(suite.PackageError, 'absolute build path'):
                self.build(suite.Payload(payload.dll, payload.ini, suite.BETA_VERSION), ini)


class Beta2Release(unittest.TestCase):
    def test_release_receipt_and_default_cli(self):
        record = json.loads(suite.BETA2_RECEIPT.read_bytes())
        self.assertEqual(record['version'], suite.BETA2_VERSION)
        self.assertEqual(record['dll']['sha256'], suite.BETA2.dll.sha256)
        self.assertEqual(record['ini']['sha256'], suite.BETA2.ini.sha256)
        path = suite.DIST / record['archive']
        if not path.is_file():
            self.skipTest('local release archive absent')
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            self.assertEqual(suite.main(['--beta2', 'verify']), 0)
        self.assertEqual(json.loads(out.getvalue())['sha256'], record['sha256'])
        with self.assertRaises(suite.PackageError):
            suite.verify_file(path, suite.BETA, suite.BETA_INI)

    def test_beta2_replay_order_and_world(self):
        from startup.suite.compare_beta2 import compare, REPORT
        record = json.loads(REPORT.read_bytes())
        rows = record['runs']
        self.assertEqual(compare(rows), record)
        with self.assertRaises(ValueError):
            compare(rows[::-1])
        rows[3]['fingerprints']['player']['sha256'] = ''
        with self.assertRaises(ValueError):
            compare(rows)


class Determinism(Fixture):
    def test_two_builds_are_byte_identical(self):
        payload, repo_ini = self.stage()
        first, receipt_a = self.build(payload, repo_ini, 'a')
        second, receipt_b = self.build(payload, repo_ini, 'b')
        self.assertEqual(first.read_bytes(), second.read_bytes())
        self.assertEqual(first.name, second.name)
        self.assertEqual(first.name, suite.PREFIX + suite.digest(first.read_bytes())[:10] + '.zip')
        self.assertEqual(receipt_a, receipt_b)
        self.assertEqual((self.temp / 'receipt-a.json').read_bytes(), (self.temp / 'receipt-b.json').read_bytes())

    def test_rebuild_into_same_folder_keeps_archive(self):
        payload, repo_ini = self.stage()
        first, _ = self.build(payload, repo_ini)
        before = first.read_bytes()
        again, _ = self.build(payload, repo_ini)
        self.assertEqual(again, first)
        self.assertEqual(again.read_bytes(), before)
        self.assertEqual(sorted(p.name for p in first.parent.iterdir()), [first.name])

    def test_archive_is_a_data_root_whitelist(self):
        payload, repo_ini = self.stage()
        target, receipt = self.build(payload, repo_ini)
        with zipfile.ZipFile(target) as archive:
            infos = archive.infolist()
            self.assertEqual([i.filename for i in infos], list(suite.ENTRIES))
            for info in infos:
                self.assertEqual(info.compress_type, zipfile.ZIP_DEFLATED)
                self.assertEqual(info.date_time, suite.ZIP_TIME)
                self.assertTrue(info.orig_filename.isascii())
            for name in (suite.README_ENTRY, suite.NOTICES_ENTRY, suite.MANIFEST_ENTRY):
                archive.read(name).decode('utf-8')
            self.assertEqual(archive.read(suite.DLL_ENTRY), (self.build_dir / 'ActiveStartupSuite.dll').read_bytes())
            self.assertEqual(archive.read(suite.INI_ENTRY), suite.REPO_INI.read_bytes())
            self.assertEqual(archive.read(suite.README_ENTRY), suite.readme())
            self.assertEqual(archive.read(suite.NOTICES_ENTRY), suite.notices())
            doc = json.loads(archive.read(suite.MANIFEST_ENTRY))
        self.assertEqual((doc['version'], doc['runtime'], doc['install_root']), ('1.1.0', '1.6.1170', 'Data'))
        self.assertEqual([row['path'] for row in doc['files']],
                         [name for name in suite.ENTRIES if name != suite.MANIFEST_ENTRY])
        self.assertEqual(receipt['dll']['exports'], list(suite.EXPORTS))

    def test_write_zip_stores_dos_archive_attribute(self):
        files, _, _ = self.valid_files()
        body = suite.write_zip(files)
        self.assertEqual(custom_zip(files), body)  # the helper used by the rejection tests is faithful
        with zipfile.ZipFile(io.BytesIO(body)) as archive:
            for info in archive.infolist():
                with self.subTest(info.filename):
                    self.assertEqual((info.create_system, info.external_attr, info.extra, info.flag_bits),
                                     (0, 0x20, b'', 0))
            self.assertEqual(archive.comment, b'')
        self.assertEqual(body[:4], b'PK\x03\x04')

    def test_failed_write_leaves_no_temporary_file(self):
        target = self.temp / 'out' / 'x.zip'
        with mock.patch.object(suite.os, 'replace', side_effect=OSError('simulated')):
            with self.assertRaises(OSError):
                suite.write_bytes(target, b'data')
        self.assertEqual(list(target.parent.iterdir()), [])
        suite.write_bytes(target, b'data')
        self.assertEqual([p.name for p in target.parent.iterdir()], ['x.zip'])

    def test_failed_cleanup_does_not_hide_the_write_error(self):
        target = self.temp / 'out' / 'y.zip'
        with mock.patch.object(suite.os, 'replace', side_effect=OSError('simulated')), \
                mock.patch.object(Path, 'unlink', side_effect=PermissionError('temporary file locked')):
            with self.assertRaisesRegex(OSError, 'simulated') as caught:
                suite.write_bytes(target, b'data')
        self.assertNotIsInstance(caught.exception, PermissionError)
        self.assertFalse(target.exists())


class PeExports(unittest.TestCase):
    def test_valid_dll_lists_three_exports(self):
        self.assertEqual(suite.pe_exports(make_pe()), list(suite.EXPORTS))

    def test_missing_export_is_rejected(self):
        dll = make_pe(suite.EXPORTS[:2])
        with self.assertRaisesRegex(suite.PackageError, 'lacks exports: SKSEPlugin_Version'):
            suite.check_dll(dll, pin(dll))

    def test_non_pe_inputs_are_rejected(self):
        cases = (
            ('missing MZ header', b'not a portable executable' * 4),
            ('missing PE signature', b'MZ' + b'\0' * 0x3A + struct.pack('<I', 0x40) + b'XX\0\0' + b'\0' * 300),
            ('not an x64 image', make_pe(machine=0x14C)),
            ('not a DLL', make_pe(characteristics=0x0022)),
            (r'not a PE32\+ image', make_pe(magic=0x10B)),
            ('section raw data outside the file', make_pe()[:0x180]),
        )
        for message, data in cases:
            with self.subTest(message), self.assertRaisesRegex(suite.PackageError, message):
                suite.pe_exports(data)

    def test_malformed_export_tables_are_rejected(self):
        count = len(suite.EXPORTS)
        ordinals, first_name = export_layout()
        forwarder = SECTION_RVA + first_name - SECTION_RAW  # an RVA inside the export data directory
        cases = (
            ('smaller than IMAGE_EXPORT_DIRECTORY', make_pe(export_size=39)),
            ('is a forwarder', patched(make_pe(), EAT, '<I', forwarder)),
            ('null address', patched(make_pe(), EAT + 4, '<I', 0)),
            ('not mapped by any section', patched(make_pe(), EAT + 8, '<I', 0x7FFF0000)),
            ('outside the 3-entry address table', patched(make_pe(), ordinals + 2, '<H', count)),
            ('non-ASCII export name', make_pe((b'SKSEPlugin_Load', b'SKSEPlugin_Qu\xe9ry', b'SKSEPlugin_Version'))),
            ('ascending ASCII order', make_pe(tuple(reversed(suite.EXPORTS)))),
            ('ascending ASCII order', make_pe(('SKSEPlugin_Load', 'SKSEPlugin_Load', 'SKSEPlugin_Query'))),
            ('implausible export counts', patched(make_pe(), SECTION_RAW + 20, '<I', 5000)),
        )
        for message, data in cases:
            with self.subTest(message), self.assertRaisesRegex(suite.PackageError, message):
                suite.pe_exports(data)

    def test_non_ascii_name_raises_package_error_not_unicode_error(self):
        dll = make_pe((b'SKSEPlugin_\xffLoad',) + suite.EXPORTS[1:])
        with self.assertRaises(suite.PackageError) as caught:
            suite.check_dll(dll, pin(dll))
        self.assertNotIsInstance(caught.exception, UnicodeError)
        self.assertIn('non-ASCII', str(caught.exception))

    def test_rva_in_file_alignment_padding_is_rejected(self):
        pe = make_pe()
        virtual_size, _, raw_size = struct.unpack_from('<III', pe, SECTION_HEADER + 8)
        self.assertLess(virtual_size, raw_size)
        padding = SECTION_RVA + virtual_size  # the file has bytes here, but the loader maps zeros
        with self.assertRaisesRegex(suite.PackageError, 'not mapped by any section'):
            suite.pe_exports(patched(pe, EAT, '<I', padding))
        # Name strings past VirtualSize are rejected even though the file holds them.
        _, first_name = export_layout()
        short = first_name - SECTION_RAW
        with self.assertRaisesRegex(suite.PackageError, 'not mapped by any section'):
            suite.pe_exports(make_pe(export_size=short, virtual_size=short))
        # The same layout is accepted when VirtualSize covers it.
        self.assertEqual(suite.pe_exports(make_pe(export_size=short)), list(suite.EXPORTS))

    def test_forbidden_strings_in_either_encoding(self):
        for marker in (b'SkyrimStartupFastFind.FAST', '.audit'.encode('utf-16-le'), b'xStartupScany'):
            dll = make_pe(extra=marker)
            with self.subTest(marker=marker), self.assertRaisesRegex(suite.PackageError, 'forbidden strings'):
                suite.check_dll(dll, pin(dll))

    def test_pin_mismatch_is_rejected(self):
        dll = make_pe()
        with self.assertRaisesRegex(suite.PackageError, 'SHA-256'):
            suite.check_dll(dll, suite.Pin(len(dll), '0' * 64))

    def test_real_dll_exports(self):
        path = suite.default_build_dir() / 'ActiveStartupSuite.dll'
        if not path.is_file():
            self.skipTest(f'{path} not present')
        data = path.read_bytes()
        self.assertEqual(suite.check_dll(data, suite.Payload().dll), list(suite.EXPORTS))


class Rejections(Fixture):
    def test_ini_differing_from_repository_is_rejected(self):
        payload, repo_ini = self.stage(repo=suite.REPO_INI.read_bytes().replace(b'Enabled=1', b'Enabled=0', 1))
        with self.assertRaisesRegex(suite.PackageError, 'INI differs'):
            self.build(payload, repo_ini)
        self.assertFalse((self.temp / 'dist-a').exists())

    def test_missing_build_output_is_rejected(self):
        payload, repo_ini = self.stage()
        (self.build_dir / 'ActiveStartupSuite.ini').unlink()
        with self.assertRaisesRegex(suite.PackageError, 'missing build output'):
            self.build(payload, repo_ini)

    def test_tampered_entry_fails_manifest(self):
        files, payload, repo_ini = self.valid_files()
        files[suite.README_ENTRY] += b'\nappended\n'
        with self.assertRaisesRegex(suite.PackageError, 'manifest size mismatch'):
            suite.verify_archive(suite.write_zip(files), payload, repo_ini)
        files, payload, repo_ini = self.valid_files()
        notices = files[suite.NOTICES_ENTRY]
        files[suite.NOTICES_ENTRY] = notices[:-2] + b'X\n'
        with self.assertRaisesRegex(suite.PackageError, 'manifest SHA-256 mismatch'):
            suite.verify_archive(suite.write_zip(files), payload, repo_ini)

    def test_edited_documents_are_rejected_even_with_recomputed_manifest(self):
        for name, original in ((suite.README_ENTRY, suite.readme()), (suite.NOTICES_ENTRY, suite.notices())):
            files, payload, repo_ini = self.valid_files()
            files[name] = files[name].replace(b'GPL-3.0', b'MIT', 1)
            self.assertNotEqual(files[name], original)
            body = suite.write_zip(with_manifest(files))
            with self.subTest(name), self.assertRaisesRegex(suite.PackageError, 'differs from the document'):
                suite.verify_archive(body, payload, repo_ini)

    def test_non_canonical_manifest_is_rejected(self):
        files, payload, repo_ini = self.valid_files()
        files[suite.MANIFEST_ENTRY] = json.dumps(json.loads(files[suite.MANIFEST_ENTRY])).encode()
        suite.check_manifest(files)  # same content, so only the byte comparison can catch it
        with self.assertRaisesRegex(suite.PackageError, 'not the canonical manifest'):
            suite.verify_archive(suite.write_zip(files), payload, repo_ini)

    def test_manifest_schema_types_and_extra_keys_are_rejected(self):
        def edited(change):
            files, payload, repo_ini = self.valid_files()
            doc = json.loads(files[suite.MANIFEST_ENTRY])
            change(doc)
            files[suite.MANIFEST_ENTRY] = (json.dumps(doc, indent=2) + '\n').encode()
            return suite.write_zip(files), payload, repo_ini
        cases = (
            ('schema True', lambda doc: doc.update(schema=True)),
            ('schema 1.0', lambda doc: doc.update(schema=1.0)),
            ('manifest keys', lambda doc: doc.update(note='extra')),
            ('manifest keys', lambda doc: doc.pop('skse')),
            ('manifest files malformed', lambda doc: doc['files'][0].update(mode='0644')),
            ('manifest size mismatch', lambda doc: doc['files'][3].update(size=True)),
        )
        for message, change in cases:
            body, payload, repo_ini = edited(change)
            with self.subTest(message), self.assertRaisesRegex(suite.PackageError, message):
                suite.verify_archive(body, payload, repo_ini)

    def test_manifest_size_must_be_an_integer_even_when_equal(self):
        # 658.0 == 658 and True == 1 (with a 1-byte INI fixture), so only is_int() can reject these.
        for label, ini, convert in (('float', None, float), ('bool', b'x', lambda size: True)):
            payload, repo_ini = self.stage(ini=ini)
            files = self.built_files(payload, repo_ini, label)
            doc = json.loads(files[suite.MANIFEST_ENTRY])
            row = doc['files'][3]
            self.assertEqual(row['path'], suite.INI_ENTRY)
            row['size'] = convert(row['size'])
            self.assertEqual(row['size'], len(files[suite.INI_ENTRY]))
            files = dict(files, **{suite.MANIFEST_ENTRY: (json.dumps(doc, indent=2) + '\n').encode()})
            with self.subTest(label), self.assertRaisesRegex(suite.PackageError, 'manifest size mismatch'):
                suite.check_manifest(files)
            with self.subTest(label), self.assertRaisesRegex(suite.PackageError, 'manifest size mismatch'):
                suite.verify_archive(suite.write_zip(files), payload, repo_ini)

    def test_manifest_parser_errors_become_package_errors(self):
        files, _, _ = self.valid_files()
        for label, data in (('deep nesting', b'[' * 200_000 + b']' * 200_000),  # RecursionError
                            ('huge integer', b'1' * 5000),                      # ValueError (digit limit)
                            ('not UTF-8', b'{"a": "\xff"}'),
                            ('syntax', b'{"a": 1,}')):
            files[suite.MANIFEST_ENTRY] = data
            with self.subTest(label), self.assertRaisesRegex(suite.PackageError, 'manifest is not JSON'):
                suite.check_manifest(files)

    def test_tampered_manifest_hash_is_rejected(self):
        files, payload, repo_ini = self.valid_files()
        doc = json.loads(files[suite.MANIFEST_ENTRY])
        doc['files'][-1]['sha256'] = '0' * 64
        files[suite.MANIFEST_ENTRY] = json.dumps(doc).encode()
        with self.assertRaisesRegex(suite.PackageError, 'manifest SHA-256 mismatch'):
            suite.verify_archive(suite.write_zip(files), payload, repo_ini)

    def test_swapped_binary_is_rejected_even_with_matching_manifest(self):
        files, payload, repo_ini = self.valid_files()
        files[suite.DLL_ENTRY] = make_pe(extra=b'patched')
        with self.assertRaisesRegex(suite.PackageError, 'DLL SHA-256 .* != pinned'):
            suite.verify_archive(suite.write_zip(with_manifest(files)), payload, repo_ini)

    def test_forbidden_names_and_path_escape_are_rejected(self):
        cases = {
            'SKSE/Plugins/helper.py': 'blocked file type',
            'Data/start.cmd': 'blocked file type',
            'Install.ps1': 'blocked file type',
            'SKSE/Plugins/SkyrimStartupFastFind.fast': 'blocked file type',
            'SKSE/Plugins/StartupFontCache.audit': 'blocked file type',
            'SKSE/Plugins/usvfs_x64.dll': 'third-party DLL',
            '../escape.txt': 'path escape',
            'SKSE/../../escape.txt': 'path escape',
            'SKSE//Plugins/x.txt': 'path escape',
            '/absolute.txt': 'unsafe entry path',
            'C:/drive.txt': 'unsafe entry path',
            'SKSE/Plugins/ActiveStartupSuite.d\u0131ll': 'unsafe entry path',
            'SKSE/Plugins/extra.txt': 'unexpected entry',
        }
        for name, message in cases.items():
            files, payload, repo_ini = self.valid_files()
            files[name] = b'x'
            with self.subTest(name), self.assertRaisesRegex(suite.PackageError, message):
                suite.verify_archive(suite.write_zip(files), payload, repo_ini)

    def test_raw_backslash_name_is_rejected(self):
        # zipfile turns '\\' into '/' when writing on Windows, so patch the stored name bytes.
        files, payload, repo_ini = self.valid_files()
        files['SKSE/Plugins/x.txt'] = b'x'
        body = suite.write_zip(files).replace(b'SKSE/Plugins/x.txt', b'SKSE\\Plugins\\x.txt')
        with self.assertRaisesRegex(suite.PackageError, 'unsafe entry path'):
            suite.verify_archive(body, payload, repo_ini)

    def test_missing_entry_and_non_zip_are_rejected(self):
        files, payload, repo_ini = self.valid_files()
        files.pop(suite.INI_ENTRY)
        with self.assertRaisesRegex(suite.PackageError, 'entries'):
            suite.verify_archive(suite.write_zip(files), payload, repo_ini)
        with self.assertRaisesRegex(suite.PackageError, 'not a ZIP'):
            suite.verify_archive(b'PK not really', payload, repo_ini)
        with self.assertRaisesRegex(suite.PackageError, 'not a ZIP'):
            suite.verify_archive(b'PK\x03\x04' + b'\0' * 64, payload, repo_ini)

    def test_extra_bytes_around_the_archive_are_rejected(self):
        files, payload, repo_ini = self.valid_files()
        body = suite.write_zip(files)
        suite.verify_archive(body, payload, repo_ini)
        with zipfile.ZipFile(io.BytesIO(b'MZ' + body)) as polyglot:  # zipfile itself accepts this
            self.assertIsNone(polyglot.testzip())
        cases = (
            ('leading bytes', b'MZ' + body),
            ('leading bytes', b'\0' * 512 + body),
            ('trailing bytes', body + b'\0'),
            ('comment', custom_zip(files, comment=b'run me')),
        )
        for message, data in cases:
            with self.subTest(message), self.assertRaisesRegex(suite.PackageError, message):
                suite.verify_archive(data, payload, repo_ini)

    def test_unexpected_entry_metadata_is_rejected(self):
        files, payload, repo_ini = self.valid_files()

        def attributes(system, external):
            def tweak(info):
                info.create_system, info.external_attr = system, external
            return tweak
        cases = (
            ('symbolic link', attributes(3, (0o120777 << 16) | 0x20), 'file attributes'),
            ('unix mode', attributes(3, 0o100644 << 16), 'file attributes'),
            ('executable bit', attributes(0, (0o755 << 16) | 0x20), 'file attributes'),
            ('read-only', attributes(0, 0x21), 'file attributes'),
            ('directory', attributes(0, 0x10), 'file attributes'),
            ('zero', attributes(0, 0), 'file attributes'),  # zipfile writes 0o600 << 16 instead
            ('extra field', lambda info: setattr(info, 'extra', b'UT\x05\x00\x01\x00\x00\x00\x00'), 'extra field'),
            ('entry comment', lambda info: setattr(info, 'comment', b'note'), 'comment'),
            ('stored', lambda info: setattr(info, 'compress_type', zipfile.ZIP_STORED), 'not deflated'),
        )
        for label, tweak, message in cases:
            with self.subTest(label), self.assertRaisesRegex(suite.PackageError, message):
                suite.verify_archive(custom_zip(files, tweak), payload, repo_ini)

    def test_corrupt_deflate_stream_raises_package_error(self):
        files, payload, repo_ini = self.valid_files()
        body = bytearray(suite.write_zip(files))
        self.assertEqual(suite.ENTRIES[0], suite.README_ENTRY)
        body[30 + len(suite.README_ENTRY)] = 0xFF  # BFINAL=1, BTYPE=11 (reserved): zlib.error
        with self.assertRaisesRegex(suite.PackageError, 'corrupt entry data: error'):
            suite.verify_archive(bytes(body), payload, repo_ini)

    def test_raw_zip_helper_matches_write_zip(self):
        files, payload, repo_ini = self.valid_files()
        body = raw_zip([entry(name, files[name]) for name in sorted(files)])
        self.assertEqual(body, suite.write_zip(files))
        suite.verify_archive(body, payload, repo_ini)

    def test_forged_declared_size_is_rejected_with_bounded_output(self):
        """A 1 GiB stream of zeros declared as 1 MiB, with the CRC of its first 1 MiB."""
        files, payload, repo_ini = self.valid_files()
        compressor = zlib.compressobj(suite.ZIP_LEVEL, zlib.DEFLATED, -15)
        segment = compressor.compress(bytes(1 << 20)) + compressor.flush(zlib.Z_FULL_FLUSH)  # byte-aligned
        final = zlib.compressobj(suite.ZIP_LEVEL, zlib.DEFLATED, -15).flush()  # empty final block
        self.assertEqual(zlib.decompress(segment * 3 + final, -15), bytes(3 << 20))
        bomb = segment * 1024 + final
        declared = 1 << 20
        self.assertLessEqual(len(bomb), suite.MAX_ENTRY_SIZE)
        entries = [entry(name, files[name]) for name in sorted(files)]
        self.assertEqual(entries[0][0], suite.README_ENTRY)
        entries[0] = (suite.README_ENTRY, bomb, zlib.crc32(bytes(declared)), declared)
        produced, real = [], zlib.decompressobj

        class Spy:
            def __init__(self, *args):
                self.inner = real(*args)

            def decompress(self, data, max_length=0):
                out = self.inner.decompress(data, max_length)
                produced.append(len(out))
                return out

            def __getattr__(self, name):
                return getattr(self.inner, name)
        with mock.patch.object(suite.zlib, 'decompressobj', Spy), \
                self.assertRaisesRegex(suite.PackageError, 'inflates to more than its declared 1048576 bytes'):
            suite.verify_archive(raw_zip(entries), payload, repo_ini)
        self.assertEqual(produced, [declared + 1])

    def test_bytes_after_the_deflate_stream_are_rejected(self):
        files, payload, repo_ini = self.valid_files()
        data = files[suite.README_ENTRY]
        _, raw, crc, size = entry(suite.README_ENTRY, data)
        open_ended = zlib.compressobj(suite.ZIP_LEVEL, zlib.DEFLATED, -15)
        open_ended = open_ended.compress(data) + open_ended.flush(zlib.Z_SYNC_FLUSH)  # no BFINAL block
        cases = (
            ('bytes after the end of its deflate stream', raw + b'\0\0\0\0', crc, size),
            ('bytes after the end of its deflate stream', raw + deflate(b''), crc, size),
            ('does not end within its compressed data', open_ended, crc, size),
            (f'inflates to {size} bytes, not its declared {size + 1}', raw, crc, size + 1),
            ('CRC mismatch', raw, crc ^ 1, size),
        )
        for message, raw_data, declared_crc, declared_size in cases:
            entries = [entry(name, files[name]) for name in sorted(files)]
            entries[0] = (suite.README_ENTRY, raw_data, declared_crc, declared_size)
            body = raw_zip(entries)
            with self.subTest(message), self.assertRaisesRegex(suite.PackageError, message):
                suite.verify_archive(body, payload, repo_ini)

    def test_layout_rejects_zip64_records_header_times_and_large_compressed_data(self):
        files, payload, repo_ini = self.valid_files()
        body = suite.write_zip(files)
        end = len(body) - suite.END_RECORD.size
        *head, cd_size, cd_offset, comment = suite.END_RECORD.unpack_from(body, end)
        count = len(files)
        # ZIP64 end record and locator between the central directory and the end record. zipfile
        # follows them and still opens the archive; the end record's size is grown to cover them.
        zip64 = struct.pack('<4sQ2H2L4Q', b'PK\x06\x06', 44, 45, 45, 0, 0, count, count, cd_size, cd_offset)
        locator = struct.pack('<4sLQL', b'PK\x06\x07', 0, end, 1)
        forged = (body[:end] + zip64 + locator +
                  suite.END_RECORD.pack(*head, cd_size + len(zip64) + len(locator), cd_offset, comment))
        with zipfile.ZipFile(io.BytesIO(forged)) as archive:
            self.assertEqual(archive.namelist(), list(suite.ENTRIES))
        # The local header of the first entry carries 2026-12-15 00:00:02 instead of 00:00:00.
        retimed = patched(body, 10, '<H', suite.ZIP_DOS_TIME[0] + 1)
        entries = [entry(name, files[name]) for name in sorted(files)]
        name, raw, crc, size = entries[0]
        entries[0] = (name, raw + bytes(suite.MAX_ENTRY_SIZE), crc, size)
        cases = (('ZIP64 or extra data', forged),
                 ('local header time', retimed),
                 ('compressed bytes, over the 4194304-byte entry limit', raw_zip(entries)))
        for message, data in cases:
            with self.subTest(message), self.assertRaisesRegex(suite.PackageError, message):
                suite.verify_archive(data, payload, repo_ini)

    def test_oversized_entries_are_rejected_before_decompression(self):
        files, payload, repo_ini = self.valid_files()
        big = dict(files)
        big[suite.README_ENTRY] = b'\0' * (suite.MAX_ENTRY_SIZE + 1)
        bigger = dict(files)
        bigger[suite.README_ENTRY] = bigger[suite.NOTICES_ENTRY] = b'\0' * suite.MAX_ENTRY_SIZE
        refuse = AssertionError('entry data was read before the size checks')
        for message, data in (('entry limit', big), ('in total', bigger)):
            body = suite.write_zip(data)
            self.assertLess(len(body), 64 << 10)
            with self.subTest(message), mock.patch.object(zipfile.ZipFile, 'open', side_effect=refuse), \
                    mock.patch.object(suite.zlib, 'decompressobj', side_effect=refuse), \
                    self.assertRaisesRegex(suite.PackageError, message):
                suite.verify_archive(body, payload, repo_ini)

    def test_renamed_archive_is_rejected(self):
        payload, repo_ini = self.stage()
        target, _ = self.build(payload, repo_ini)
        renamed = target.with_name(suite.PREFIX + '0000000000.zip')
        renamed.write_bytes(target.read_bytes())
        with self.assertRaisesRegex(suite.PackageError, 'does not match its SHA-256'):
            suite.verify_file(renamed, payload, repo_ini)
        self.assertEqual(suite.verify_file(target, payload, repo_ini)['archive'], target.name)

    def test_oversized_archive_file_is_rejected_before_reading(self):
        payload, repo_ini = self.stage()
        target, _ = self.build(payload, repo_ini)
        big = self.temp / 'big.zip'
        big.write_bytes(target.read_bytes() + bytes(suite.MAX_TOTAL_SIZE))
        with mock.patch.object(Path, 'read_bytes', side_effect=AssertionError('file was read')), \
                self.assertRaisesRegex(suite.PackageError, 'over the 8388608-byte limit'):
            suite.verify_file(big, payload, repo_ini)


class Documents(unittest.TestCase):
    def test_notices_carry_every_vendored_license(self):
        text = suite.notices()
        for entry in suite.LICENSES:
            body = suite.license_text(entry).rstrip(b'\n')
            self.assertIn(body, text, entry.file)
        for phrase in (b'CommonLibSSE-NG v12.1.0', b'GPL-3.0-or-later', b'MinHook v1.3.4', b'spdlog v1.16.0',
                       b'Hacker Disassembler Engine 64'):
            self.assertIn(phrase, text)

    def test_notices_state_modification_and_corresponding_source(self):
        text = suite.notices().decode()
        self.assertTrue(text.startswith(f'ActiveStartupSuite {suite.VERSION} - third-party notices\n'))
        header = text.split('\n' + '=' * 80, 1)[0]
        for phrase in ('.rdata', 'REL::kLicenseNotice', 'src/REL/Module.cpp', 'no .rsrc section',
                       'GPL-3.0 section 5(a)', 'src/SKSE/Trampoline.cpp', 'startup/combo/prepare-optional.ps1',
                       'startup/combo/OptionalStorage.h', 'ActiveStartupSuite.Optional.obj',
                       'Trampoline::create', 'Trampoline::write_5branch', 'GPL-3.0 section 6',
                       'Corresponding Source', '#include "SKSE/Impl/PCH.h"', 'thread_local',
                       'startup::bridge::request', 'startup::bridge::supportsLocalRoute', 'startup::bridge::reserve',
                       'startup/BuildRoot.ps1', 'buffer.c, hook.c and trampoline.c', 'spdlog v1.16.0 source',
                       'SPDLOG_USE_STD_FORMAT', 'SPDLOG_WCHAR_TO_UTF8_SUPPORT', 'wchar_filenames off'):
            self.assertIn(phrase, header, phrase)
        self.assertNotIn('differs from the original in two places', text)
        self.assertNotIn('version resource carries', text)
        self.assertIn(f'"{suite.COMMONLIB_NOTICE}"', ' '.join(header.split()))

    def test_notices_match_the_real_dll(self):
        # CI checks the notices of the published DLL separately from the legacy DLL pin.
        path = Path(os.environ.get('SKYRIM_RELEASE_DLL', suite.default_build_dir() / 'ActiveStartupSuite.dll'))
        if not path.is_file():
            self.skipTest(f'{path} not present')
        data = path.read_bytes()
        at = data.find(suite.COMMONLIB_NOTICE.encode() + b'\0')
        self.assertGreater(at, 0)
        pe = struct.unpack_from('<I', data, 0x3C)[0]
        optional_size = struct.unpack_from('<H', data, pe + 20)[0]
        self.assertEqual(struct.unpack_from('<II', data, pe + 24 + 112 + 16), (0, 0))  # no resource directory
        table = pe + 24 + optional_size
        sections = {}
        for i in range(struct.unpack_from('<H', data, pe + 6)[0]):
            name = data[table + 40 * i:table + 40 * i + 8].rstrip(b'\0').decode()
            raw_size, raw_pointer = struct.unpack_from('<II', data, table + 40 * i + 16)
            sections[name] = (raw_pointer, raw_pointer + raw_size)
        self.assertNotIn('.rsrc', sections)
        start, end = sections['.rdata']
        self.assertTrue(start <= at < end)

    def test_vendored_licenses_match_build_trees(self):
        commonlib = Path(os.environ.get('COMMONLIBSSE_ROOT') or
                         'G:/skyrim project/스림 스크립트 개선 모드/lib/commonlibsse-ng')
        # releasedbg -> x64 -> windows -> native, which holds the xmake .gens tree
        minhook = (suite.default_build_dir().parents[2] /
                   '.gens/commonlibsse-ng/windows/x64/releasedbg/minhook-v1.3.4/minhook-1.3.4/LICENSE.txt')
        upstream = {'CommonLibSSE-NG-COPYING.txt': commonlib / 'COPYING.txt',
                    'CommonLibSSE-NG-EXCEPTIONS.md': commonlib / 'EXCEPTIONS.md',
                    'CommonLibSSE-NG-LICENSE-MIT.txt': commonlib / 'licenses/LICENSE-MIT.txt',
                    'MinHook-LICENSE.txt': minhook}
        present = {name: path.is_file() for name, path in upstream.items()}
        if not any(present.values()):
            self.skipTest('build trees not present')
        missing = [name for name, found in present.items() if not found]
        self.assertFalse(missing, f'partial build trees, missing upstream texts for {missing}')
        for name, path in upstream.items():
            vendored = suite.text_bytes((suite.LICENSE_DIR / name).read_bytes())
            self.assertEqual(vendored, suite.text_bytes(path.read_bytes()), name)

    def test_readme_covers_modules_legacy_files_and_requirements(self):
        text = suite.readme().decode()
        config = (suite.SUITE / 'SuiteConfig.h').read_text(encoding='utf-8')
        names = config.split('moduleNames[]', 1)[1].split('};', 1)[0]
        engine, = re.findall(r'#ifdef STARTUP_ENGINE_TRIAL(.*?)#endif', names, flags=re.S)
        self.assertEqual(re.findall(r'"(\w+)"', engine), ['GlobalLocations', 'MasterSize'])
        probe, = re.findall(r'#ifdef STARTUP_RACE_PROBE(.*?)#endif', names, flags=re.S)
        self.assertEqual(re.findall(r'"(\w+)"', probe), ['RaceModelProbe'])
        archive, = re.findall(r'#ifdef STARTUP_ARCHIVE_TRIAL(.*?)#endif', names, flags=re.S)
        self.assertEqual(re.findall(r'"(\w+)"', archive), ['ArchivePrefetch'])
        (scan, length), = re.findall(r'#ifdef STARTUP_OAR_NAME_SCAN(.*?)#elif defined\(STARTUP_OAR_LENGTH\)(.*?)#endif',
                                     names, flags=re.S)
        walk, = re.findall(r'#ifdef STARTUP_LIVE_WALK(.*?)#endif', names, flags=re.S)
        self.assertEqual(re.findall(r'"(\w+)"', walk), ['LiveWalk'])
        absent, = re.findall(r'#ifdef STARTUP_MISSING_FILES(.*?)#endif', names, flags=re.S)
        self.assertEqual(re.findall(r'"(\w+)"', absent), ['MissingFiles'])
        steam, = re.findall(r'#ifdef STARTUP_STEAM_INPUT(.*?)#endif', names, flags=re.S)
        self.assertEqual(re.findall(r'"(\w+)"', steam), ['SteamInput'])
        lists, = re.findall(r'#ifdef STARTUP_ADDRESS_LISTS(.*?)#endif', names, flags=re.S)
        self.assertEqual(re.findall(r'"(\w+)"', lists), ['AddressLists'])
        memory, = re.findall(r'#ifdef STARTUP_PLUGIN_MEMORY(.*?)#endif', names, flags=re.S)
        self.assertEqual(re.findall(r'"(\w+)"', memory), ['PluginMemory'])
        faces, = re.findall(r'#ifdef STARTUP_MENU_FACES(.*?)#endif', names, flags=re.S)
        self.assertEqual(re.findall(r'"(\w+)"', faces), ['MenuFaces'])
        images, = re.findall(r'#ifdef STARTUP_IMAGE_TRIAL(.*?)#endif', names, flags=re.S)
        self.assertEqual(re.findall(r'"(\w+)"', images), ['Images'])
        rules, = re.findall(r'#ifdef STARTUP_PG_RULES(.*?)#endif', names, flags=re.S)
        self.assertEqual(re.findall(r'"(\w+)"', rules), ['PgRules'])
        cells, = re.findall(r'#ifdef STARTUP_MODEX_CELLS(.*?)#endif', names, flags=re.S)
        self.assertEqual(re.findall(r'"(\w+)"', cells), ['ModexCells'])
        self.assertEqual(re.findall(r'"(\w+)"', scan), ['OarNameScan'])
        self.assertEqual(re.findall(r'"(\w+)"', length), ['OarStringLength'])
        defaults = re.sub(r'#ifdef STARTUP_(?:(?:OAR|OAR_FCL|CAST|FILE|SOURCE|QUERY|KID|ROOT|ATTR|ENGINE|ARCHIVE)_TRIAL|PHASE3|RACE_PROBE|OAR_NAME_SCAN|MODEX_CELLS|PG_RULES|IMAGE_TRIAL|MENU_FACES|LIVE_WALK|MISSING_FILES|STEAM_INPUT|ADDRESS_LISTS|PLUGIN_MEMORY).*?#endif', '', names, flags=re.S)
        modules = re.findall(r'"(\w+)"', defaults)
        self.assertEqual(len(modules), 12)
        header = (suite.SUITE / 'SuiteModules.h').read_text(encoding='utf-8')
        aliases = header.split('legacyFiles[]{', 1)[1].split('};', 1)[0]
        trial, = re.findall(r'#ifdef STARTUP_NEXUS_TRIAL(.*?)#endif', aliases, flags=re.S)
        extra_plugins = re.findall(r'L"([\w.]+\.dll)"', trial)
        self.assertCountEqual(extra_plugins, ['FasterSaveAndStartupLoading.dll', 'PluginFileMap.dll',
                                              'EnableParentIndex.dll', 'AsyncShaderStartup.dll'])
        trial_doc = (suite.DOCS / 'NexusTrial.md').read_text(encoding='utf-8')
        for plugin in extra_plugins:
            self.assertIn(plugin, trial_doc)
        aliases = re.sub(r'#ifdef STARTUP_NEXUS_TRIAL.*?#endif', '', aliases, flags=re.S)
        stable = re.sub(r'#ifdef STARTUP_PHASE3.*?#endif', '', aliases, flags=re.S)
        legacy = re.findall(r'L"([\w.]+\.dll)"', stable)
        extras = set(re.findall(r'L"([\w.]+\.dll)"', aliases)) - set(legacy)
        self.assertEqual(extras, {'SkyrimStartupPixels.dll', 'SkyrimStartupPixelsLocal.dll',
                                  'SkyrimStartupPixelsPrepared.dll'})
        self.assertEqual(len(legacy), 21)
        for word in [*modules, *legacy, 'Address Library for SKSE Plugins', '1.6.1170', '2.2.8', '[General]',
                     'Enabled=0', 'ActiveStartupSuite.log', r'AppData\Local\SkyrimStartup', 'THIRD_PARTY_NOTICES.txt',
                     '14.50', 'MSVCP140_ATOMIC_WAIT.dll', 'src/SKSE/Trampoline.cpp', '180초']:
            self.assertIn(word, text, word)
        for word in ('.fast', '.audit', 'StartupScan', 'TAKEALOOK', '로딩 화면 시간 초과'):
            self.assertNotIn(word, text, word)

    def test_document_with_forbidden_string_is_refused(self):
        with self.assertRaisesRegex(suite.PackageError, 'forbidden strings'):
            suite.check_document('Delete SkyrimStartupFastFind.FAST first.'.encode(), 'README.md')

    def test_readme_numbers_match_trial_summary(self):
        # Always exercise the public fixture, even when a full local trial exists.
        self.check_trial_numbers(json.loads(PUBLIC_SUMMARY.read_bytes()))
        if SUMMARY.is_file():
            self.check_trial_numbers(json.loads(SUMMARY.read_bytes()))

    def check_trial_numbers(self, data):
        def section(text, heading):
            marker = f'## {heading}\n'
            self.assertEqual(text.count(marker), 1, heading)
            return text.split(marker, 1)[1].split('\n## ', 1)[0]

        text = section(suite.readme().decode(), '이전 버전 1.0.0 실측 결과와 한계')
        stock, suite_mean = data['stock']['mean'], data['suite']['mean']
        diff = data['comparison']['mean']

        # Differences were measured before rounding the displayed means.
        rows = [[cell.strip() for cell in line.strip('|').split('|')]
                for line in text.splitlines() if line.startswith('|')]
        self.assertEqual(len(rows), 5, 'Expected one Phase 1 table with three measurements')
        self.assertEqual(rows[0], ['구간', '순정 평균', '통합판 평균', '차이'])
        expected = []
        for label, key in (('MO2 시작 → 메인 메뉴 입력 준비', 'mo_to_ready_sec'),
                           ('게임 시작 → 메인 메뉴 입력 준비', 'game_to_ready_sec'),
                           ('SkyPatcher 처리', 'skypatcher_sec')):
            seconds = diff['stock_minus_suite'][key]
            percent = diff['reduction_pct'][key]
            expected.append([label, f'{stock[key]:.3f}초', f'{suite_mean[key]:.3f}초',
                             f'{seconds:.3f}초 단축 ({percent:.3f}%)'])
        self.assertCountEqual(rows[2:], expected)

        def run(tag):
            return f"{tag} {data['runs'][tag]['mo_to_ready_sec']:.3f}초"

        self.assertIn(f"순정 {run('A1')}, {run('A2')} / 통합판 {run('B1')}, {run('B2')}", text)
        self.assertIn(f"조건 평균 순정 {stock['cpu_at_launch']:.1f}%, 통합판 {suite_mean['cpu_at_launch']:.1f}%", text)
        # The README gives only a range. Bind each endpoint of each run to the published report.
        report = section(PUBLIC_SUMMARY.with_name('RESULTS.md').read_text(encoding='utf-8'), '4. 실게임 ABBA')
        cores = []
        for tag, condition in (('A1', '순정'), ('B1', '통합판'), ('B2', '통합판'), ('A2', '순정')):
            load = data['background_load'][tag]
            launch, ready = load['launch']['background_cores'], load['ready']['background_cores']
            cores.extend((launch, ready))
            prefix = f"| {tag} | {condition} | {data['runs'][tag]['mo_to_ready_sec']:.3f} |"
            self.assertEqual([line.split('|')[-2].strip() for line in report.splitlines() if line.startswith(prefix)],
                             [f'{launch:.2f} / {ready:.2f}'], tag)
        self.assertIn(f'약 {min(cores):.1f}~{max(cores):.1f}개', text)

        other = data['standalone_comparison']
        before = other['standalone_stock_mo_to_ready_mean']
        after = other['standalone_custom10_mo_to_ready_mean']
        reduction = other['standalone_reduction_pct']
        self.assertIn(f'단독 DLL 10종은 순정 {before:.3f}초에서 {after:.3f}초로 {reduction:.3f}% 줄었습니다', text)
        cpu = {key: row['cpu_at_launch'] for key, row in other['standalone_per_key'].items()}
        self.assertIn(f'단독 10종 {cpu["custom10"]}%, 순정 {cpu["stock"]}%로 {cpu["stock"] - cpu["custom10"]}%p', text)
        self.assertIn(f"통합판 단축률 {diff['reduction_pct']['mo_to_ready_sec']:.3f}%", text)
        self.assertIn('180 s after connection', data['discarded_attempts']['A1-timeout1']['note'])
        self.assertIn('대기 한도(게임 연결 후 180초)', text)

        overview = section((ROOT / 'README.md').read_text(encoding='utf-8'),
                           '이전 개발판 — ActiveStartupSuite 1.0.0')
        self.assertIn(f"ABBA 4회는 평균 {stock['mo_to_ready_sec']:.3f}초 → "
                      f"{suite_mean['mo_to_ready_sec']:.3f}초였다. {after:.3f}초는 별도의 분리 DLL 10종 기록", overview)


class RealPackage(unittest.TestCase):
    def setUp(self):
        if not suite.RECEIPT.is_file():
            self.skipTest('no package receipt')
        self.receipt = json.loads(suite.RECEIPT.read_text(encoding='utf-8'))
        self.archive = suite.DIST / self.receipt['archive']

    def test_receipt_archive_verifies(self):
        body = self.archive.read_bytes()
        self.assertEqual((len(body), suite.digest(body)), (self.receipt['size'], self.receipt['sha256']))
        result = suite.verify_file(self.archive)
        self.assertEqual(result['manifest'], self.receipt['manifest'])
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            self.assertEqual(suite.main(['verify', str(self.archive)]), 0)
        self.assertIn('PASS', err.getvalue())

    def test_every_distributed_archive_verifies(self):
        found = sorted(suite.DIST.glob(suite.PREFIX + '*.zip'))
        self.assertIn(self.archive, found)
        for path in found:
            with self.subTest(path.name):
                suite.verify_file(path)

    def test_current_tree_reproduces_archive(self):
        build_dir = suite.default_build_dir()
        if not (build_dir / 'ActiveStartupSuite.dll').is_file():
            self.skipTest('build outputs not present')
        body, receipt = suite.assemble(build_dir)
        self.assertEqual(body, self.archive.read_bytes())
        self.assertEqual(receipt, self.receipt)

    def test_results_and_project_readme_name_the_receipt_archive(self):
        results = RESULTS.read_text(encoding='utf-8')
        self.assertNotIn('{{', results)
        self.assertNotIn('}}', results)
        for value in (self.receipt['archive'], self.receipt['sha256'], f'{self.receipt["size"]:,}',
                      self.receipt['manifest']):
            self.assertIn(value, results, value)
        listing = (ROOT / 'README.md').read_text(encoding='utf-8')
        self.assertIn(self.receipt['archive'], listing)
        self.assertIn(f'ActiveStartupSuite {suite.VERSION}', listing)
        self.assertIn(RESULTS.relative_to(ROOT).as_posix(), listing)


if __name__ == '__main__':
    unittest.main()
