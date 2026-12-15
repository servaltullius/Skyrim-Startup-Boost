"""Beta 1 manager, read-only rehearsal and optional measured-asset integration."""
from contextlib import contextmanager, nullcontext, redirect_stdout
from copy import deepcopy
from io import StringIO
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
from zipfile import ZipFile

from startup.kit import beta1_common as beta, clients, common, portability
from startup.kit.manage import VFS, VIRTUAL, VAULT, digest, json_load, sha
from startup.kit.rehearse import snapshot

CLIENTS = {'po3_KeywordItemDistributor.dll', 'KID-Startup.queries', 'SkyrimStartupOrdered.fast',
           'OpenAnimationReplacer.dll', 'OARStartup.fastAhead', 'OARStartup.fastSort',
           'SkyrimStartupForms.dll', 'SkyrimStartupForms.fast'}
COUNTS = {'beta1': 42, 'clients': 37, 'core': 29, 'vfs': 4}
TEMPLATE_PIN = 'C' * 64
BULK = 'SkyrimStartupBulk.fast'


def base_manifest():
    payload = {}
    for layer, names in (('vfs', VFS), ('clients', CLIENTS),
                         ('core', beta.BASE | beta.MORE | {'StartupD3DCache.dll'})):
        for name in names:
            payload[name] = dict(layer=layer, sha=digest(name.encode()))
    payload[BULK]['sha'] = beta.SWITCH_SHA
    payload['StartupD3DCache.dll']['sha'] = beta.D3D_SHA
    return dict(schema=1, mo2=digest(b'mo2'), runtime=digest(b'game'), payload=payload,
                prior={k: digest(b'base-' + k.encode()) for k in VFS},
                dependencies=beta.CLIENT_DEPENDENCIES.copy(), required={'version.bin': digest(b'address')},
                loader={'skse.exe': digest(b'loader')},
                blocked=[f'Old{i}.audit' for i in range(55)] + [beta.PAGES])


def template():
    """Create the 32-file manager interface from the tracked pre-D3D transforms."""
    src = (beta.ROOT / 'startup/kit/manage.py').read_text(encoding='utf8').encode()
    shared = common.standalone(src, 'REPLACE_WITH_MANIFEST_DIGEST', 'B' * 64)
    return clients.manager(shared, 'B' * 64, TEMPLATE_PIN, CLIENTS - beta.CLIENT_DEPENDENCIES.keys())


def launchers():
    files = {}
    for action in ('검사', '적용', '확인', '복원'):
        name = action + '.cmd'
        data = (beta.ROOT / 'startup/kit' / name).read_bytes()
        files[name] = data.replace(b' --photos', b' --mode clients')
    return files


def standalone(source, filename=__file__):
    env = {'__name__': 'fixture', '__file__': str(filename)}
    exec(compile(source, 'manage.py', 'exec'), env)
    return env


class Manifest(unittest.TestCase):
    def test_extends_without_mutating_base_or_relaxing_common_requirements(self):
        base = base_manifest()
        before = deepcopy(base)
        data = beta.extend_manifest(base)
        self.assertEqual(base, before)
        for k in ('schema', 'mo2', 'runtime', 'prior', 'required', 'loader'):
            self.assertEqual(data[k], base[k])
        rows = data['payload']
        for name, row in base['payload'].items():
            if name != 'usvfs_x64.dll':
                self.assertEqual(rows[name], row)
        self.assertEqual(rows['usvfs_x64.dll'], dict(layer='vfs', sha=beta.VFS_SHA))
        self.assertEqual({k for k, v in rows.items() if v['layer'] == 'clients'}, CLIENTS)
        self.assertEqual({layer: sum(r['layer'] == layer for r in rows.values()) for layer in COUNTS},
                         dict(vfs=4, core=25, clients=8, beta1=5))
        self.assertEqual(set(data['blocked']), (set(base['blocked']) - {beta.PAGES}) |
                         {'StartupFontCache.audit', 'SkyrimStartupFastFind.audit'})
        self.assertEqual(len(data['blocked']), 57)
        self.assertEqual(data['client_dependencies'], base['dependencies'])
        self.assertEqual(len(data['dependencies']), 10)
        self.assertNotIn('EngineFixes.toml', data['dependencies'])
        self.assertEqual(set(data['beta1_loader']), {'d3dx9_42.dll'})
        self.assertNotIn('d3dx9_42.dll', data['loader'])
        with self.assertRaises(ValueError):
            beta.extend_manifest(data)

    def test_invalid_pins_layers_and_intersections(self):
        for table in ('payload', 'required', 'dependencies', 'client_dependencies'):
            with self.subTest(table=table), self.assertRaisesRegex(ValueError, 'blocked'):
                meta = beta.extend_manifest(base_manifest())
                meta['blocked'][0] = next(iter(meta[table])).lower()
                beta.validate_manifest(meta)
        for change in (lambda d: d['payload']['StartupVMSync.dll'].update(sha='0' * 64),
                       lambda d: d['payload']['ActiveStartup.dll'].update(layer='clients'),
                       lambda d: d['dependencies'].update({'EngineFixes.toml': 'X'}),
                       lambda d: d['loader'].update(d['beta1_loader']),
                       lambda d: d['client_dependencies'].pop('SkyPatcher.dll'),
                       lambda d: d['blocked'].append('../bad')):
            with self.subTest(change=change), self.assertRaises(ValueError):
                meta = beta.extend_manifest(base_manifest())
                change(meta)
                beta.validate_manifest(meta)
        base = base_manifest()
        base['dependencies']['SkyPatcher.dll'] = 'wrong'
        with self.assertRaises(ValueError):
            beta.extend_manifest(base)

    def test_portability_full_layer_contract(self):
        meta = beta.extend_manifest(base_manifest())
        deps, blocked = portability.rules(meta)
        self.assertEqual(deps, meta['required'] | meta['dependencies'])
        self.assertTrue({beta.FASTFIND, beta.PAGES, 'StartupFontCache.audit', 'StartupVMSync.dll'} <= blocked)
        self.assertTrue(portability.assess(meta, deps, meta['loader'], set())['passed'])
        for k in deps:
            with self.subTest(name=k):
                self.assertFalse(portability.assess(meta, deps | {k: 'wrong'}, meta['loader'], set())['passed'])
        self.assertFalse(portability.assess(meta, deps, meta['loader'], {beta.PAGES})['passed'])

    def test_manager_pin_and_template_drift(self):
        raw = template()
        pin = digest(b'new')
        patched = beta.patch_manage(raw, TEMPLATE_PIN, pin)
        env = standalone(patched)
        self.assertEqual(env['PIN'], pin)
        self.assertEqual(env['MODES'], ('beta1', 'clients', 'core', 'vfs'))
        self.assertNotIn(TEMPLATE_PIN.encode(), patched)
        self.assertNotIn(b'from startup.', patched)
        self.assertNotIn(b'--photos', patched)
        self.assertNotIn(b'--wait', patched)
        for drift in (raw + b"\nPIN='other'", raw.replace(TEMPLATE_PIN.encode(), b'bad'),
                      raw.replace(b"default='clients'", b"default='core'"),
                      raw.replace(b'def source(', b'def sources(')):
            with self.assertRaises(ValueError):
                beta.patch_manage(drift, TEMPLATE_PIN, pin)

    def test_launchers_default_and_drift(self):
        cmd = launchers()
        self.assertEqual(beta.patch_launchers(cmd.copy()), cmd)
        for name in ('검사.cmd', '적용.cmd'):
            self.assertEqual(cmd[name].count(b'--mode clients'), 2)
            with self.assertRaisesRegex(ValueError, 'launcher'):
                beta.patch_launchers(cmd | {name: cmd[name].replace(b'--mode clients', b'--mode beta1', 1)})
        for name in ('확인.cmd', '복원.cmd'):
            self.assertNotIn(b'--mode', cmd[name])

    def test_asset_root_and_native_search_order(self):
        with patch.dict(os.environ):
            os.environ.pop('SKYRIM_ASSET_ROOT', None)
            self.assertEqual(beta.asset_root(), beta.ROOT)
            os.environ.update(SKYRIM_ASSET_ROOT='other', SKYRIM_BUILD_ROOT='native-root')
            self.assertEqual(beta.asset_root(), Path('other'))
            self.assertEqual(list(beta._build_roots()), [Path('native-root/SkyrimStartup/native'),
                Path('G:/skyrim-build/SkyrimStartup/native'), beta.ROOT / 'build', Path('other/build')])


