import io
import unittest
import zipfile
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from startup.suite import package_suite as pkg
from startup.suite.options import package_test7 as release


class Options7(unittest.TestCase):
    def test_reject_unverified_inputs(self):
        for kind in release.TEST5:
            with self.assertRaisesRegex(pkg.PackageError, 'Unverified Test 5'):
                release.repackage(kind, b'changed', b'core')

    def test_bundle_contents_and_no_overwrite(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            out = root / 'out'
            pins = {}
            for kind in release.TEST5:
                files = {'BoostManager.exe': kind.encode(), 'SHA256.txt': b'old',
                         'Docs/NOTICE.md': b'notice', 'README.md': b'old'}
                if kind == 'Full':
                    files['Skyrim-Startup-Boost-SKSE-1.2.1.14-test.4-MO2.zip'] = b'old'
                archive = pkg.write_zip(files)
                pins[kind] = pkg.digest(archive)
                (root / f'Boost-{kind}-Test5.zip').write_bytes(archive)
            with patch.object(release, 'TEST5', pins), patch.object(
                    release.nexus, 'assemble', return_value=b'core') as assemble, patch('builtins.print'):
                def interrupt(staged, body):
                    with staged.open('xb') as stream:
                        stream.write(body[:2])
                    raise OSError('write interrupted')

                with patch.object(Path, 'write_bytes', interrupt):
                    with self.assertRaisesRegex(OSError, 'write interrupted'):
                        release.package(root, root, out)
                self.assertEqual(list(out.iterdir()), [])
                assemble.reset_mock()
                release.package(root, root, out)
                assemble.assert_called_once_with(root, release.nexus.TEST7)
                release.package(root, root, out)
                self.assertEqual((out / release.CORE).read_bytes(), b'core')
                for kind in pins:
                    archive = (out / f'Boost-{kind}-Test7.zip').read_bytes()
                    with zipfile.ZipFile(io.BytesIO(archive)) as z:
                        files = {n: z.read(n) for n in z.namelist()}
                    checks = files.pop('SHA256.txt').decode().splitlines()
                    self.assertEqual(checks, [f'{pkg.digest(files[n])}  {n}' for n in sorted(files)])
                    self.assertIn(b'TEST 05', files.pop('README.md'))
                    self.assertEqual(files.pop('BoostManager.exe'), kind.encode())
                    self.assertEqual(files.pop('Docs/NOTICE.md'), b'notice')
                    self.assertEqual(files, {release.CORE: b'core'} if kind == 'Full' else {})
                full = out / 'Boost-Full-Test7.zip'
                full.write_bytes(b'unrelated file')
                with self.assertRaisesRegex(pkg.PackageError, 'Existing archive differs'):
                    release.package(root, root, out)
                self.assertEqual(full.read_bytes(), b'unrelated file')
