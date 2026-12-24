import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from startup.suite import package_suite as pkg
from startup.suite import package_nexus as nexus
from startup.suite.options import package_universal as full
from startup.suite.harness.check_exit import check_exit, check_oar_exit


class ExitEvidenceTests(unittest.TestCase):
    def test_project_teardown_must_follow_engine_shutdown(self):
        with TemporaryDirectory() as folder:
            run = Path(folder)
            logs = run / 'result' / 'logs'
            logs.mkdir(parents=True)
            for name in ('before.json', 'restored.json'):
                (run / name).write_text('{"original":"digest"}')
            (run / 'status.txt').write_text('exit code=0\n')
            (run / 'owned').write_text('22')
            (run / 'gameplay.txt').write_text(
                'verified=22 mainMenu=True\ncell=0x00032AE7\nreload=0x00032AE7')
            (logs / 'skse64.log').write_text('init complete')
            (logs / 'ActiveStartupSuite.log').write_text(
                'SUITE_INIT1 disabled=0 pid=22 modules=19 ini_audit=0\n'
                'OAR_EXIT installed=true\nOAR_PROJECTS installed=true\nOAR_BATCH_START installed=1\n'
                'OAR_BATCH projects=2 submods=24 different=0\n'
                'OAR_DISCOVERY dirs=5 expected=1 observed=1 matches=true\n'
                'OAR_DONE disable=0\nSUITE_MENU1 pid=22')
            exit_log = logs / 'ActiveStartupSuite.exit.log'
            events = ['OAR exit armed', 'dummy created', 'dummy created', 'scene manager live',
                      'dummy detached', 'dummy detached', 'engine stopped', 'late reference ignored']
            exit_log.write_text('\n'.join(events))
            check_oar_exit(run, menu_preload=True, reload=True)
            exit_log.write_text('\n'.join(events[:-1] + ['retired project'] * 2))  # Written by earlier cores.
            check_oar_exit(run, menu_preload=True, reload=True)
            for bad in (events[:-1], events[:4] + events[5:], events[:-2] + events[-2:][::-1],
                        events + ['retired project'], events + ['dummy detached']):
                exit_log.write_text('\n'.join(bad))
                with self.assertRaises(ValueError):
                    check_oar_exit(run, menu_preload=True, reload=True)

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