def extended_path(path):
    text = str(path)
    return Path('\\\\?\\UNC\\' + text[2:] if text.startswith('\\\\') else '\\\\?\\' + text)


class TemporaryTest(unittest.TestCase):
    def setUp(self):
        forbidden = (beta.DIST, beta.DIRECT, Path(r'G:\TAKEALOOK'))
        self.folder = self.enterContext(beta.safe_temp_dir(forbidden, 'ss-beta1-test-'))

    @staticmethod
    def put(path, data):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        return digest(data)


class ArchiveAndPaths(TemporaryTest):
    def test_verified_zip_binds_receipt_manifest_and_members(self):
        proof = self.folder / 'proof.json'
        manifest = json.dumps({'payload': {'file': {'sha': digest(b'yes')}}}).encode()
        files = {'payload/file': b'yes', 'manifest.json': manifest}

        def write(payload):
            body = beta.archive(payload)
            name = 'test-' + digest(body)[:10] + '.zip'
            self.put(self.folder / name, body)
            return dict(sha256=digest(body), manifest=digest(manifest), archive=name)

        def load(rec):
            self.put(proof, json.dumps(rec).encode())
            return beta._verified_files(proof, self.folder, 'test-')

        rec = write(files)
        self.assertEqual(load(rec), files)
        for bad in (rec | {'archive': '../' + rec['archive']}, rec | {'manifest': 'X'},
                    rec | {'sha256': rec['sha256'][:10] + '0' * 54}, write(files | {'payload/file': b'wrong'}),
                    write(files | {'../extra': b'bad'}), write(files | {'PAYLOAD/File': b'bad'})):
            with self.subTest(bad=bad['archive']), self.assertRaises(ValueError):
                load(bad)

    def test_pinned_candidates_and_previous_archive_fallback(self):
        old = self.folder / 'old.zip'
        key = 'payload/Test.dll'
        data = b'pinned'
        self.put(old, beta.archive({key: data}))
        bad = self.folder / 'wrong.dll'
        self.put(bad, b'wrong')
        with patch.object(Path, 'glob', return_value=[old]):
            self.assertEqual(beta._pinned(key, digest(data), [bad], b'wrong'), data)
            with self.assertRaises(FileNotFoundError):
                beta._pinned(key, digest(b'unavailable'), [bad])
        self.assertEqual(beta._pinned(key, digest(b'wrong'), [bad]), b'wrong')
        self.assertEqual(beta._pinned(key, digest(data), [], data), data)

    def test_temp_and_output_guards_precede_creation(self):
        source = self.folder / 'MO'
        source.mkdir()
        other = self.folder / 'MO-other'
        self.assertEqual(beta.ensure_outside(other, source, 'out'), other)
        for target in (source, source / 'sub', other / '..' / 'MO/result.json'):
            with self.assertRaisesRegex(ValueError, 'outside MO2'):
                beta.ensure_outside(target, source, 'out')
        for action, fn in (('rehearse', beta.drill), ('check', beta.check_live)):
            with self.subTest(action=action), patch.object(tempfile, 'tempdir', str(source)), \
                    patch.object(tempfile, 'TemporaryDirectory') as tmp:
                with self.assertRaisesRegex(ValueError, 'temporary folder'):
                    fn(source, self.folder / 'absent')
                tmp.assert_not_called()
            with patch.object(beta, fn.__name__) as run:
                with self.assertRaisesRegex(ValueError, '--out'):
                    beta.main([action, '--source', str(source), '--out', str(source / 'result.json')])
                run.assert_not_called()
            self.assertEqual(list(source.iterdir()), [])

    def test_extended_paths_and_existing_parent_identity(self):
        source = self.folder / 'MO'
        source.mkdir()
        extended = extended_path(source)
        for target, base in ((extended, source), (extended / 'report.json', source),
                             (source / 'report.json', extended)):
            with self.subTest(target=target), self.assertRaisesRegex(ValueError, 'outside MO2'):
                beta.ensure_outside(target, base, '--out')
        self.assertEqual(beta._plain_path(r'\\?\UNC\server\share\MO'), Path(r'\\server\share\MO'))
        self.assertEqual(extended_path(r'\\server\share\MO'), Path(r'\\?\UNC\server\share\MO'))
        self.assertEqual(beta._plain_path(r'\\.\UNC\server\share\MO'), Path(r'\\server\share\MO'))
        alias = self.folder / 'alias'
        alias.mkdir()
        with patch.object(os.path, 'samefile', side_effect=lambda path, base: path == alias and base == source):
            with self.assertRaisesRegex(ValueError, 'outside MO2'):
                beta.ensure_outside(alias / 'missing/report.json', source, '--out')
        self.assertEqual(list(source.iterdir()), [])

    def test_nested_share_and_local_unc_boundaries(self):
        # Model the names returned by Windows without contacting an SMB server.
        share = Path(r'\\host\kits\MO')
        report = Path(r'\\HOST\reports\result.json')
        local = Path(r'C:\kits\MO')
        with patch.object(Path, 'resolve', lambda path: path), patch.object(Path, 'exists', return_value=False):
            for target, base in ((report, share), (report.parent, share), (report, local), (local, share)):
                with self.subTest(target=target, base=base), self.assertRaisesRegex(ValueError, 'outside MO2'):
                    beta.ensure_outside(target, base, '--out')
            sibling = Path(r'\\HOST\kits\reports\result.json')
            self.assertEqual(beta.ensure_outside(sibling, share, '--out'), sibling)

    def test_forbidden_device_alias_and_cross_drive_junction(self):
        self.assertEqual(beta._plain_path(r'\\.\C:\kits\MO'), Path(r'C:\kits\MO'))
        device = Path(str(extended_path(self.folder)).replace('\\\\?\\', '\\\\.\\', 1))
        junction = Path(r'X:\linked') if self.folder.drive.casefold() != 'x:' else Path(r'Y:\linked')
        resolve = Path.resolve

        def mapped(path):
            return self.folder if path == junction else resolve(path)

        with patch.object(Path, 'resolve', mapped), patch.object(tempfile, 'tempdir', str(self.folder)), \
                patch.object(tempfile, 'TemporaryDirectory') as temp:
            for forbidden in (device, junction):
                with self.subTest(forbidden=forbidden), self.assertRaisesRegex(ValueError, 'temporary folder'):
                    beta.safe_temp_parent((self.folder / 'unrelated', forbidden))
            temp.assert_not_called()

    def test_temp_creation_falls_back_after_permission_error(self):
        first, second = self.folder / 'read-only', self.folder / 'usable'
        first.mkdir()
        second.mkdir()
        attempts = []
        create = tempfile.TemporaryDirectory

        def attempt(*, prefix, dir):
            attempts.append(dir)
            if dir == first:
                raise PermissionError('read-only')
            return create(prefix=prefix, dir=dir)

        with patch.object(tempfile, 'tempdir', None), patch.dict(os.environ, TMPDIR=str(first), TEMP=str(second), TMP=''), \
                patch.object(tempfile, 'TemporaryDirectory', side_effect=attempt):
            with beta.safe_temp_dir(self.folder / 'MO', 'fallback-') as tmp:
                self.assertEqual(tmp.parent, second)
                self.assertTrue(tmp.is_dir())
            self.assertEqual(attempts, [first, second])
            self.assertFalse(tmp.exists())

    def test_tmp_environment_rejected_before_tempfile_probe(self):
        source = self.folder / 'MO'
        source.mkdir()
        for key in ('TMPDIR', 'TEMP', 'TMP'):
            with self.subTest(key=key), patch.dict(os.environ, {key: str(source / 'unused')}), \
                    patch.object(tempfile, 'tempdir', str(self.folder)), patch.object(tempfile, 'gettempdir') as probe:
                with self.assertRaisesRegex(ValueError, 'temporary folder'):
                    beta.check_live(source, self.folder / 'absent')
                probe.assert_not_called()
        self.assertEqual(list(source.iterdir()), [])

    def test_no_temp_environment_and_cwd_inside_mo_never_probe(self):
        source = self.folder / 'MO'
        source.mkdir()
        with patch.dict(os.environ, TMPDIR='', TEMP='', TMP=''), patch.object(tempfile, 'tempdir', None), \
                patch.object(Path, 'cwd', return_value=source), patch.object(tempfile, 'gettempdir') as probe, \
                patch.object(tempfile, 'TemporaryDirectory') as temp:
            # Simulate a machine where none of the Windows defaults exist.
            with patch.object(Path, 'is_dir', lambda path: path == source):
                with self.assertRaisesRegex(ValueError, 'temporary folder'):
                    beta.check_live(source, self.folder / 'absent')
            with patch.object(beta, '_default_temp_parents', return_value=[source, self.folder]):
                self.assertEqual(beta.safe_temp_parent(source), self.folder)
            probe.assert_not_called()
            temp.assert_not_called()
        self.assertEqual(list(source.iterdir()), [])


