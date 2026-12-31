import configparser
import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from startup.suite import package_nexus as pn, package_suite as pkg
from startup.suite.harness import installed as live, release_control as control


class Release(unittest.TestCase):
    def test_pins_and_settings(self):
        hashes = json.loads((pkg.ROOT / 'verification/suitePhase3/full1231.json').read_bytes())['suite']
        self.assertEqual(hashes, live.FULL_PAIRS[live.FULL1231])
        self.assertEqual(hashes[live.PAIR[0]].upper(), pn.BUILDS[pn.TEST6])
        ini = (pkg.SUITE / 'Test6.ini').read_bytes()
        self.assertEqual(pkg.digest(ini), pn.TEST6_INI)
        self.assertEqual(hashes[live.PAIR[1]].upper(), pn.TEST6_INI)
        config = configparser.ConfigParser()
        config.read_string(ini.decode('ascii'))
        for key in ('ReadPages', 'EmbeddedHeaders'):
            self.assertTrue(config.getboolean('ArchivePrefetch', key))
        for name in ('Images', 'OarNameScan', 'LiveWalk', 'MenuFaces', 'PgRules', 'ModexCells'):
            self.assertTrue(config.getboolean(name, 'Enabled'))
            self.assertFalse(config.getboolean(name, 'Audit'))
        extra = (pkg.LICENSE_DIR/'Test6-images-and-zlib.txt').read_bytes().replace(b'\r\n', b'\n')
        self.assertEqual(pkg.digest(extra), pn.TEST6_LICENSE)

    def test_test6_requires_exact_config_and_dll(self):
        with TemporaryDirectory() as tmp, patch.object(pkg, 'pe_exports', return_value=pkg.EXPORTS):
            p = Path(tmp)
            (p / live.PAIR[0]).write_bytes(b'wrong version')
            for ini, error in [('Universal.ini', 'configuration'), ('Test6.ini', 'pinned pair')]:
                (p / live.PAIR[1]).write_bytes((pkg.SUITE / ini).read_bytes())
                with self.assertRaisesRegex(pkg.PackageError, error):
                    pn.assemble(p, pn.TEST6)

    def test_control_provider_fails_on_residual_copy(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            (root / 'modlist.txt').write_text('+Test\n')
            dest = root / 'mods/Test/SKSE/Plugins'
            self.assertEqual(live.prepare_overlay(dest, root, None, 'release-off'), {})
            self.assertEqual(live.provider(root, root, None), {})
            (dest / live.PAIR[0]).write_bytes(b'old')
            with self.assertRaisesRegex(ValueError, 'providers'):
                live.provider(root, root, None)

    def test_published_pair_used_as_audit_input(self):
        with TemporaryDirectory() as tmp:
            base = Path(tmp).resolve()
            candidate = base / 'candidate'
            candidate.mkdir()
            ini = (pkg.SUITE/'Test6.ini').read_bytes()
            (base/live.PAIR[1]).write_bytes((pkg.SUITE/'Universal.ini').read_bytes())
            (candidate/live.PAIR[0]).write_bytes(b'test dll')
            (candidate/live.PAIR[1]).write_bytes(ini)
            opts = dict(cell_scan=True, pg_rules=True, image_prep=True, menu_faces=True, live_walk=True)
            with patch.object(live, 'BUILD', base):
                live.prepare_overlay(base/'on', base, candidate, 'rdf-full', 'on', archive_scan='both', **opts)
                self.assertEqual((base/'on'/live.PAIR[1]).read_bytes(), ini)
                live.prepare_overlay(base/'audit', base, candidate, 'rdf-full-audit')
                audit = (base/live.PAIR[1]).read_bytes() + live.ARC_INI + live.RDF_INI.replace(b'Audit=0', b'Audit=1')
                self.assertEqual((base/'audit'/live.PAIR[1]).read_bytes(), audit)
                (candidate/live.PAIR[1]).write_bytes(ini + b'\n')
                with self.assertRaisesRegex(ValueError, 'Candidate INI drift'):
                    live.prepare_overlay(base/'invalid', base, candidate, 'rdf-full', 'on', archive_scan='both', **opts)

    def test_stock_log_needs_registered_switch_and_time_window(self):
        with TemporaryDirectory() as tmp:
            t = object.__new__(live.Trial)
            t.root = Path(tmp).resolve()
            t.d = t.root/'trial'
            (t.d/'held').mkdir(parents=True)
            t.own = lambda: None
            registered = []
            t.register = lambda *changes: registered.extend(p for p, _ in changes)
            key = 'mods/Provider/UpscalerBasePlugin/Apex Neural Rendering FG/dlssg/nr_fg-20261220-120000.log'
            log = t.root/key
            log.parent.mkdir(parents=True)
            log.write_bytes(b'new test log')
            delta = {'changed':{}, 'added':{key:live.observed_file(log)}}
            live.record(t.d/'clear.json', {})
            live.record(t.d/'launch.json', {'mo':log.stat().st_mtime + 60})
            with patch.object(live, 'BUILD', t.d):
                (t.d/'beta2').mkdir()
                live.record(t.d/'beta2/audit.json', {'changed':[], 'removed':[]})
                with self.assertRaisesRegex(ValueError, 'Review new runtime file'):
                    t._restore_delta(delta)
                live.record(t.d/'switch.json', {})
                with self.assertRaisesRegex(ValueError, 'Review new runtime file'):
                    t._restore_delta(delta)
                self.assertTrue(log.is_file())
                (t.d/'launch.json').write_text('{"mo": 1}')
                t._restore_delta(delta)
                t._restore_delta(delta)
            self.assertEqual(registered, [log])
            self.assertFalse(log.exists())
            self.assertEqual(next((t.d/'held').iterdir()).read_bytes(), b'new test log')

    def test_clone_only_modex_absence(self):
        line = b"+Modex - A Mod Explorer Menu (AddItemMenu)\r\n"
        original = b"+Earlier\r\n" + line + b"+Later\r\n"
        expected = original.replace(line, b"-" + line[1:])
        self.assertEqual(live.without_modex(original), expected)
        for bad in (b"", expected, original + line, original + line.lower()):
            with self.assertRaises(ValueError):
                live.without_modex(bad)
        log = "\n".join(
            f"[I] SUITE_COMPAT feature={name} route={route} " +
            ("image=00000000-00000000 state=native reason=missing checked=0 used=0 different=0" if name == "Modex"
             else "image=00000001-00001000 state=active reason=applied checked=3 used=12 different=0")
            for name, route in control.ROUTES.items())
        self.assertEqual(control.check_absent(log)["Modex"]["state"], "native")
        for bad in (log.replace("applied", "partial"), log.replace("missing", "unsupported"), log.replace("00000000-00000000", "00000001-00001000"),
                    log.replace("different=0", "different=1"),
                    log.split("\n", 1)[1]):
            with self.assertRaises(ValueError):
                control.check_absent(bad)

    def test_interrupted_restore_and_foreign_file(self):
        with TemporaryDirectory() as tmp:
            class Fixture:
                root = Path(tmp).resolve()
                d = root / 'trial'

                def own(self):
                    pass

            f = Fixture()
            folder = f.d / 'manager'
            for part in ('saved', 'official'):
                (folder / part).mkdir(parents=True)
            path = f.root / 'example.bin'
            saved = folder / 'saved' / path.name
            saved.write_bytes(b'original')
            stock = hashlib.sha256(b'stock').hexdigest()
            pins = {path.name: (live.sha(saved), stock)}
            live.record(f.d / 'switch.json', pins)
            with patch.object(control, 'pins', return_value=pins):
                path.write_bytes(b'foreign')
                with self.assertRaisesRegex(ValueError, 'Unknown'):
                    control.restore(f)
                self.assertEqual(path.read_bytes(), b'foreign')
                path.rename(f.root / 'other.bin')
                control.restore(f)
                control.restore(f)
                self.assertEqual(path.read_bytes(), b'original')
                path.rename(saved)
                path.write_bytes(b'stock')
                control.restore(f)
                self.assertEqual(path.read_bytes(), b'original')
                self.assertEqual((folder / 'official' / path.name).read_bytes(), b'stock')
            # A trial that was interrupted under an earlier release gets the file of that release back.
            path.rename(saved)
            (folder / 'official' / path.name).rename(path)
            newer = {path.name: (hashlib.sha256(b'newer').hexdigest(), stock)}
            with patch.object(control, 'pins', return_value=newer), patch.object(control, 'earlier') as known:
                known.return_value = {}
                with self.assertRaisesRegex(ValueError, 'Unknown manager files'):
                    control.restore(f)
                self.assertEqual((path.read_bytes(), saved.read_bytes()), (b'stock', b'original'))
                known.return_value = {path.name: {pins[path.name][0]}}
                control.restore(f)
                self.assertEqual(path.read_bytes(), b'original')

    def test_the_mo2_of_earlier_releases_is_known(self):
        self.assertEqual(control.earlier(), {'ModOrganizer.exe': {'73f34ade32e5100b83116f0837b90eb080fcb726f8fafd2ac93757fa1371c1a8'}})
