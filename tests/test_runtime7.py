import configparser
from datetime import datetime, timedelta
from pathlib import Path
import re
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from startup.suite import package_nexus as pn, package_suite as pkg
from startup.suite.harness.check_runtime import RUNTIMES, check_features, check_counters, check_windows, check_rc_routes
from startup.suite.harness.compat import COMMON, FOLDERS, ROUTES


class Runtime7(unittest.TestCase):
    def test_rc_rejects_experimental_window(self):
        from startup.suite.harness import installed
        self.assertEqual(installed.RC1_DLL, pn.BUILDS[pn.RC1].lower())
        self.assertNotIn(installed.RC1_DLL, installed.PRIVATE_BUILDS)
        self.assertEqual(installed.RC2_DLL, pn.BUILDS[pn.RC2].lower())
        self.assertNotIn(installed.RC2_DLL, installed.PRIVATE_BUILDS)
        self.assertNotEqual(installed.RC2_DLL, installed.RC1_DLL)
        self.assertEqual(installed.RC4_DLL, pn.BUILDS[pn.RC4].lower())
        self.assertNotIn(installed.RC4_DLL, installed.PRIVATE_BUILDS)
        self.assertEqual(installed.RC8_DLL, pn.BUILDS[pn.RC8].lower())
        self.assertNotIn(installed.RC8_DLL, installed.PRIVATE_BUILDS)
        self.assertEqual(installed.RC10_DLL, pn.BUILDS[pn.RC10].lower())
        self.assertNotIn(installed.RC10_DLL, installed.PRIVATE_BUILDS)
        self.assertEqual(installed.RC12_DLL, pn.BUILDS[pn.RC12].lower())
        self.assertNotIn(installed.RC12_DLL, installed.PRIVATE_BUILDS)
        self.assertEqual(installed.RC13_DLL, pn.BUILDS[pn.RC13].lower())
        self.assertNotIn(installed.RC13_DLL, installed.PRIVATE_BUILDS)
        self.assertEqual(installed.RC14_DLL, pn.BUILDS[pn.RC14].lower())
        self.assertNotIn(installed.RC14_DLL, installed.PRIVATE_BUILDS)
        self.assertEqual(installed.RC15_DLL, pn.BUILDS[pn.RC15].lower())
        self.assertNotIn(installed.RC15_DLL, installed.PRIVATE_BUILDS)
        self.assertEqual(installed.RC16_DLL, pn.BUILDS[pn.RC16].lower())
        self.assertNotIn(installed.RC16_DLL, installed.PRIVATE_BUILDS)
        self.assertEqual(installed.RC17_DLL, pn.BUILDS[pn.RC17].lower())
        self.assertNotIn(installed.RC17_DLL, installed.PRIVATE_BUILDS)
        with TemporaryDirectory() as tmp, patch.object(pkg, 'pe_exports', return_value=pkg.EXPORTS):
            folder = Path(tmp)
            (folder / 'ActiveStartupSuite.dll').write_bytes(b'LoaderWindow1')
            (folder / 'ActiveStartupSuite.ini').write_bytes(b'')
            with self.assertRaisesRegex(pkg.PackageError, 'experimental loader window'):
                pn.assemble(folder, pn.RC1)
            with self.assertRaisesRegex(pkg.PackageError, 'experimental loader window'):
                pn.assemble(folder, pn.RC2)

    def test_pair_separation(self):
        base = (pkg.SUITE / 'Test6.ini').read_bytes()
        ini = base.replace(b'1.5.97 and 1.6.1170', b'1.5.97, 1.6.1170 and 1.7.104')
        self.assertEqual(pkg.digest(ini), pn.TEST7_INI)
        self.assertEqual(pkg.digest(base), pn.TEST6_INI)
        self.assertNotEqual(pn.BUILDS[pn.TEST6], pn.BUILDS[pn.TEST7])
        self.assertNotEqual(pn.BUILDS[pn.RC1], pn.BUILDS[pn.TEST7])
        self.assertEqual(ini.splitlines()[1:], base.splitlines()[1:])
        with TemporaryDirectory() as tmp, patch.object(pkg, 'pe_exports', return_value=pkg.EXPORTS):
            folder = Path(tmp)
            (folder / 'ActiveStartupSuite.dll').write_bytes(b'wrong dll')
            for version, contents in ((pn.TEST7, base), (pn.TEST6, ini), (pn.TEST7, ini),
                                      (pn.RC1, ini), (pn.RC1, base), (pn.RC2, ini), (pn.RC2, base)):
                (folder / 'ActiveStartupSuite.ini').write_bytes(contents)
                reason = 'pinned pair' if contents == ini and version in (pn.TEST7, pn.RC1, pn.RC2) else 'Wrong trial'
                with self.assertRaisesRegex(pkg.PackageError, reason):
                    pn.assemble(folder, version)

    def test_rc14_settings(self):
        old, new = ((pkg.SUITE / name).read_bytes() for name in ('Test6.ini', 'RC14.ini'))
        self.assertEqual(pkg.digest(new), pn.RC14_INI)
        before, after = configparser.ConfigParser(), configparser.ConfigParser()
        before.read_string(old.decode('ascii'))
        after.read_string(new.decode('ascii'))
        self.assertEqual({n: dict(after[n]) for n in after.sections()},
                         {n: dict(before[n]) for n in before.sections()} | {n: {'enabled': '1', 'audit': '0'} for n in COMMON})
        # The core reads a section only under the name of one of its modules.
        names = re.findall(r'^\s+"(\w+)",?$', (pkg.SUITE / 'SuiteConfig.h').read_text('utf-8'), re.M)
        self.assertLessEqual(set(COMMON), set(names))
        with TemporaryDirectory() as tmp, patch.object(pkg, 'pe_exports', return_value=pkg.EXPORTS):
            folder = Path(tmp)
            (folder / 'ActiveStartupSuite.dll').write_bytes(b'wrong dll')
            for version, contents, reason in ((pn.RC17, new, 'pinned pair'), (pn.RC17, old, 'Wrong trial'), (pn.RC16, new, 'pinned pair'), (pn.RC16, old, 'Wrong trial'), (pn.RC15, new, 'pinned pair'), (pn.RC15, old, 'Wrong trial'), (pn.RC14, new, 'pinned pair'), (pn.RC14, old, 'Wrong trial'), (pn.RC13, new, 'Wrong trial')):
                (folder / 'ActiveStartupSuite.ini').write_bytes(contents)
                with self.assertRaisesRegex(pkg.PackageError, reason):
                    pn.assemble(folder, version)

    def test_rc14_common_features(self):
        line = "\n[I] SUITE_COMPAT feature={} route={} image=00000000-00000000 state={} reason={} checked={} used={} different=0".format
        stock = "".join(line(n, r, "native", "missing", 0, 0) for n, r in ROUTES.items())
        work = {n: line(n, r, "active", "applied", 3, 9) for n, r in COMMON.items()}
        idle = {n: line(n, r, "native", "no_eligible_input", 0, 0) for n, r in COMMON.items()}
        early = work | {"SteamInput": line("SteamInput", COMMON["SteamInput"], "native", "runtime", 0, 0)}
        check = lambda rows, fixture, release=pn.RC14: check_rc_routes(stock + "".join(rows.values()), fixture, release=release)
        check(work, "ae")
        check(work, "ae", pn.RC15)
        folders = work | {n: line(n, r, "active", "applied", 6, 655) for n, r in FOLDERS.items()}
        check(folders, "ae", pn.RC16)
        lists = ('\n[I] DATA_LIST_START audit=0 shared=1 watched=3 mods=mods plugins=2 notified=1\n[I] DATA_LIST_GAME attached=1'
                 '\n[I] DATA_LIST_RESULT names=90 used=0 game=3 checked=1 different=0 late=0 reads=2 renewed=0 listing_ms=1 idle=1 changed="" ended=""')
        check(folders | {"list": lists}, "ae", pn.RC17)
        for old, new in (("shared=1", "shared=0"), ("notified=1", "notified=0"), ("attached=1", "attached=0"), ("game=3", "game=0"), ("checked=1", "checked=0"),
                         ("names=90", "names=0"), ("different=0", "different=1"), ('ended=""', 'ended="?different"'), (lists, ""), (lists, lists * 2)):
            with self.assertRaisesRegex(ValueError, "shared list"):
                check(folders | {"list": lists.replace(old, new)}, "ae", pn.RC17)
        check(work | {n: idle[n] for n in ("AddressLists", "PluginMemory")}, "prev")
        for rows, fixture, release in ((work, "prev", pn.RC13), ({}, "prev", pn.RC14), ({}, "prev", pn.RC15), (work, "prev", pn.RC16), (work, "prev", pn.RC17), (folders, "prev", pn.RC15),
                                       (folders | {n: line(n, r, "native", "no_eligible_input", 0, 0) for n, r in FOLDERS.items()}, "prev", pn.RC16), ({n: work[n] for n in list(work)[1:]}, "prev", pn.RC14),
                                       (work | {"MissingFiles": idle["MissingFiles"]}, "prev", pn.RC14), (early, "prev", pn.RC14)):
            with self.assertRaisesRegex(ValueError, "common|Unexpected outcome"):
                check(rows, fixture, release)
        with self.assertRaisesRegex(ValueError, "SteamInput"):
            check(work, "se")
        with self.assertRaisesRegex(ValueError, "nothing checked"):
            check(work | {"MissingFiles": work["MissingFiles"].replace("checked=3", "checked=0")}, "prev")
        with self.assertRaisesRegex(ValueError, "nothing checked"):
            check(folders | {"FolderLists": folders["FolderLists"].replace("checked=6", "checked=0")}, "prev", pn.RC16)
        with self.assertRaisesRegex(ValueError, "import taken"):
            check(work | {"scan": "\n[W] OAR_SCAN skipped=imports restored=true"}, "prev")

    def test_rc_runtime_gate(self):
        stock = "\n".join(
            f"[I] SUITE_COMPAT feature={n} route={r} image=00000000-00000000 "
            "state=native reason=missing checked=0 used=0 different=0" for n, r in ROUTES.items())
        guard = "\n[I] MODEX_CELLS skipped=unverified_runtime"
        check_rc_routes(stock, "prev")
        check_rc_routes(stock + guard, "ae")
        for bad in (stock, stock + guard * 2, stock + guard + "\n[I] MODEX_CELLS installed=1",
                    stock.split("\n", 1)[1] + guard, stock.replace("native", "error") + guard):
            with self.assertRaises(ValueError):
                check_rc_routes(bad, "ae")
        with self.assertRaises(ValueError):
            check_rc_routes(stock + guard, "prev")
        for latest in (pn.RC12, pn.RC13):
            check_rc_routes(stock, "ae", release=latest)
            with self.assertRaises(ValueError):
                check_rc_routes(stock + guard, "ae", release=latest)

    def test_rc_mod_update_does_not_count_fallback_as_active(self):
        sample = "\n".join(
            f"[I] SUITE_COMPAT feature={n} route={r} image=00000002-00004000 "
            f"state=native reason={'unsupported' if n == 'Modex' else 'missing'} checked=0 used=0 different=0"
            for n, r in ROUTES.items())
        check_rc_routes(sample, "prev", "after")
        with self.assertRaises(ValueError):
            check_rc_routes(sample, "prev", "before")
        with self.assertRaises(ValueError):
            check_rc_routes(sample + "\nMODEX_CELLS installed=1", "prev", "after")

    def test_al5_and_native_probe(self):
        self.assertEqual(RUNTIMES['ae'][:3], ('1.7.104', '2.3.1', '01070680'))
        line = 'SUITE_RUNTIME version=1.7.104 address_library=5'
        skip = 'module=RaceModelProbe native=runtime_170104'
        check_features(Path(), line + ' ' + skip, 'ae')
        for text in (line, skip, line[:-1] + '2 ' + skip):
            with self.assertRaisesRegex(ValueError, '1.7.104'):
                check_features(Path(), text, 'ae')
        compass = ' module=CompassWait native=runtime_170104'
        for latest in pn.since(pn.RC8):
            check_features(Path(), line + compass, 'ae', latest)
            with self.assertRaisesRegex(ValueError, 'Compass ran'):
                check_features(Path(), line + compass + '\nCNO_WAIT installed=true', 'ae', latest)
        for text, release in ((line, pn.RC17), (line, pn.RC16), (line, pn.RC15), (line, pn.RC14), (line, pn.RC13), (line, pn.RC12), (line, pn.RC10), (line, pn.RC8), (line + ' ' + skip, pn.RC8),
                              (line + ' ' + skip + compass, pn.RC8), (line + ' ' + skip + compass, pn.RC4)):
            with self.assertRaisesRegex(ValueError, '1.7.104'):
                check_features(Path(), text, 'ae', release)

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