def synthetic_kit():
    """Pin synthetic bytes, so no game, build output or private trial tree is needed."""
    meta = beta.extend_manifest(base_manifest())
    files = launchers()
    for name, row in meta['payload'].items():
        blob = b'switch' if row['sha'] == beta.SWITCH_SHA else b'trial-' + name.encode()
        files['payload/' + name] = blob
        row['sha'] = digest(blob)
    for key in ('dependencies', 'client_dependencies', 'beta1_loader'):
        meta[key] = {k: digest(b'original-' + k.encode()) for k in meta[key]}
    files['manifest.json'] = json.dumps(meta).encode()
    files['manage.py'] = beta.patch_manage(template(), TEMPLATE_PIN, digest(files['manifest.json']))
    return meta, files


class Manager(TemporaryTest):
    @classmethod
    def setUpClass(cls):
        cls.meta, cls.files = synthetic_kit()

    def setUp(self):
        super().setUp()
        self.root = self.folder / '작은 모드팩'
        self.kit = self.folder / '받은 파일'
        self.overwrite = self.root / VIRTUAL
        mod = self.root / 'mods/원본'
        self.plugins = mod / 'SKSE/Plugins'
        self.game = mod / 'Root'
        for key, blob in self.files.items():
            self.put(self.kit / key, blob)
        self.put(self.root / 'ModOrganizer.exe', b'mo2')
        self.put(self.root / 'Stock Game/SkyrimSE.exe', b'game')
        self.put(self.root / 'profiles/시험/modlist.txt', '+원본\r\n-비활성\r\n'.encode())
        ini = ('gameName=Skyrim Special Edition\r\nselected_profile=시험\r\ngamePath=' +
               (self.root / 'Stock Game').as_posix() + '\r\n')
        self.put(self.root / 'ModOrganizer.ini', ini.encode())
        self.put(self.overwrite / 'user.ini', b'user settings')
        self.put(self.plugins / 'version.bin', b'address')
        self.put(self.game / 'skse.exe', b'loader')
        self.put(self.plugins / 'EngineFixes.toml', b'[Patches]\nbFormCaching=true\n')
        self.put(self.root / 'mods/비활성/SKSE/Plugins' / beta.FASTFIND, b'not enabled')
        for k in VFS:
            self.put(self.root / k, b'base-' + k.encode())
        for table, dest in (('dependencies', self.plugins), ('beta1_loader', self.game)):
            for k in self.meta[table]:
                self.put(dest / k, b'original-' + k.encode())
        self.env = standalone(self.files['manage.py'], self.kit / 'manage.py')
        self.manager = self.env['Kit'](self.root, self.kit, self.env['PIN'])

    def test_all_modes_byte_restoration_and_fastfind_state(self):
        before = snapshot(self.root)
        for mode, n in COUNTS.items():
            for fastfind in (True, False):
                with self.subTest(mode=mode, fastfind=fastfind):
                    if mode == 'vfs' and not fastfind:
                        with self.assertRaisesRegex(ValueError, '--no-fastfind'):
                            self.manager.check(mode, False, False)
                        continue
                    checked = self.manager.check(mode, False, fastfind)
                    self.assertEqual(snapshot(self.root, (VAULT,)), before)
                    enabled = self.manager.enable(mode, False, False, fastfind)
                    self.assertEqual(enabled, self.manager.verify())
                    self.assertEqual(checked['files'], enabled['files'])
                    self.assertEqual(len(checked['files']), n - int(not fastfind))
                    self.assertEqual((self.overwrite / beta.FASTFIND).exists(), fastfind and mode != 'vfs')
                    self.assertIs(json_load(self.manager.live / 'state.json')['fastfind'], fastfind)
                    self.manager.restore()
                    self.assertEqual(snapshot(self.root, (VAULT,)), before)
        for args in (('clients', True), ('tested', False), ('core', False, 1)):
            with self.assertRaises(ValueError):
                self.manager.choose(*args)

    def test_state_tampering_blocks_load_verify_and_restore(self):
        self.manager.enable('clients', False, False, False)
        state = self.manager.live / 'state.json'
        record = json_load(state)
        for value in (True, 0, None, 'false', 'absent'):
            changed = record | {'fastfind': value}
            if value == 'absent':
                changed.pop('fastfind')
            self.put(state, json.dumps(changed).encode())
            for fn in (self.manager.load, self.manager.verify, self.manager.restore):
                with self.subTest(value=value, fn=fn.__name__), self.assertRaises(ValueError):
                    fn()
            self.assertTrue((self.overwrite / 'StartupVMSync.dll').is_file())
        self.put(state, json.dumps(record).encode())
        self.manager.restore()

    def test_valid_smaller_state_cannot_retire_full_installation(self):
        state = self.manager.live / 'state.json'
        self.manager.enable('clients', False, False)
        smaller = state.read_bytes()
        self.manager.restore()
        self.manager.enable('beta1', False, False)
        self.assertEqual(len(json_load(state)['files']), 42)
        self.put(state, smaller)
        self.assertEqual(len(self.manager.load()['files']), 37)
        before = snapshot(self.root)
        for fn in (self.manager.verify, self.manager.restore):
            with self.subTest(action=fn.__name__), self.assertRaisesRegex(ValueError, 'overwrite'):
                fn()
            self.assertTrue(self.manager.live.is_dir())
            self.assertEqual(snapshot(self.root), before)

    def test_casefold_occupied_destination_and_unrecorded_trial(self):
        name = 'EngineFixes.dll'
        path = self.overwrite / name.lower()
        original = (self.plugins / name).read_bytes()
        self.put(path, original)
        exists = self.env['exists']

        def case_sensitive(p):
            # Simulate a miss on the canonical spelling even on ordinary NTFS.
            return False if p.parent == self.overwrite and p.name == name else exists(p)

        with patch.dict(self.env, exists=case_sensitive):
            with self.assertRaisesRegex(ValueError, 'overwrite.*EngineFixes'):
                self.manager.check('beta1', False)
            self.manager.enable('clients', False, False)
            self.manager.verify()
            self.put(path, self.files['payload/' + name])
            for fn in (self.manager.verify, self.manager.restore):
                with self.assertRaisesRegex(ValueError, 'overwrite.*EngineFixes'):
                    fn()
            self.put(path, original)
            self.manager.restore()
            self.assertEqual(path.read_bytes(), original)

    def test_selected_case_duplicate_blocks_verify_and_restore(self):
        self.manager.enable('beta1', False, False)
        self.assertIn('EngineFixes.dll', [p.name for p in self.overwrite.iterdir()])
        before = snapshot(self.root)
        iterdir = Path.iterdir

        def with_duplicate(path):
            yield from iterdir(path)
            if path == self.overwrite:
                yield path / 'enginefixes.dll'

        for fn in (self.manager.verify, self.manager.restore):
            with self.subTest(action=fn.__name__), patch.object(Path, 'iterdir', with_duplicate), \
                    self.assertRaisesRegex(ValueError, '대소문자 중복 시험 파일 enginefixes.dll'):
                fn()
            self.assertTrue(self.manager.live.is_dir())
            self.assertEqual(snapshot(self.root), before)

    def test_unrecorded_switch_blocks_verify_and_restore(self):
        self.manager.enable('clients', False, False, False)
        self.put(self.overwrite / beta.FASTFIND.lower(), b'not a known hash')
        before = snapshot(self.root)
        for fn in (self.manager.verify, self.manager.restore):
            with self.assertRaisesRegex(ValueError, beta.FASTFIND):
                fn()
            self.assertEqual(snapshot(self.root), before)

    def test_unselected_replacements_from_mod_or_overwrite_only_block_trial_hash(self):
        before = snapshot(self.root)
        for k in self.meta['dependencies'].keys() & self.meta['payload'].keys():
            original = (self.plugins / k).read_bytes()
            for folder in (self.overwrite, self.plugins):
                path = folder / k
                for mode in ('clients', 'core', 'vfs'):
                    if mode == 'clients' and k in CLIENTS:
                        continue
                    with self.subTest(mode=mode, k=k, provider=folder.name):
                        self.put(path, original)
                        self.manager.check(mode, False)
                        self.put(path, self.files['payload/' + k])
                        with self.assertRaisesRegex(ValueError, k):
                            self.manager.check(mode, False)
                if folder == self.overwrite:
                    path.unlink()
                else:
                    self.put(path, original)
        self.assertEqual(snapshot(self.root), before)

    def test_direct_overwrite_check_even_with_an_original_provider(self):
        name = 'EngineFixes.dll'
        self.put(self.overwrite / name.lower(), self.files['payload/' + name])
        providers = self.env['providers']

        def lower(*args, **kwargs):
            return providers(*args, **kwargs) | {name: self.plugins / name}

        with patch.dict(self.env, providers=lower):
            with self.assertRaisesRegex(ValueError, 'overwrite.*EngineFixes'):
                self.manager.check('clients', False)

    def test_orphans_and_audits_across_modes(self):
        for folder in (self.overwrite, self.plugins):
            for mode in COUNTS:
                names = set(beta.AUDITS) | {'Old3.audit'}
                if mode != 'beta1':
                    names.add(beta.PAGES)
                if mode in ('vfs', 'core'):
                    names.add('OARStartup.fastSort')
                if mode == 'vfs':
                    names.update({'SkyrimStartupBulk.dll', 'SkyrimStartupEarly.fast', beta.FASTFIND})
                for name in names:
                    path = folder / name
                    self.put(path, b'orphan')
                    with self.subTest(name=name, mode=mode), self.assertRaisesRegex(ValueError, name):
                        self.manager.check(mode, False)
                    path.unlink()
                if mode != 'vfs':
                    self.put(folder / beta.FASTFIND, b'leftover')
                    with self.assertRaisesRegex(ValueError, beta.FASTFIND):
                        self.manager.check(mode, False, False)
                    (folder / beta.FASTFIND).unlink()

    def test_toml_effective_override_default_and_nonblocking_warnings(self):
        standard = self.plugins / 'EngineFixes.toml'
        custom = self.overwrite / 'EngineFixesCustom.toml'
        for main, override, warning in (
                (b'[Patches]', None, None), (b'', None, None),
                (b'[Patches]\nbFormCaching=false', None, 'bFormCaching=false'),
                (b'[Patches]\nbFormCaching=false', b'[Other]\nenabled=true', 'bFormCaching=false'),
                (b'[Patches]\nbFormCaching=false', b'\xef\xbb\xbf[Patches]\nbFormCaching=true', None),
                (b'[Patches]\nbFormCaching=true', b'[Patches]\nbFormCaching=false', 'bFormCaching=false'),
                (b'[bad', None, 'EngineFixes.toml'), (b'', b'\xff', 'EngineFixesCustom.toml'),
                (b'[Patches]\nbFormCaching=1', None, '해석 실패'), (None, None, 'EngineFixes.toml')):
            with self.subTest(main=main, override=override):
                for path, data in ((standard, main), (custom, override)):
                    if data is None:
                        path.unlink(missing_ok=True)
                    else:
                        self.put(path, data)
                with redirect_stdout(StringIO()) as out:
                    rec = self.manager.check('beta1', False)
                self.assertEqual(len(rec['files']), 42)
                if warning:
                    self.assertIn(warning, ' '.join(rec['warnings']))
                    self.assertIn(warning, out.getvalue())
                else:
                    self.assertEqual(rec['warnings'], [])
                    self.assertEqual(out.getvalue(), '')
                self.assertEqual(self.manager.check('clients', False)['warnings'], [])

    def test_default_does_not_fall_back_or_ignore_wrong_payload(self):
        (self.plugins / 'SkyPatcher.dll').unlink()
        with self.assertRaisesRegex(ValueError, 'SkyPatcher'):
            self.manager.enable('clients', False, False)
        self.manager.check('core', False)
        self.put(self.kit / 'payload/StartupVMSync.dll', b'damaged')
        with self.assertRaisesRegex(ValueError, 'StartupVMSync'):
            self.manager.check('core', False)
        self.assertFalse(self.manager.vault.exists())


    def invoke_cli(self, script, root, stage, flags=(), *, expected=0):
        # Run the shipped entry point and parser without starting tasklist or
        # touching any real lock. All roots are below this test's temporary dir.
        self.assertTrue(script.is_relative_to(self.folder))
        self.assertTrue(root.is_relative_to(self.folder))
        self.env['HERE'] = script.parent
        self.env['ensure_idle'] = lambda: None
        argv = [str(script), stage, '--root', str(root), *flags]
        with patch.object(sys, 'argv', argv), redirect_stdout(StringIO()) as out:
            if expected:
                with self.assertRaises(ValueError) as err:
                    self.env['main']()
                return str(err.exception)
            self.env['main']()
        return out.getvalue()

    def test_cli_default_vfs_option_and_restore_message(self):
        script = self.kit / 'manage.py'
        self.assertIn('clients 37 개 파일', self.invoke_cli(script, self.root, 'check'))
        self.assertIn('--no-fastfind', self.invoke_cli(script, self.root, 'check',
                      ('--mode', 'vfs', '--no-fastfind'), expected=2))
        self.invoke_cli(script, self.root, 'enable', ('--no-fastfind',))
        self.assertIn('clients 36 개 파일', self.invoke_cli(script, self.root, 'verify'))
        message = self.invoke_cli(script, self.root, 'restore')
        for path in beta.CACHES:
            self.assertIn(path, message)

    @contextmanager
    def isolated_workspace(self):
        # Keep synthetic receipts and archives away from release directories.
        bundles = self.folder / 'bundles'
        reports = self.folder / 'reports'
        body = beta.archive(self.files)
        name = 'fixture.zip'
        proof = dict(archive=name, sha256=digest(body), manifest=self.env['PIN'])
        self.put(bundles / name, body)
        self.put(reports / 'package.json', json.dumps(proof).encode())
        hashes = {k: v['sha'] for k, v in self.meta['payload'].items()}
        pins = dict(VFS_SHA=hashes['usvfs_x64.dll'], D3D_SHA=hashes['StartupD3DCache.dll'],
                    SWITCH_SHA=hashes[BULK], CORE_EXTRA={k: hashes[k] for k in beta.CORE_EXTRA},
                    BETA_EXTRA={k: hashes[k] for k in beta.BETA_EXTRA},
                    CLIENT_DEPENDENCIES=self.meta['client_dependencies'],
                    DEPENDENCIES=self.meta['dependencies'], BETA1_LOADER=self.meta['beta1_loader'])
        with patch.multiple(beta, DIST=bundles, DIRECT=reports, invoke=self.invoke_cli, **pins), \
                patch.object(beta, 'access', return_value=nullcontext()) as access, \
                patch.object(tempfile, 'tempdir', str(self.folder)):
            yield access

    def test_rehearse_and_check_cli_with_isolated_source(self):
        before = snapshot(self.root)
        with self.isolated_workspace() as access, redirect_stdout(StringIO()):
            for action in ('rehearse', 'check'):
                out = self.folder / (action + '.json')
                result = beta.main([action, '--source', str(self.root), '--out', str(out)])
                self.assertEqual(json_load(out), result)
                self.assertEqual(snapshot(self.root), before)
                if action == 'rehearse':
                    access.assert_called_once_with(self.root, False, '시험')
                    self.assertTrue(result['original_accepted'] and result['leftover_replacement_rejected'])
                    self.assertTrue(result['form_caching_warning'] and result['orphan_switch_rejected'])
                    self.assertEqual(result['beta1_loader_rejected'], ['d3dx9_42.dll'])
                    self.assertEqual(result['missing_and_mismatch_rejected'], sorted(self.meta['dependencies']))
                    self.assertEqual(len(result['conflict_rejected']), 7)
                    rows = result['runs']
                    self.assertTrue(all(r['restored'] and r['verified'] for r in rows))
                else:
                    rows = result['modes']
                    self.assertTrue(result['live_readonly'] and all(r['passed'] for r in rows))
                    self.assertTrue(result['passed'] and result['default_passed'])
                    self.assertTrue(all(r['error'] is None and r['warnings'] == [] for r in rows))
                self.assertEqual([(r['mode'], r['fastfind'], r['count']) for r in rows],
                                 [('beta1', True, 42), ('clients', True, 37), ('core', True, 29),
                                  ('vfs', True, 4), ('clients', False, 36)])
                self.assertFalse(list(self.folder.glob('ss-beta1-*')))

    def test_missing_beta_dependency_collects_all_modes_and_saves_before_failure(self):
        (self.plugins / 'LoadAccel.dll').unlink()
        before = snapshot(self.root)
        report = self.folder / 'partial.json'
        with self.isolated_workspace():
            result = beta.check_live(self.root, beta.DIRECT / 'package.json')
            self.assertFalse(result['passed'])
            self.assertTrue(result['default_passed'])
            rows = result['modes']
            self.assertEqual([(r['mode'], r['fastfind'], r['count'], r['passed']) for r in rows],
                             [('beta1', True, 42, False), ('clients', True, 37, True),
                              ('core', True, 29, True), ('vfs', True, 4, True), ('clients', False, 36, True)])
            self.assertIn('LoadAccel.dll', rows[0]['error'])
            self.assertTrue(all(not r['error'] for r in rows[1:]))
            self.assertTrue(all(r['warnings'] == [] for r in rows))
            with redirect_stdout(StringIO()) as output, self.assertRaisesRegex(ValueError, '검사에 실패'):
                beta.main(['check', '--source', str(self.root), '--out', str(report)])
            self.assertEqual(json_load(report), result)
            self.assertEqual(json.loads(output.getvalue()), result)
            self.assertEqual(snapshot(self.root), before)


