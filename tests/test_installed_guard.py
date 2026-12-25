import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from startup.suite.harness import installed_guard as guard


PROVIDER = 'Installed Suite'
TRIAL = 'Trial Suite'
SAVE = 'Original'
ALIAS = 'Trial Save'


class InstalledGuardTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()

    def test_wsl_shares_leave_the_module_path(self):
        kept = ['', r'G:\project', r'\\server\share\lib']
        shares = [r'\\wsl.localhost\Ubuntu\home\src', r'\\WSL$\Ubuntu\src']
        self.assertEqual(guard.without_wsl([shares[0], *kept, shares[1]]), kept)

    def make_profile(self, listing, settings=b'[General]\r\nLocalSaves=true\r\nLocalSettings=true\r\n'):
        source = self.root / 'Original Profile'
        saves = source / 'saves'
        saves.mkdir(parents=True)
        (source / 'settings.ini').write_bytes(settings)
        (source / 'modlist.txt').write_bytes(listing)
        (source / 'plugins.txt').write_bytes(b'*Example.esp\n')
        (saves / 'Original.ess').write_bytes(b'ess1')
        (saves / 'Original.skse').write_bytes(b'skse1')
        return source

    def clone_profile(self, source, stage):
        guard.profile_copy(source, stage, PROVIDER, TRIAL, SAVE, ALIAS)

    def test_profile_preserves_mod_priority_and_copies_independent_save_pair(self):
        listing = b'# mod list\r\n+Highest\r\n+Installed Suite\n-Lower\r\n+Lowest'
        source = self.make_profile(listing)
        stage = self.root / 'Trial Profile'
        original_files = {p.relative_to(source): guard.stamp(p) for p in source.rglob('*') if p.is_file()}

        self.clone_profile(source, stage)

        self.assertEqual((stage / 'modlist.txt').read_bytes(), listing.replace(b'Installed Suite', b'Trial Suite'))
        self.assertEqual((stage / 'plugins.txt').read_bytes(), b'*Example.esp\n')
        self.assertEqual(guard.verify_pair(source, stage, SAVE, ALIAS),
                         {ext: guard.sha(source / 'saves' / (SAVE + ext)) for ext in ('.ess', '.skse')})
        for ext in ('.ess', '.skse'):
            original = source / 'saves' / (SAVE + ext)
            copy = stage / 'saves' / (SAVE + ext)
            self.assertEqual(copy.read_bytes(), original.read_bytes())
            self.assertFalse(copy.samefile(original))
        self.assertEqual({p.relative_to(source): guard.stamp(p) for p in source.rglob('*') if p.is_file()},
                         original_files)

    def test_verify_pair_rejects_same_size_edit_hardlink_and_missing_cosave(self):
        source = self.make_profile(b'+Installed Suite\n')
        stage = self.root / 'Trial Profile'
        self.clone_profile(source, stage)
        ess = stage / 'saves' / 'Trial Save.ess'
        cosave = stage / 'saves' / 'Trial Save.skse'
        original = source / 'saves' / 'Original.ess'
        alias_mtime = ess.stat()
        ess.write_bytes(b'ess2')
        os.utime(ess, ns=(alias_mtime.st_atime_ns, alias_mtime.st_mtime_ns))
        self.assertEqual(ess.stat().st_size, original.stat().st_size)
        with self.assertRaisesRegex(ValueError, 'Isolated save changed or linked'):
            guard.verify_pair(source, stage, SAVE, ALIAS)

        ess.unlink()
        os.link(original, ess)
        with self.assertRaisesRegex(ValueError, 'Isolated save changed or linked'):
            guard.verify_pair(source, stage, SAVE, ALIAS)
        ess.unlink()
        ess.write_bytes(original.read_bytes())
        cosave.unlink()
        with self.assertRaises((ValueError, FileNotFoundError)):
            guard.verify_pair(source, stage, SAVE, ALIAS)

    def test_duplicate_missing_or_colliding_suite_leaves_source_unchanged(self):
        source = self.make_profile(b'+Installed Suite\n')
        modlist = source / 'modlist.txt'
        for number, listing in enumerate((
            b'+Installed Suite\n+Installed Suite\n',
            b'-Installed Suite\n',
            b'+Installed Suite\n+installed suite\n',
            b'+Installed Suite\n-Trial Suite\n',
        )):
            with self.subTest(listing=listing):
                modlist.write_bytes(listing)
                before = guard.stamp(modlist)
                with self.assertRaises(ValueError):
                    self.clone_profile(source, self.root / f'Trial {number}')
                self.assertEqual(guard.stamp(modlist), before)

    def test_rejects_nonlocal_profile_unsafe_alias_and_existing_stage(self):
        source = self.make_profile(b'+Installed Suite\n', settings=b'LocalSaves=false\nLocalSettings=true\n')
        stage = self.root / 'Trial Profile'
        with self.assertRaisesRegex(ValueError, 'Non-local profile'):
            self.clone_profile(source, stage)
        self.assertFalse(stage.exists())

        (source / 'settings.ini').write_bytes(b'LocalSaves=true\nLocalSettings=true\n')
        with self.assertRaisesRegex(ValueError, 'Unsafe component'):
            guard.profile_copy(source, stage, PROVIDER, TRIAL, SAVE, '../escape')
        self.assertFalse(stage.exists())

        stage.mkdir()
        unrelated = stage / 'owner.txt'
        unrelated.write_bytes(b'keep')
        with self.assertRaisesRegex(ValueError, 'Existing stage'):
            self.clone_profile(source, stage)
        self.assertEqual(unrelated.read_bytes(), b'keep')

    def test_normal_ini_accepts_only_owned_profile_and_counter_changes(self):
        before = b'x=1\r\nselected_profile=@ByteArray(Original Profile)\r\nEndorseAll\\launchCount=9\r\n'
        trial = before.replace(b'Original Profile', b'Trial Profile')
        launched = trial.replace(b'=9', b'=10')
        for accepted in (before, trial, launched):
            self.assertTrue(guard.normal_ini(before, accepted, 'Original Profile', 'Trial Profile'))
        for rejected in (launched.replace(b'x=1', b'x=2'), trial.replace(b'=9', b'=11'),
                         trial.replace(b'=9', b'=8'), trial.replace(b'Trial Profile', b'Other Profile')):
            self.assertFalse(guard.normal_ini(before, rejected, 'Original Profile', 'Trial Profile'))

    def test_preflight_rejects_missing_save_and_comment_before_writing(self):
        source = self.make_profile(b'+Installed Suite\n')
        (source / 'saves/Original.skse').unlink()
        with self.assertRaises(ValueError):
            self.clone_profile(source, self.root / 'Trial')
        self.assertFalse((self.root / 'Trial').exists())
        before = b'# selected_profile=@ByteArray(Original)\nEndorseAll\\launchCount=0\n'
        self.assertFalse(guard.normal_ini(before, before.replace(b'Original', b'Trial'), 'Original', 'Trial'))

    def test_restore_file_rejects_an_external_edit_then_restores_and_retries(self):
        current, backup, held = (self.root / name for name in ('settings.ini', 'backup.ini', 'held.ini'))
        current.write_bytes(b'original')
        original = guard.stamp(current)
        guard.copy_file(current, backup)
        current.write_bytes(b'our trial change')
        observed = guard.sha(current)
        current.write_bytes(b'other writer change')
        with self.assertRaisesRegex(ValueError, 'Concurrent write'):
            guard.restore_file(current, original, backup, observed, held)
        self.assertEqual(current.read_bytes(), b'other writer change')
        self.assertFalse(held.exists())

        current.write_bytes(b'our trial change')
        guard.restore_file(current, original, backup, observed, held)
        guard.restore_file(current, original, backup, observed, held)
        self.assertEqual(guard.stamp(current), original)
        self.assertEqual(guard.stamp(backup), original)
        self.assertEqual(held.read_bytes(), b'our trial change')
        self.assertFalse(held.with_suffix('.restore').exists())

    def test_restore_file_resumes_from_prepared_backup_when_target_is_missing(self):
        current, backup, held = (self.root / name for name in ('settings.ini', 'backup.ini', 'held.ini'))
        current.write_bytes(b'original')
        original = guard.stamp(current)
        guard.copy_file(current, backup)
        guard.copy_file(backup, held.with_suffix('.restore'))
        current.unlink()

        guard.restore_file(current, original, backup, None, held)
        guard.restore_file(current, original, backup, None, held)

        self.assertEqual(guard.stamp(current), original)
        self.assertFalse(held.exists())
        self.assertFalse(held.with_suffix('.restore').exists())

    def test_owned_move_resumes_and_keeps_foreign_source_or_destination(self):
        source, dest, foreign = (self.root / name for name in ('source', 'dest', 'foreign'))
        source.mkdir()
        foreign.mkdir()
        (source / 'owned.txt').write_bytes(b'owned')
        (foreign / 'marker.txt').write_bytes(b'foreign')
        identity = source.stat().st_ino
        with self.assertRaisesRegex(ValueError, 'Foreign directory'):
            guard.owned_move(source, foreign, identity)
        with self.assertRaisesRegex(ValueError, 'Foreign directory'):
            guard.owned_move(foreign, dest, identity)
        self.assertFalse(dest.exists())
        self.assertEqual((foreign / 'marker.txt').read_bytes(), b'foreign')

        guard.owned_move(source, dest, identity)
        guard.owned_move(source, dest, identity)

        self.assertEqual((dest / 'owned.txt').read_bytes(), b'owned')
        self.assertFalse(source.exists())
        with self.assertRaisesRegex(ValueError, 'Missing owned folder'):
            guard.owned_move(source, foreign, identity)
        self.assertEqual((foreign / 'marker.txt').read_bytes(), b'foreign')


if __name__ == '__main__':
    unittest.main()