def sample_report():
    effects = dict(A1=377, V1=378, only_in_V1=['Armor XP Cooldown'], duration_sec=30)
    return dict(vmsync=dict(passed=8, median=50.833, mean=51.0835, min=49.957, max=52.885,
                           runs=[dict(tag='V1', mo_to_ready_sec=50.74, completed=12, waits=1,
                                      d3d_cache=dict(hits=118, loaded=84, written=0, ioErrors=0),
                                      font_cache=dict(loadedFonts=22, fontsHit=22, fontsMiss=0,
                                                      writtenFonts=0, ioErrors=0))]),
                bgvm_ab_baseline={'S': {'mean': 56.249}, 'A': {'mean': 53.117, 'runs': {'A1': 53.996}}},
                save_integrity=dict(stock_source='integrityTrial/A1', stock_sec=175.774,
                                    beta1_source='vmsyncTrial/V1', beta1_sec=50.74, skse_plugins=43,
                                    skse_exact=40, mcm_count=109, only_in_A1=['fadeTattoos_mcm'],
                                    only_in_V1=['fadetattoos_mcm'], active_effects=dict(before=effects, after=effects)),
                fastfind_audit=dict(mode=1, checked=258569, different=0, openDifferent=0),
                companion=dict(archive='SkyrimStartup-RootFolders-135-34A54D2CC7.zip'))


class Packaging(TemporaryTest):
    def test_pack_synthetic_bytes_idempotence_collision_and_portability(self):
        meta, files = synthetic_kit()
        for k in meta['payload'].keys() - set(VFS):
            self.put(self.folder / '.local/vmsyncTrial/held' / k, files['payload/' + k])
        bundles = self.folder / 'bundles'
        reports = self.folder / 'verification/fixture'
        with patch.multiple(beta, DIST=bundles, DIRECT=reports, asset_root=lambda: self.folder,
                            contents=files.copy, summarize_trials=sample_report), redirect_stdout(StringIO()):
            proof = beta.pack()
            dest = bundles / proof['archive']
            self.assertEqual(sha(dest), proof['sha256'])
            self.assertEqual(proof['archive'], beta.PREFIX + proof['sha256'][:10] + '.zip')
            self.assertEqual(proof['payload_counts'], COUNTS)
            self.assertEqual(json_load(reports / 'package.json'), proof)
            self.assertEqual(json_load(reports / 'comparison.json'), sample_report())
            with ZipFile(dest) as z:
                self.assertEqual(digest(z.read('manifest.json')), proof['manifest'])
                self.assertEqual(z.read('README.md').decode(), beta.guide(sample_report()))
            self.assertEqual((reports / 'RESULTS.md').read_text(encoding='utf8'),
                             beta.render_results(sample_report(), proof))
            with patch.object(portability, 'local', return_value=dest):
                self.assertEqual(portability.package('fixture', base=self.folder), meta)
            with patch.object(beta, 'write_once') as write:
                self.assertEqual(beta.pack(), proof)
                write.assert_not_called()
            self.put(dest, b'preserve existing')
            with self.assertRaisesRegex(ValueError, 'collision'):
                beta.pack()
            self.assertEqual(dest.read_bytes(), b'preserve existing')

    def test_guide_and_results_keep_measurement_scope_and_cautions(self):
        doc = sample_report()
        rec = dict(archive='fixture.zip', sha256='A' * 64, manifest='B' * 64)
        for text in (beta.guide(doc), beta.render_results(doc, rec)):
            for term in ('clients', '기본', '37', '--mode beta1', '42', '6/6', '1/6', 'V1..V8',
                         '8/8 PASS', '50.833초', '51.0835초', 'core', '29', 'vfs', '실구동 미확인',
                         '사전 생성된 D3D 캐시(84건, 118/118 적중)', '폰트 캐시(22종, 22/22 적중)',
                         '42파일 Beta 1 구성의 빈 캐시 최초 실행 시간은 미확인',
                         '세이브 무결성 PASS', 'integrityTrial/A1', '175.774초', 'vmsyncTrial/V1', '50.740초',
                         '저장 전과 재로드 후 모두 활성 효과는 A1 377개, V1 378개', 'Armor XP Cooldown',
                         'bgvmAbTrial', '53.996초', 'fadeTattoos_mcm', 'fadetattoos_mcm', '109',
                         'mods\\', '--no-fastfind', '258,569', 'different=0, openDifferent=0',
                         'StartupVMSync', 'ActiveToolhelpFast', 'Infinity UI', 'bFormCaching=true',
                         doc['companion']['archive'], '복원.cmd', '외부 재배포 법률 검토', *beta.CACHES):
                with self.subTest(term=term):
                    self.assertIn(term, text)

    def test_mcm_preserves_raw_case_and_detects_loss(self):
        def world(names):
            return {'papyrus_mcm': {'ok': True, 'data': dict(scripts=names, returned=len(names),
                                                           total=len(names), truncated=False)}}
        a = world(['same', 'Test'])
        v = world(['same', 'test'])
        diff = beta._mcm(a, v)
        self.assertFalse(diff['mcm_raw_equal'])
        self.assertTrue(diff['mcm_casefold_equal'])
        self.assertEqual(diff['only_in_A1'], ['Test'])
        self.assertEqual(diff['only_in_V1'], ['test'])
        self.assertFalse(beta._mcm(a, world(['same']))['mcm_casefold_equal'])
        v['papyrus_mcm']['data']['truncated'] = True
        with self.assertRaises(ValueError):
            beta._mcm(a, v)

    def test_effects_cross_check_raw_counts_and_duplicate_instances(self):
        def world(effects):
            return {'effects': dict(ok=True, data=dict(count=len(effects), activeEffects=effects))}
        common = dict(effect=dict(formId='base'), spell=dict(formId='spell'), duration=0)
        cooldown = dict(effect=dict(formId='other', name='Armor XP Cooldown'), spell=dict(formId='armor'),
                        duration=30.0)
        a = world([common] * 377)
        v = world([cooldown] + [common] * 377)
        self.assertEqual(beta._active_effects(a, v, [377, 378]),
                         dict(A1=377, V1=378, only_in_V1=['Armor XP Cooldown'], duration_sec=30))
        with self.assertRaises(ValueError):
            beta._active_effects(a, v, [377, 377])
        with self.assertRaises(ValueError):
            beta._active_effects(a, world([cooldown] * 2 + [common] * 376), [377, 378])

    def test_cache_reuse_bound_to_run_and_no_writes(self):
        trial = self.folder / 'V1'
        self.put(trial / 'timing.json', json.dumps(dict(tag='V1', mo_to_ready_sec=3, mo_to_game_sec=1,
                                                         game_to_ready_sec=2)).encode())
        self.put(trial / 'session.json', b'{"label":"V1","game_pid":42}')
        self.put(trial / 'logs/StartupVMSync.log',
                 b'VMSYNC_INIT1 pid=42 armed=1 fallbackSync=0 rollbackFailed=0 error=0 bgVm=0\n'
                 b'VMSYNC_DATA1 pid=42 armed=1 submitted=1 completedRun=1 syncQuest=1 pendingTasks=0 '
                 b'completedDtor=0 addFailed=0 syncFallback=0 nullTasks=0 timeouts=0 unexpectedQuestPending=0 waits=2')
        d3d = trial / 'logs/StartupD3DCache.log'
        font = trial / 'logs/StartupFontCache.log'
        self.put(d3d, b'D3DEND1 pid=42 compile=2 compile2=116 hits=118 loaded=84 written=0 ioErrors=0')
        self.put(font, b'FONTEND1 pid=42 loadedFonts=22 fontsHit=22 fontsMiss=0 writtenFonts=0 ioErrors=0')
        self.assertTrue(beta._vmsync_run(self.folder, 'V1')['passed'])
        for path, field in ((d3d, b'written=0'), (d3d, b'loaded=84'), (font, b'fontsMiss=0'),
                            (font, b'ioErrors=0'), (font, b'pid=42')):
            raw = path.read_bytes()
            self.put(path, raw.replace(field, field + b'1'))
            with self.subTest(field=field), self.assertRaises(ValueError):
                beta._vmsync_run(self.folder, 'V1')
            self.put(path, raw)


@unittest.skipUnless((beta.asset_root() / 'dist').is_dir(), 'read-only dist assets unavailable')
class MeasuredAssets(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.files = beta.contents()
        cls.meta = json.loads(cls.files['manifest.json'])
        cls.report = beta.summarize_trials()

    def test_all_42_bytes_and_base_inheritance(self):
        proof = json_load(beta._proof('shaderCache'))
        base = beta.asset_root() / 'dist' / proof['archive']
        self.assertEqual(sha(base), proof['sha256'])
        with ZipFile(base) as z:
            before = json.loads(z.read('manifest.json'))
            self.assertEqual(digest(z.read('manifest.json')), proof['manifest'])
            self.assertEqual(beta.extend_manifest(before), self.meta)
            for name in z.namelist():
                if name not in ('payload/usvfs_x64.dll', 'README.md', 'manifest.json', 'manage.py'):
                    self.assertEqual(self.files[name], z.read(name), name)
        hashes = {k[8:]: digest(v) for k, v in self.files.items() if k.startswith('payload/')}
        self.assertEqual(len(hashes), 42)
        self.assertEqual(hashes, {k: v['sha'] for k, v in self.meta['payload'].items()})
        held = beta.asset_root() / '.local/vmsyncTrial/held'
        self.assertEqual({k: hashes[k] for k in hashes.keys() - set(VFS)},
                         {p.name: sha(p) for p in held.iterdir() if p.is_file() and p.suffix != '.log'})
        for k in (beta.PAGES, beta.FASTFIND, 'SkyrimStartupEarly.fast'):
            self.assertEqual(self.files['payload/' + k], self.files['payload/' + BULK])

    def test_license_and_source_bytes(self):
        self.assertEqual(sum(k.startswith('licenses/') for k in self.files), 133)
        self.assertEqual(sum(k.startswith('source/') for k in self.files), 52)
        for name, pin in beta.OAR_NOTICES.items():
            self.assertEqual(digest(self.files[f'licenses/oar-deps/{name}/copyright']), pin)
        for group, sources in beta.SOURCES.items():
            folder = beta.ROOT / 'startup' / ('formpages' if group == 'EngineFixes' else group)
            for name in sources:
                self.assertEqual(self.files[f'source/{group}/{name}'], (folder / name).read_bytes())
        self.assertIn(b'Engine Fixes 7.0.20', self.files['source/EngineFixes/UPSTREAM.txt'])

    def test_real_manager_pin_and_mode_selection(self):
        env = standalone(self.files['manage.py'])
        self.assertEqual(env['PIN'], digest(self.files['manifest.json']))
        obj = env['Kit'].__new__(env['Kit'])
        obj.meta = self.meta
        previous = set()
        for mode, n in reversed(COUNTS.items()):
            chosen = obj.choose(mode, False)
            self.assertEqual(len(chosen), n)
            self.assertLess(previous, set(chosen))
            previous = set(chosen)
            if mode != 'vfs':
                self.assertEqual(set(obj.choose(mode, False, False)), previous - {beta.FASTFIND})

    def test_real_timings_integrity_and_audit(self):
        v = self.report['vmsync']
        self.assertEqual([r['tag'] for r in v['runs']], [f'V{i}' for i in range(1, 9)])
        self.assertTrue(all(r['submitted'] == r['completed'] == 59187 for r in v['runs']))
        for run in v['runs']:
            self.assertEqual(run['d3d_cache'], dict(hits=118, loaded=84, written=0, ioErrors=0))
            self.assertEqual(run['font_cache'], dict(loadedFonts=22, fontsHit=22, fontsMiss=0,
                                                     writtenFonts=0, ioErrors=0))
        self.assertEqual((v['passed'], v['median'], v['mean'], v['min'], v['max']),
                         (8, 50.833, 51.0835, 49.957, 52.885))
        ab = self.report['bgvm_ab_baseline']
        self.assertEqual(ab['source'], 'bgvmAbTrial')
        self.assertEqual(ab['A']['runs'], {'A1': 53.996, 'A2': 52.952, 'A3': 52.402})
        self.assertEqual(ab['S']['runs'], {'S1': 55.415, 'S2': 57.144, 'S3': 56.188})
        save = self.report['save_integrity']
        self.assertEqual((save['stock_source'], save['stock_sec'], save['beta1_source'], save['beta1_sec']),
                         ('integrityTrial/A1', 175.774, 'vmsyncTrial/V1', 50.74))
        self.assertTrue(save['passed'] and save['reload_checked'])
        self.assertEqual((save['mcm_raw_equal'], save['mcm_casefold_equal'], save['mcm_count']),
                         (False, True, 109))
        self.assertEqual((save['only_in_A1'], save['only_in_V1']), (['fadeTattoos_mcm'], ['fadetattoos_mcm']))
        for phase in ('before', 'after'):
            self.assertEqual(save['active_effects'][phase], dict(A1=377, V1=378, only_in_V1=['Armor XP Cooldown'],
                                                               duration_sec=30))
        self.assertEqual(self.report['fastfind_audit'], dict(source='wave3bTrial/B1/pair.json', mode=1,
                                                             checked=258569, different=0, openDifferent=0))
        self.assertIn('SkyrimStartup-RootFolders-135-34A54D2CC7.zip', beta.guide(self.report))


if __name__ == '__main__':
    unittest.main()
