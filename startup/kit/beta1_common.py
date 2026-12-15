"""Build the local AE 1.6.1170 Beta 1 kit and exercise its standalone manager."""
import argparse
from collections import Counter
from contextlib import contextmanager
from copy import deepcopy
from inspect import getsource
from io import BytesIO
import json
import os
from pathlib import Path
import re
import statistics
import subprocess
import sys
import tempfile
from textwrap import indent
from zipfile import BadZipFile, ZipFile

ROOT = Path(__file__).resolve().parents[2]
if not __package__:
    if sys.path and Path(sys.path[0]).resolve() == Path(__file__).resolve().parent:
        sys.path.pop(0)
    sys.path.insert(0, str(ROOT))

from startup.commonpack.clients import GROUPS
from startup.commonpack.prepare import BASE, MORE, replace
from startup.kit.manage import (VAULT, VFS, VIRTUAL, access, digest, exists, json_load, local,
                                providers, require, rooted, settings, sha, simple, write_once)
from startup.kit.portability import rules
from startup.kit.rehearse import checked_copy, invoke, snapshot, unpack
from startup.walkcache.build_addon import archive

DIST = ROOT / 'dist'
DIRECT = ROOT / 'verification/beta1Common'
PREFIX = 'SkyrimStartup-AE1170-Beta1-Common-'
MODES = ('beta1', 'clients', 'core', 'vfs')
COUNTS = dict(beta1=42, clients=37, core=29, vfs=4)
FASTFIND = 'SkyrimStartupFastFind.fast'
PAGES = 'SkyrimStartupFormPages.fast'
AUDITS = {'StartupFontCache.audit', 'SkyrimStartupFastFind.audit'}
CACHES = (r'%LOCALAPPDATA%\SkyrimStartup\D3DCache\startup-v1.bin',
          r'%LOCALAPPDATA%\SkyrimStartup\FontCache\fonts-v1.bin')

D3D_SHA = 'B404E2730F9364FF3F6D0AE4555C54EA3FAC9BF011F981E81E349696D684A2E5'
VFS_SHA = '215291FDF18E30F338F5C191FEF40013ACD423DAD77D9315E96256C24295880E'
SWITCH_SHA = '2A92174B1122E287EDB7FC24536CF716814DB2125EE83D00B7AF3A74900E5EAD'
CORE_EXTRA = {
    'StartupFontCache.dll': '46E52826F56549FFAB650036BAF42CF25AC158DB475737FEBFF8E9B8E5321A65',
    'ActiveToolhelpFast.dll': '1AFFF52C53D80738AE7204186E8DC6F58C76239671B6031143AD1188F83D76B3',
    'SkyrimStartupEarly.fast': SWITCH_SHA,
    FASTFIND: SWITCH_SHA,
    'StartupVMSync.dll': '2ECD32849EAA18B63E678BF4544825B824C30A12A7ADBFCF4A0AA2797E97E64A',
}
BETA_EXTRA = {
    'EngineFixes.dll': '9576E6C1235AB2E06E599AD0CFD109FDC545E5789DCF4FC560726E403D220EF0',
    PAGES: SWITCH_SHA,
    'CompassNavigationOverhaul.dll': '76EBF2A101F58C85F14E6183AAF196F00F56DE551E25C607FE7F9AE2C6D22034',
    'LoadAccel.ini': '79157A3FD01E27DC5313AE36FC4032909A575C744F6A0166B2C0F3EDBA9DB697',
    'FasterCellLookup.ini': 'B5D5B2FEEE1F62D35DE0D07CB1F3D4B08FDB926E9CBD7C424C9D34C65D86D5B9',
}
CLIENT_DEPENDENCIES = {
    'po3_KeywordItemDistributor.dll': 'E7526B84193E04CAB0B73735698311A36C0851C3726C7EF6CF57E2C6AA2065CE',
    'OpenAnimationReplacer.dll': 'A433CF83AF7878DCAD14177FD6FF209FBE5DBA5059741F18B4DF82E24400AF4E',
    'SkyPatcher.dll': '8A1CD86768551F7F353C1F53E84F8C7D1C3EE5E33C2FAD8487B0F2B2C4BA8AE6',
}
DEPENDENCIES = CLIENT_DEPENDENCIES | {
    'EngineFixes.dll': '5D1384ACFB523ABD1333F5AF71AF0B7D131B6EBB1A0EE6B3EDFF86FB4C93ADF3',
    'EngineFixes_preload.txt': 'E3B0C44298FC1C149AFBF4C8996FB92427AE41E4649B934CA495991B7852B855',
    'CompassNavigationOverhaul.dll': '4449723B381FA111FA8F21BFDE4E899DCE53001308F0CC1920C55033BF0F51BA',
    'LoadAccel.dll': '09BB5E695F9B0885C1FCE28BF1283B5E7085F0AD996EF59F5A75B4BA5098D31C',
    'LoadAccel.ini': '657ABA800CB61D49E144EF5F2AF26E65CED9B0A6430E82D1835B452BA205C721',
    'FasterCellLookup.dll': 'D254A8040307E7EB54AA27496578C765CE26075042F65169281E629827F1EEFD',
    'FasterCellLookup.ini': '29DB0DF628325816E79533186AC4078B5CF5F1C1DFA6EC5053969CDC230E87FC',
}
BETA1_LOADER = {'d3dx9_42.dll': 'CF366987DA6237559EB6E113EA717EC21762C9EEC3A87D9DC4FA9DDFE7789C26'}
OAR_NOTICES = {
    'cryptopp': '78E4010B682CB94187FE0B57E50116D0BA271EF81104D1DDB35C80C3D81E3169',
    'effolkronium-random': 'D5AB37AA886DE1E568F9E9B23A866854763697C5FED28BF9AF0C6308013CDFE2',
    'imgui': '438F0D4DD95ACD6723A8F2996EC365245DE154FF52A390AA644624AA95AABF2C',
    'mergemapper': '941426CE531974D3F62B05066744C98296E7C6CB5125F7F508F2FA9176E2A3C3',
    'rapidjson': 'A140E5D46FE734A1C78F1A3C3EF207871DD75648BE71FDDA8E309B23AB8B1F32',
}
SOURCES = {
    'earlyviews': ('Early.inl', 'keeparmed.py', 'prepare.py', 'render.py'),
    'EngineFixes': ('Index.h', 'Original.h', 'Plugin.h', 'prepare.py'),
    'compass': ('README.md', 'prepare.py'),
    'fastfind': ('FastFind.h', 'prepare.py'),
    'fonts': ('FontStore.h', 'StartupFontCache.cpp'),
    'toolhelp': ('ToolhelpCache.h', 'ActiveToolhelpFast.cpp'),
    'vmsync': ('VmSyncCore.h', 'StartupVMSync.cpp'),
    'traversal': ('Absent.h', 'Cost.h', 'Prefix.h', 'Watch.h', 'prepare.py'),
    'branches': ('BranchGuard.h', 'BranchPath.h', 'prepare.py'),
}


def validate_manifest(meta):
    rows = meta['payload']
    require(meta['schema'] == 1 and set(meta['prior']) == set(VFS), 'base requirements')
    require(meta['client_dependencies'] == CLIENT_DEPENDENCIES and
            meta['dependencies'] == DEPENDENCIES, 'dependencies')
    require(meta['beta1_loader'] == BETA1_LOADER and BETA1_LOADER.keys().isdisjoint(meta['loader']),
            'beta1 loader')
    expected = {
        'vfs': set(VFS),
        'core': BASE | MORE | {'StartupD3DCache.dll'} | CORE_EXTRA.keys(),
        'clients': {name for group in GROUPS.values() for name in group},
        'beta1': set(BETA_EXTRA),
    }
    require(len(rows) == 42 and all({k for k, v in rows.items() if v['layer'] == layer} == names
                                    for layer, names in expected.items()), 'payload layers')
    pins = {'usvfs_x64.dll': VFS_SHA, 'StartupD3DCache.dll': D3D_SHA,
            'SkyrimStartupBulk.fast': SWITCH_SHA} | CORE_EXTRA | BETA_EXTRA
    for name, pin in pins.items():
        require(rows[name]['sha'] == pin, 'payload pin ' + name)
    for table in ('blocked', 'required', 'loader', 'dependencies', 'client_dependencies', 'beta1_loader'):
        require(all(simple(k) for k in meta[table]), 'invalid name in ' + table)
    blocked = set(map(str.casefold, meta['blocked']))
    require(len(blocked) == len(meta['blocked']) == 57 and AUDITS.issubset(meta['blocked']),
            'blocked list')
    for table in ('payload', 'dependencies', 'required', 'client_dependencies'):
        require(blocked.isdisjoint(map(str.casefold, meta[table])), 'blocked overlaps ' + table)
    rules(meta)


def extend_manifest(base):
    require(len(base['payload']) == 32 and 'usvfs_x64.dll' in base['payload']
            and not (CORE_EXTRA.keys() | BETA_EXTRA.keys()).intersection(base['payload']),
            'expected 32-file D3D kit')
    require(base['dependencies'] == CLIENT_DEPENDENCIES, 'client dependencies')
    require(len(set(base['blocked'])) == len(base['blocked']) == 56 and PAGES in base['blocked'],
            'expected D3D exclusions')
    meta = deepcopy(base)
    meta['client_dependencies'] = meta['dependencies']
    meta['dependencies'] = DEPENDENCIES.copy()
    meta['beta1_loader'] = BETA1_LOADER.copy()
    meta['blocked'] = sorted((set(meta['blocked']) - {PAGES}) | AUDITS)
    meta['payload']['usvfs_x64.dll']['sha'] = VFS_SHA
    for layer, pins in (('core', CORE_EXTRA), ('beta1', BETA_EXTRA)):
        for name, pin in pins.items():
            meta['payload'][name] = dict(layer=layer, sha=pin)
    validate_manifest(meta)
    return meta


# These functions are also embedded verbatim in the standalone manager. Keep
# their imports local or use names already present in the authenticated template.
def check_enginefixes_toml(provided):
    import tomllib
    enabled = True
    warnings = []
    for name in ('EngineFixes.toml', 'EngineFixesCustom.toml'):
        if name not in provided:
            if name == 'EngineFixes.toml':
                warnings.append('EngineFixes.toml이 없어 FormPages 적용 여부를 확인할 수 없습니다.')
            continue
        try:
            data = tomllib.loads(provided[name].read_text(encoding='utf-8-sig'))
            patches = data.get('Patches', {})
            if not isinstance(patches, dict) or type(patches.get('bFormCaching', True)) is not bool:
                raise ValueError('bFormCaching')
            enabled = patches.get('bFormCaching', enabled)
        except (OSError, ValueError):
            warnings.append(f'{name} 읽기 또는 해석 실패. [Patches] bFormCaching 값을 확인하세요.')
    if not enabled:
        warnings.append('[Patches] bFormCaching=false 설정으로 FormPages 가속이 비활성화됩니다.')
    return warnings


def choose(self, mode, wait, fastfind=True):
    require(mode in MODES and wait is False and type(fastfind) is bool, '알 수 없는 구성')
    require(mode != 'vfs' or fastfind, 'vfs에서는 --no-fastfind를 사용할 수 없습니다.')
    enabled = MODES[MODES.index(mode):]
    files = {k: v['sha'] for k, v in self.meta['payload'].items()
             if v['layer'] in enabled and (fastfind or k != FASTFIND)}
    require(all(simple(k) for k in files) and set(VFS) <= set(files), '파일 목록 오류')
    return files


def _check_extra_trials(self, files, *, installing=False):
    # A valid state from a smaller installation can still omit live trial files.
    # Inspect every matching name, including distinct spellings on case-sensitive volumes.
    all_deps = set(self.meta['required']) | set(self.meta['dependencies'])
    unselected = set(self.meta['payload']) - set(VFS) - set(files)
    unselected_addons = unselected - all_deps
    unselected_replacements = unselected & all_deps
    lookup = {k.casefold(): k for k in unselected}
    selected_folded = {k.casefold(): k for k in set(files) - set(VFS)}
    if self.plugins.is_dir():
        for entry in self.plugins.iterdir():
            folded = entry.name.casefold()
            if installing and folded in selected_folded:
                require(False, f'overwrite에 이미 파일이 있습니다. {selected_folded[folded]}')
            if folded in selected_folded and entry.name != selected_folded[folded]:
                require(False, f'overwrite에 대소문자 중복 시험 파일 {entry.name}')
            k = lookup.get(folded)
            if k is None:
                continue
            require(k not in unselected_addons, f'overwrite에 남은 시험 파일 {k}')
            path = local(self.plugins, entry.name)
            require(path.is_file() and sha(path) != self.meta['payload'][k]['sha'],
                    f'overwrite에 남은 시험판 {k}')
    return unselected_addons, unselected_replacements


def _check_profile(self, mode, profile, files):
    deps = {}
    loader = {}
    if mode != 'vfs':
        require(self.plugins.is_dir(), '기존 overwrite/SKSE/Plugins 폴더를 확인하세요.')
        deps.update(self.meta['required'])
        loader.update(self.meta['loader'])
        if mode == 'clients':
            deps.update(self.meta['client_dependencies'])
        elif mode == 'beta1':
            deps.update(self.meta['dependencies'])
            loader.update(self.meta['beta1_loader'])

    # Even VFS-only must reject leftover switches. Ordinary mod originals can
    # have the same name as a replacement and must remain usable in lower modes.
    unselected_addons, unselected_replacements = self._check_extra_trials(files, installing=True)
    blocked = set(self.meta['blocked']) | unselected_addons | (set(files) - set(VFS) - set(deps))
    provided = providers(self.root, profile, blocked | deps.keys() | unselected_replacements)
    for k in sorted(blocked):
        require(k not in provided, f'중복 또는 호환되지 않는 파일 {k}')
    for k in sorted(unselected_replacements):
        pin = self.meta['payload'][k]['sha']
        require(k not in provided or sha(provided[k]) != pin, f'프로필에 남은 시험판 {k}')
    for k, h in deps.items():
        require(k in provided and sha(provided[k]) == h, f'검증한 원본 모드가 없거나 버전이 다릅니다. {k}')
    if loader:
        roots = providers(self.root, profile, loader, game_root=True)
        for k, h in loader.items():
            require(k in roots and sha(roots[k]) == h, f'게임 루트 로더 버전 확인 필요 {k}')
    if mode == 'beta1':
        configs = providers(self.root, profile, {'EngineFixes.toml', 'EngineFixesCustom.toml'})
        return check_enginefixes_toml(configs)
    return []


def patch_manage(source, old_pin, new_pin):
    """Patch the D3D manager, retaining its access, backup and rollback protocol."""
    code = source.decode('utf8')
    require(len(re.findall(r'(?m)^PIN\s*=', code)) == 1, 'unexpected PIN count')
    code = replace(code, f"PIN='{old_pin}'", f"PIN='{new_pin}'")
    code = replace(code, "MODES=('clients','core','vfs')",
                   "MODES=('beta1','clients','core','vfs')\n" + f'FASTFIND={FASTFIND!r}')
    require(code.count("p.add_argument('--mode',choices=MODES,default='clients')") == 1,
            'unexpected default mode')
    code = replace(code, 'class Kit:', getsource(check_enginefixes_toml) + '\n\nclass Kit:')

    def section(start, end, body):
        require(code.count(start) == code.count(end) == 1 and code.index(start) < code.index(end),
                'unexpected manager section ' + start)
        return code[:code.index(start)] + body + code[code.index(end):]

    methods = '\n'.join(getsource(fn) for fn in (choose, _check_extra_trials, _check_profile)) + '\n'
    code = section('    def choose(self,mode,wait):', '    def source(self,k):', indent(methods, '    '))
    code = replace(code, 'def check(self,mode,wait):', 'def check(self,mode,wait,fastfind=True):')
    code = replace(code, 'files=self.choose(mode,wait)', 'files=self.choose(mode,wait,fastfind)')
    code = section("        if mode!='vfs':\n            require(self.plugins.is_dir()",
                   '        profile2,after=settings(self.root)',
                   '        warnings=self._check_profile(mode,profile,files)\n'
                   "        for msg in warnings:print('경고.',msg)\n")
    code = replace(code, 'return dict(mode=mode,wait=wait,profile=profile,files=files,manifest=self.pin)',
                   'return dict(mode=mode,wait=wait,profile=profile,files=files,manifest=self.pin,\n'
                   '                    fastfind=fastfind,warnings=warnings)')
    code = replace(code, "require(rec['files']==self.choose(rec['mode'],rec['wait']),",
                   "require(type(rec.get('fastfind')) is bool,'FastFind 보관 기록 오류')\n"
                   "        require(rec['files']==self.choose(rec['mode'],rec['wait'],rec['fastfind']),")
    code = replace(code, "require(type(rec['photos']) is bool,", "require(rec['photos'] is False,")
    for action in ('verify', 'restore'):
        start = f'def {action}(self):\n        rec=self.load()'
        code = replace(code, start, start + "\n        self._check_extra_trials(rec['files'])")
    code = replace(code, 'def enable(self,mode,wait,photos):\n        rec=self.check(mode,wait)',
                   'def enable(self,mode,wait,photos,fastfind=True):\n        rec=self.check(mode,wait,fastfind)')
    code = replace(code, '    p.set_defaults(wait=False,photos=False)',
                   "    p.add_argument('--no-fastfind',action='store_true',help='FastFind 가속 스위치 제외')\n"
                   '    p.set_defaults(wait=False,photos=False)')
    code = replace(code, '    a=p.parse_args()', '    a=p.parse_args()\n'
                   "    require(a.mode!='vfs' or not a.no_fastfind,'vfs에서는 --no-fastfind를 사용할 수 없습니다.')")
    code = replace(code, 'kit.check(a.mode,a.wait)', 'kit.check(a.mode,a.wait,not a.no_fastfind)')
    code = replace(code, 'kit.enable(a.mode,a.wait,a.photos)',
                   'kit.enable(a.mode,a.wait,a.photos,not a.no_fastfind)')
    message = f'시험 로그와 D3D 셰이더 캐시({CACHES[0]}), 폰트 캐시({CACHES[1]})는 보존합니다.'
    code = replace(code, "print('시험 중 자동 생성된 로그와 셰이더 캐시는 보존합니다.')", f'print({message!r})')
    require(code.count(f"PIN='{new_pin}'") == 1, 'manager PIN')
    compile(code, 'manage.py', 'exec')
    return code.encode('utf8')


def patch_launchers(files):
    # The D3D base already passes the right default both with and without a root.
    for name, action in (('검사', 'check'), ('적용', 'enable'), ('확인', 'verify'), ('복원', 'restore')):
        text = files[name + '.cmd'].decode('utf8')
        mode = ' --mode clients' if name in ('검사', '적용') else ''
        calls = [line.split('manage.py" ', 1)[1] for line in text.splitlines() if 'manage.py" ' in line]
        require(calls == [action + mode, action + mode + ' --root "%~f1"'], 'launcher drift ' + name)
    return files


def asset_root():
    return Path(os.environ.get('SKYRIM_ASSET_ROOT') or ROOT)


def _build_roots():
    env = os.environ.get('SKYRIM_BUILD_ROOT')
    if env:
        yield Path(env) / 'SkyrimStartup/native'
    yield Path('G:/skyrim-build/SkyrimStartup/native')
    yield ROOT / 'build'
    yield asset_root() / 'build'


def _proof(stage):
    # Prefer versioned receipts even when ignored assets live elsewhere.
    receipt = Path('verification') / stage / 'package.json'
    path = ROOT / receipt
    return path if path.is_file() else asset_root() / receipt


def _payload_hashes(files):
    return {k[8:]: digest(v) for k, v in files.items() if k.startswith('payload/')}


def _verified_files(proof, folder, prefix, *, optional=False):
    if optional and not proof.is_file():
        return {}
    spec = json_load(proof)
    name = spec['archive']
    require(simple(name) and name == prefix + spec['sha256'][:10] + '.zip', 'archive name')
    path = folder / name
    if optional and not path.is_file():
        return {}
    body = path.read_bytes()
    require(digest(body) == spec['sha256'], 'archive changed ' + name)
    with ZipFile(BytesIO(body)) as z:
        names = z.namelist()
        require(len(names) == len(set(map(str.casefold, names))) and
                all(simple(part) for n in names for part in n.split('/')), 'unsafe or duplicate member')
        raw = z.read('manifest.json')
        require(digest(raw) == spec['manifest'], 'manifest changed ' + name)
        files = {key: z.read(key) for key in names}
    rows = json.loads(raw)['payload']
    require(_payload_hashes(files) == {k: v['sha'] for k, v in rows.items()}, 'archive payload mismatch')
    return files


def _pinned(member, pin, paths, preferred=None):
    if preferred is not None and digest(preferred) == pin:
        return preferred
    for path in paths:
        if path.is_file():
            blob = path.read_bytes()
            if digest(blob) == pin:
                return blob
    # A previous kit is a source only for individually pinned bytes. Never
    # inherit its manager, manifest, or unverified files.
    for path in sorted((asset_root() / 'dist').glob(PREFIX + '*.zip')):
        try:
            with ZipFile(path) as z:
                blob = z.read(member)
        except (KeyError, BadZipFile):
            continue
        if digest(blob) == pin:
            return blob
    raise FileNotFoundError(f'Verified {member} ({pin}) not found')


def contents():
    dist = asset_root() / 'dist'
    stage = asset_root() / '.local'
    wave = stage / 'wave3bTrial'
    files = _verified_files(_proof('shaderCache'), dist, 'SkyrimStartup-AE1170-Clients-D3D-')
    personal = _verified_files(_proof('earlyViews'), dist, 'SkyrimStartup-AE1170-Personal-128-', optional=True)
    before = files['manifest.json']
    meta = extend_manifest(json.loads(before))
    files.pop('README.md')  # Replaced by the measured Beta 1 guide at pack time.
    files['payload/usvfs_x64.dll'] = _pinned('payload/usvfs_x64.dll', VFS_SHA, (
        stage / 'fastFind146b/lib/usvfs_x64.dll', wave / 'usvfs_x64_fastfind.dll'))
    for name, pin in (CORE_EXTRA | BETA_EXTRA).items():
        key = 'payload/' + name
        if pin == SWITCH_SHA:
            files[key] = files['payload/SkyrimStartupBulk.fast']
        elif name in CORE_EXTRA:
            candidates = [r / 'windows/x64/releasedbg' / name for r in _build_roots()]
            files[key] = _pinned(key, pin, candidates + [wave / name])
        else:
            candidates = [wave / name]
            if name == 'EngineFixes.dll':
                candidates.append(stage / 'efPaged95' / name)
            files[key] = _pinned(key, pin, candidates, personal.get(key) if name != 'LoadAccel.ini' else None)
    require(_payload_hashes(files) == {k: v['sha'] for k, v in meta['payload'].items()}, 'payload hashes')

    share = stage / 'oarOut/vcpkg_installed/x64-windows-static-md/share'
    for name, pin in OAR_NOTICES.items():
        key = f'licenses/oar-deps/{name}/copyright'
        files[key] = _pinned(key, pin, [share / name / 'copyright'])
    for group, sources in SOURCES.items():
        directory = ROOT / 'startup' / ('formpages' if group == 'EngineFixes' else group)
        for name in sources:
            files[f'source/{group}/{name}'] = (directory / name).read_bytes()
    upstream = 'source/EngineFixes/UPSTREAM.txt'
    files[upstream] = personal.get(upstream, (
        b'Engine Fixes 7.0.20 + local form index experiment\r\n'
        b'https://github.com/aers/EngineFixesSkyrim64/tree/af982b0b57d8d8935686faaf1f8c49508baf0bd1\r\n'
        b'CommonLibSSE 1533381f7e431c2d1c37ace868ffd9442ccbb2c3\r\n'
        b'The local form index sources are for reference in the original benchmark project.\r\n'
        b'This DLL is not a release from aers. No compiled game data or saves are included.\r\n'))
    require(digest(files[upstream]) == '638F0EF53A3925BB5500965AEB5D37355064AC768DF49D05BA0E8B7A215CF08E',
            'Engine Fixes upstream notice')
    require(sum(k.startswith('licenses/') for k in files) == 133 and
            sum(k.startswith('source/') for k in files) == 52, 'license or source count')
    raw = (json.dumps(meta, sort_keys=True, indent=2) + '\n').encode()
    files['manifest.json'] = raw
    files['manage.py'] = patch_manage(files['manage.py'], digest(before), digest(raw))
    return patch_launchers(files)


def _timing(stage, tag):
    data = json_load(stage / tag / 'timing.json')
    ready = data['mo_to_ready_sec']
    launch, game = data['mo_to_game_sec'], data['game_to_ready_sec']
    require(data['tag'] == tag and min(launch, game) > 0 and abs(launch + game - ready) < 0.0011,
            f'{stage.name}/{tag} timing')
    return ready


def _vmsync_run(stage, tag):
    ready = _timing(stage, tag)
    session = json_load(stage / tag / 'session.json')
    logs = stage / tag / 'logs'

    def event(log, marker):
        lines = [line for line in log.splitlines() if marker in line]
        require(len(lines) == 1, tag + ' ' + marker)
        row = {k: int(v) for k, v in re.findall(r'(\w+)=(-?\d+)', lines[0])}
        require(session['label'] == tag and row.get('pid') == int(session['game_pid']),
                tag + ' session ' + marker)
        return row

    vm = (logs / 'StartupVMSync.log').read_text('utf-8-sig')
    init = event(vm, 'VMSYNC_INIT1 ')
    data = event(vm, 'VMSYNC_DATA1 ')
    require(init['armed'] == data['armed'] == 1 and
            all(init[k] == 0 for k in ('fallbackSync', 'rollbackFailed', 'error', 'bgVm')),
            tag + ' VMSync activation')
    require(data['submitted'] == data['completedRun'] > 0 and data['syncQuest'] > 0 and
            all(data[k] == 0 for k in ('pendingTasks', 'completedDtor', 'addFailed', 'syncFallback',
                                       'nullTasks', 'timeouts', 'unexpectedQuestPending')), tag + ' VMSync tasks')
    shaders = event((logs / 'StartupD3DCache.log').read_text('utf-8-sig'), 'D3DEND1 ')
    fonts = event((logs / 'StartupFontCache.log').read_text('utf-8-sig'), 'FONTEND1 ')
    d3d_cache = {k: shaders.get(k) for k in ('hits', 'loaded', 'written', 'ioErrors')}
    font_cache = {k: fonts.get(k) for k in ('loadedFonts', 'fontsHit', 'fontsMiss', 'writtenFonts', 'ioErrors')}
    require(d3d_cache == dict(hits=118, loaded=84, written=0, ioErrors=0) and
            shaders['compile'] + shaders['compile2'] == shaders['hits'], tag + ' D3D cache reuse')
    require(font_cache == dict(loadedFonts=22, fontsHit=22, fontsMiss=0, writtenFonts=0, ioErrors=0),
            tag + ' font cache reuse')
    return dict(tag=tag, mo_to_ready_sec=ready, submitted=data['submitted'], completed=data['completedRun'],
                sync_quest=data['syncQuest'], waits=data['waits'], d3d_cache=d3d_cache, font_cache=font_cache,
                passed=True)


def _stats(times):
    return dict(median=round(statistics.median(times), 6), mean=round(statistics.mean(times), 6),
                min=min(times), max=max(times))


def _mcm(world_a, world_v):
    def scripts(world):
        record = world['papyrus_mcm']
        data = record['data']
        require(record['ok'] and not data['truncated'] and
                len(data['scripts']) == data['returned'] == data['total'], 'incomplete MCM list')
        return data['scripts']

    a, v = scripts(world_a), scripts(world_v)
    return dict(mcm_count=len(a), mcm_raw_equal=a == v,
                mcm_casefold_equal=list(map(str.casefold, a)) == list(map(str.casefold, v)),
                only_in_A1=sorted(set(a) - set(v)), only_in_V1=sorted(set(v) - set(a)))


def _active_effects(world_a, world_v, counts):
    def effects(world):
        record = world['effects']
        data = record['data']
        require(record['ok'] and data['count'] == len(data['activeEffects']), 'incomplete active effects')
        # Elapsed time and record order vary. Keep duplicate instances of an effect.
        return Counter((e['effect']['formId'], e['spell']['formId'], e['effect'].get('name'), e['duration'])
                       for e in data['activeEffects'])

    a, v = effects(world_a), effects(world_v)
    require([a.total(), v.total()] == counts == [377, 378] and not (a - v), 'active effect counts')
    (_, _, name, duration), = (v - a).elements()
    require(name == 'Armor XP Cooldown' and duration == 30, 'unexpected additional effect')
    return dict(A1=a.total(), V1=v.total(), only_in_V1=[name], duration_sec=duration)


def _save_integrity(stock, stage, v1):
    comparison = json_load(stage / 'integrity_A1_vs_V1.json')
    skse = comparison['skse']
    require(comparison['ess']['all_exact_equal'] and
            all(v['equal'] and v['A'] == v['B'] for v in comparison['ess']['exact_checks'].values()),
            'ESS checks')
    require(skse['A_parsed_exact'] and skse['B_parsed_exact'] and
            skse['base_plugins'] == skse['A_plugins'] == skse['B_plugins'] and
            not any(skse[k] for k in ('only_in_A', 'only_in_B', 'lost_vs_base_in_A', 'lost_vs_base_in_B')),
            'SKSE plugin loss')
    a1 = _timing(stock, 'A1')
    require((a1, v1) == (175.774, 50.740), 'integrity A1/V1 identity')
    stages = {}
    active_effects = {}
    for phase, filename, field in (('before', 'world_before_save.json', 'world_before_save'),
                                   ('after', 'save_reload_coc.json', 'world_after_reload')):
        pair = [json_load(path / filename) for path in (stock / 'A1', stage / 'V1')]
        if phase == 'after':
            for record in pair:
                require(all(record[k]['ok'] for k in ('save_call', 'reload_call', 'coc_call')) and
                        all(record[k][1] > record[k][0] for k in ('reload_frames', 'coc_frames')),
                        'save/reload/COC')
        diff = _mcm(pair[0][field], pair[1][field])
        row = comparison[phase]
        active_effects[phase] = _active_effects(pair[0][field], pair[1][field], row['effects_count'])
        require(row['mcm_equal'] == diff['mcm_raw_equal'] and row['ski_equal'] and
                not any(row[k] for k in ('inv_only_A', 'inv_only_V', 'inv_qty_diff', 'q_only_A', 'q_only_V')),
                phase + ' world comparison')
        stages[phase] = diff
    mcm = stages['before']
    require(mcm == stages['after'] and mcm['mcm_count'] == 109 and not mcm['mcm_raw_equal'] and
            mcm['mcm_casefold_equal'] and mcm['only_in_A1'] == ['fadeTattoos_mcm'] and
            mcm['only_in_V1'] == ['fadetattoos_mcm'], 'MCM comparison')
    return dict(stock_source='integrityTrial/A1', stock_sec=a1, beta1_source='vmsyncTrial/V1',
                beta1_sec=v1, comparison='vmsyncTrial/integrity_A1_vs_V1.json', passed=True,
                ess_checks=len(comparison['ess']['exact_checks']), skse_plugins=skse['base_plugins'],
                skse_exact=skse['exact_match_plugins'], reload_checked=True, active_effects=active_effects, **mcm)


def summarize_trials():
    stage = asset_root() / '.local/vmsyncTrial'
    baseline = stage.parent / 'bgvmAbTrial'
    runs = [_vmsync_run(stage, f'V{i}') for i in range(1, 9)]
    ab = {}
    for group in ('S', 'A'):
        times = {tag: _timing(baseline, tag) for tag in (group + str(i) for i in range(1, 4))}
        ab[group] = dict(runs=times, **_stats(list(times.values())))
    for directory, count in ((stage, len(runs)), (baseline, 6)):
        ini = json_load(directory / 'ini-check.json')
        require(ini['only_counter'] and ini['delta'] == count, directory.name + ' launch count')
    integrity = _save_integrity(stage.parent / 'integrityTrial', stage, runs[0]['mo_to_ready_sec'])
    audit = json_load(stage.parent / 'wave3bTrial/B1/pair.json')
    values = {k: audit['fastFind'][k] for k in ('mode', 'checked', 'different', 'openDifferent')}
    require(audit['tag'] == 'B1' and audit['ffAudit'] and not audit['ffFast'] and
            values == dict(mode=1, checked=258569, different=0, openDifferent=0), 'FastFind audit')
    companion = json_load(_proof('moactivity'))
    require(companion['archive'] == 'SkyrimStartup-RootFolders-135-34A54D2CC7.zip' and
            companion['sha256'] == '34A54D2CC7D38267811206AF8BD91186B7347B27ABD845D4561FCFDE1885BF49'
            and companion['exercise']['restored'], 'RootFolders-135 receipt')
    return dict(
        vmsync=dict(source=stage.name, runs=runs, passed=sum(r['passed'] for r in runs),
                    **_stats([r['mo_to_ready_sec'] for r in runs])),
        bgvm_ab_baseline=dict(source=baseline.name, **ab,
                              s_minus_a_mean=round(ab['S']['mean'] - ab['A']['mean'], 6)),
        save_integrity=integrity,
        fastfind_audit=dict(source='wave3bTrial/B1/pair.json', **values),
        companion={k: companion[k] for k in ('archive', 'sha256')},
    )


def _overview(doc):
    v = doc['vmsync']
    shaders = v['runs'][0]['d3d_cache']
    fonts = v['runs'][0]['font_cache']
    ab = doc['bgvm_ab_baseline']
    save = doc['save_integrity']
    effects = save['active_effects']['before']
    audit = doc['fastfind_audit']
    return f"""## 구성과 실측 범위

| 선택 | 누적 파일 | 조건과 검증 범위 |
|---|---:|---|
| `clients` (기본) | 37 | KID·OAR·SkyPatcher 원본 3개 필요. 같은 MO2의 판정 가능한 정상 프로필 6/6에서 선행 파일 일치 |
| `--mode beta1` | 42 | 전체 실측 구성. 의존성 10개와 게임 루트의 `d3dx9_42.dll` 필요. 정상 프로필 1/6 일치 |
| `--mode core` | 29 | 개별 모드 의존성 0개. 공통 SKSE와 Address Library 필요 |
| `--mode vfs` | 4 | MO2의 USVFS만 교체. 잔여 시험 파일도 검사 |

Beta 1은 Waves 1–3과 StartupVMSync.dll V2를 묶은 로컬 연구용 키트다. 파일 조건 일치는 플레이 호환성을 보장하지 않는다.
현 빌드의 `clients`, `core`, `vfs` 단독 구성은 인게임 실구동 미확인이다. 검증 범위는 격리 리허설과 실환경 읽기 전용 검사까지이며 결과는 각각의 실행 기록에서 확인한다.

- 전체 42파일과 **RootFolders-135 동반 적용** 상태에서 `vmsyncTrial/V1..V8` {v['passed']}/8 PASS. MO2 시작부터 메뉴 입력 준비까지 중앙값 **{v['median']:.3f}초**, 평균 {v['mean']:.4f}초, 범위 {v['min']:.3f}~{v['max']:.3f}초였다. Windows 파일 캐시가 유지된 한 PC의 결과다.
- V1~V8 전 회차에서 사전 생성된 D3D 캐시({shaders['loaded']}건, {shaders['hits']}/118 적중)와 폰트 캐시({fonts['loadedFonts']}종, {fonts['fontsHit']}/22 적중)를 재사용했다. **42파일 Beta 1 구성의 빈 캐시 최초 실행 시간은 미확인이다.**
- 성능 비교 기준선은 `bgvmAbTrial`의 S1~S3 평균 {ab['S']['mean']:.3f}초와 A1~A3 평균 {ab['A']['mean']:.3f}초다. 이때 A1은 {ab['A']['runs']['A1']:.3f}초다.
- **세이브 무결성 PASS**는 순정 `{save['stock_source']}`({save['stock_sec']:.3f}초)와 `{save['beta1_source']}`({save['beta1_sec']:.3f}초) 한 쌍에서 확인했다. 저장·재로드와 지역 이동, ESS 지정 항목, SKSE 플러그인 {save['skse_plugins']}개 보존을 확인했다. SKSE 바이트 일치는 {save['skse_exact']}개다. 저장 전과 재로드 후 MCM 스크립트 {save['mcm_count']}개는 원문 비교가 달랐고 `{save['only_in_A1'][0]}`와 `{save['only_in_V1'][0]}`의 대소문자를 정규화하면 일치했다.
- 저장 전과 재로드 후 모두 활성 효과는 A1 {effects['A1']}개, V1 {effects['V1']}개였다. V1에만 지속시간 {effects['duration_sec']:g}초인 `{effects['only_in_V1'][0]}` 효과가 하나 더 있었다. 이 차이만으로 세이브 손상 여부를 판단할 수 없다.

## 사용 조건과 복원

- FastFind는 실행 중 `mods\\`가 읽기 전용이라는 전제에서 사용한다. TAKEALOOK에서만 mode 1 감사 {audit['checked']:,}건, `different={audit['different']}, openDifferent={audit['openDifferent']}`을 확인했다. 다른 환경에서는 먼저 감사하거나 `check`와 `enable` 양쪽에 `--no-fastfind`를 붙여 가속 스위치를 제외한다. 이때 core 28개, clients 36개, beta1 41개이며 vfs는 이 옵션을 받지 않는다.
- StartupVMSync와 ActiveToolhelpFast는 설치에 성공해도 실행 중 대상 검증에 실패하면 동기 처리로 폴백하거나 가속을 비활성화할 수 있다.
- 전체 구성은 Engine Fixes 원본과 프리로드 표시 파일, Compass Navigation Overhaul(CNO), LoadAccel과 Faster Cell Lookup의 원본 DLL·INI를 검사한다. CNO에는 Infinity UI와 기존 UI 리소스가 필요하다. EngineFixes FormPages에는 `[Patches] bFormCaching=true`가 필요하다. EngineFixesCustom.toml이 우선하며 설정이 꺼졌거나 해석할 수 없으면 경고한다.
- 동반 도구 `{doc['companion']['archive']}`는 별도 ZIP이다. 실측 구성을 재현하려면 별도 폴더에 풀고 그 폴더의 `검사.cmd` → `적용.cmd` → `확인.cmd`로 설치한다. 종료 후 본체와 동반 도구 폴더에서 각각 `복원.cmd`를 실행한다.
- 복원해도 로그와 사용자 캐시 `{CACHES[0]}` 및 `{CACHES[1]}`는 보존된다.
- 재부팅 후 콜드 OS 캐시, 실물 키보드 입력, 장시간 플레이, 다른 PC·모드팩과 외부 재배포 법률 검토는 미확인이다.
"""


def guide(doc):
    return """# Skyrim SE 1.6.1170 Beta 1 공통판

Windows x64, Steam 1.6.1170, MO2 2.5.2, 독립된 Stock Game, 검증된 Faster USVFS, SKSE 2.2.8, Address Library와 Python 3.11 이상(py 실행기)을 전제로 한다.

1. 세이브와 설정을 백업하고 MO2·게임·관련 도구를 종료한다. 이전 시험판은 해당 버전으로 복원한다. 이 ZIP은 MO2와 게임 폴더 밖에 푼다.
2. 기본 37파일은 `검사.cmd`에서 ModOrganizer.exe가 있는 폴더를 고른다. 통과하면 `적용.cmd`와 `확인.cmd`로 같은 폴더를 선택한다. 검사에 실패하면 중단한다. 하위 모드로 자동 전환하지 않는다.
3. 전체 42파일을 선택할 때는 기본 검사·적용 대신 압축을 푼 위치에서 아래 명령을 사용한다. 다른 모드를 원하면 두 명령의 `beta1`을 모두 `core` 또는 `vfs`로 바꾼다.

```
py -3 -I -B -X utf8 manage.py check --mode beta1
py -3 -I -B -X utf8 manage.py enable --mode beta1
py -3 -I -B -X utf8 manage.py verify
```

4. 평소 MO2의 SKSE 바로가기로 실행한다. 모든 프로필이 공유하는 파일을 바꾸므로 **프로필 전환, 모드 업데이트, 시험 종료 전에** MO2·게임을 닫고 `복원.cmd`를 실행한다. `verify`는 설치 파일과 백업만 검사한다. 복원이 중단되면 `StartupKit-Backups`와 변경된 파일을 그대로 보존한다.

""" + _overview(doc)


def render_results(doc, package):
    header = (f"# Beta 1 공통판 실측 결과\n\n`{package['archive']}`  \n"
              f"SHA-256 `{package['sha256']}`  \n매니페스트 SHA-256 `{package['manifest']}`\n\n")
    rows = [f"| {r['tag']} | {r['mo_to_ready_sec']:.3f} | {r['completed']:,} | {r['waits']} |"
            for r in doc['vmsync']['runs']]
    return header + _overview(doc) + """
## StartupVMSync 실행 기록

| 회차 | 메뉴 준비(초) | 완료 작업 | 대기 횟수 |
|---|---:|---:|---:|
""" + '\n'.join(rows) + '\n'


def _json(data):
    return (json.dumps(data, indent=2, ensure_ascii=False) + '\n').encode()


def pack():
    doc = summarize_trials()
    files = contents()
    held = asset_root() / '.local/vmsyncTrial/held'
    for name, pin in _payload_hashes(files).items():
        if name not in VFS:
            require(sha(held / name) == pin, 'differs from V1..V8 ' + name)
    files['README.md'] = guide(doc).encode()
    body = archive(files)  # The shared deterministic writer also reads every member back.
    h = digest(body)
    name = PREFIX + h[:10] + '.zip'
    rec = dict(archive=name, size=len(body), sha256=h, manifest=digest(files['manifest.json']),
               payload_counts=COUNTS, default_mode='clients')
    outputs = {DIST / name: body, DIRECT / 'comparison.json': _json(doc),
               DIRECT / 'package.json': _json(rec), DIRECT / 'RESULTS.md': render_results(doc, rec).encode()}
    for path, data in outputs.items():
        require(not exists(path) or path.read_bytes() == data, 'output collision ' + path.name)
    for path, data in outputs.items():
        path.parent.mkdir(parents=True, exist_ok=True)
        if not exists(path):
            write_once(path, data)
        require(sha(path) == digest(data), 'output mismatch ' + path.name)
    print(_json(rec).decode(), end='')
    return rec


def _plain_path(path):
    text = os.fsdecode(path)
    if text[:8].casefold() in ('\\\\?\\unc\\', '\\\\.\\unc\\'):
        text = '\\\\' + text[8:]
    elif re.match(r'^\\\\[?.]\\[a-zA-Z]:\\', text):
        text = text[4:]
    return Path(text)


def _resolved(path):
    # Windows can return an extended path again when resolving a junction.
    return _plain_path(_plain_path(path).resolve())


def ensure_outside(target, base, label):
    target, base = _resolved(target), _resolved(base)
    message = label + ' must be outside MO2'
    # A share can expose a subdirectory without exposing its physical parents.
    target_unc = str(target).startswith('\\\\')
    require(target_unc == str(base).startswith('\\\\'), message)
    if target_unc:
        left, right = target.drive.casefold(), base.drive.casefold()
        require(left == right or left[2:].partition('\\')[0] != right[2:].partition('\\')[0], message)
    require(not target.is_relative_to(base), message)
    if base.exists():
        for path in (target, *target.parents):
            if path.exists():
                require(not os.path.samefile(path, base), message)
    return target


def _default_temp_parents():
    if os.name == 'nt':
        for key in ('LOCALAPPDATA', 'SystemRoot'):
            if os.environ.get(key):
                yield Path(os.environ[key]) / 'Temp'
        yield Path('C:/Temp')
        yield Path('C:/tmp')
    yield Path.cwd()


def safe_temp_parents(forbidden):
    """List safe, existing parents in preference order without writing probes."""
    if isinstance(forbidden, (str, os.PathLike)):
        forbidden = (forbidden,)
    bases = tuple(_plain_path(p) for p in forbidden)

    def checked(path):
        parent = _resolved(path)
        for base in bases:
            ensure_outside(parent, base, 'temporary folder')
        return parent

    # Check every explicit setting before selecting even the first valid one.
    configured = (tempfile.tempdir, *(os.environ.get(k) for k in ('TMPDIR', 'TEMP', 'TMP')))
    parents = [checked(p) for p in configured if p]
    for candidate in _default_temp_parents():
        try:
            parents.append(checked(candidate))
        except (OSError, ValueError):
            continue
    parents = [p for p in dict.fromkeys(parents) if p.is_dir()]
    require(parents, 'No safe temporary folder outside MO2')
    return parents


def safe_temp_parent(forbidden):
    return safe_temp_parents(forbidden)[0]


@contextmanager
def safe_temp_dir(forbidden, prefix):
    for parent in safe_temp_parents(forbidden):
        try:
            temp = tempfile.TemporaryDirectory(prefix=prefix, dir=parent)
        except OSError as exc:
            last_error = exc
            continue
        # Never retry the caller's work or cleanup if either raises OSError.
        with temp as name:
            yield Path(name).resolve()
        return
    raise last_error


@contextmanager
def _workspace(src, proof):
    with safe_temp_dir(src, 'ss-beta1-') as tmp:
        folder = ensure_outside(tmp, src, 'temporary folder')
        spec = json_load(proof)
        require(simple(spec['archive']), 'archive name')
        body = (DIST / spec['archive']).read_bytes()
        require(digest(body) == spec['sha256'], 'archive changed')
        kit = folder / 'kit'
        with ZipFile(BytesIO(body)) as z:
            unpack(z, kit)
        require(sha(kit / 'manifest.json') == spec['manifest'], 'manifest changed')
        meta = json_load(kit / 'manifest.json')
        validate_manifest(meta)
        yield spec, meta, kit
    require(not folder.exists(), 'private fixture remains')


def _copy_fixture(src, dest, meta):
    profile, initial = settings(src)
    stock = dest / 'Stock Game'
    mod = dest / 'mods/기본 파일'
    plugins = mod / 'SKSE/Plugins'
    pf = dest / 'profiles/검증'
    for folder in (stock / 'Data', pf, dest / VIRTUAL, dest / 'plugins', plugins, mod / 'Root'):
        folder.mkdir(parents=True)
    deps = meta['required'] | meta['dependencies']
    loader = meta['loader'] | meta['beta1_loader']
    with access(src, False, profile):
        checked_copy(local(src, 'ModOrganizer.exe'), dest / 'ModOrganizer.exe', meta['mo2'])
        checked_copy(local(src, 'Stock Game', 'SkyrimSE.exe'), stock / 'SkyrimSE.exe', meta['runtime'])
        for k, pin in meta['prior'].items():
            checked_copy(local(src, k), dest / k, pin)
        configs = {'EngineFixes.toml', 'EngineFixesCustom.toml'}
        located = providers(src, profile, deps.keys() | configs)
        for k in configs & located.keys():
            write_once(plugins / k, located[k].read_bytes())
        roots = providers(src, profile, loader, game_root=True)
        for table, found, target in ((deps, located, plugins), (loader, roots, mod / 'Root')):
            for k, pin in table.items():
                require(simple(k) and k in found, 'missing ' + k)
                checked_copy(found[k], target / k, pin)
        require(settings(src) == (profile, initial), 'source profile changed')
    write_once(pf / 'modlist.txt', '+기본 파일\r\n'.encode())
    ini = 'gameName=Skyrim Special Edition\r\nselected_profile=검증\r\ngamePath=' + stock.as_posix() + '\r\n'
    write_once(dest / 'ModOrganizer.ini', ini.encode())
    write_once(dest / VIRTUAL / 'keep.dat', b'untouched')
    return mod


CASES = [(mode, True, COUNTS[mode]) for mode in MODES] + [('clients', False, 36)]


def _flags(mode, fastfind):
    # Exercise the user-facing default as well as the explicit modes.
    flags = () if mode == 'clients' else ('--mode', mode)
    return flags if fastfind else flags + ('--no-fastfind',)


def _exercise_checks(script, root, mod, meta):
    plugins = mod / 'SKSE/Plugins'
    overwrite = root / VIRTUAL

    def check(mode, bad=None, fastfind=True):
        before = snapshot(root)
        msg = invoke(script, root, 'check', _flags(mode, fastfind), expected=2 if bad else 0)
        require(snapshot(root) == before, 'check changed fixture')
        require(not bad or bad in msg, mode + ' expected rejection ' + str(bad))
        return msg

    conflicts = ['ActiveStartup.dll', 'StartupD3DCache.dll', 'StartupFontCache.dll', 'ActiveToolhelpFast.dll',
                 'StartupVMSync.dll', *sorted(AUDITS)]
    for name in conflicts:
        path = plugins / name
        write_once(path, b'conflict')
        check('clients', name)
        path.unlink()
    for name, modes in (('OARStartup.fastSort', ('core',)), (PAGES, ('core', 'clients')),
                        ('SkyrimStartupEarly.fast', ('vfs',)), (FASTFIND, ('vfs',))):
        path = plugins / name
        write_once(path, b'orphan')
        for mode in modes:
            check(mode, name)
        if name == FASTFIND:
            check('clients', name, False)
        path.unlink()

    replacement = overwrite / 'EngineFixes.dll'
    checked_copy(script.parent / 'payload' / replacement.name, replacement, BETA_EXTRA[replacement.name])
    for mode in ('clients', 'core', 'vfs'):
        check(mode, replacement.name)
    replacement.unlink()
    for mode in ('clients', 'core', 'vfs'):
        check(mode)  # The original DLL in the enabled mod must be accepted.

    custom = overwrite / 'EngineFixesCustom.toml'
    write_once(custom, b'[Patches]\nbFormCaching = false\n')
    require('bFormCaching=false' in check('beta1'), 'disabled FormPages warning missing')
    custom.unlink()
    for name in sorted(meta['dependencies'].keys() | meta['beta1_loader'].keys()):
        target = (mod / 'Root' if name in meta['beta1_loader'] else plugins) / name
        saved = root.parent / name
        target.rename(saved)
        for wrong in (False, True):
            if wrong:
                write_once(target, b'wrong build')
            check('beta1', name)
            check('clients', name if name in meta['client_dependencies'] else None)
            check('core')
        target.unlink()
        saved.rename(target)
    return dict(conflict_rejected=conflicts, missing_and_mismatch_rejected=sorted(meta['dependencies']),
                orphan_switch_rejected=True, leftover_replacement_rejected=True, original_accepted=True,
                beta1_loader_rejected=sorted(meta['beta1_loader']), form_caching_warning=True)


def drill(base, proof):
    src = rooted(base)
    runs = []
    with _workspace(src, proof) as (spec, meta, kit):
        root = kit.parent / '독립 환경'
        mod = _copy_fixture(src, root, meta)
        script = kit / 'manage.py'
        before = snapshot(root)
        results = _exercise_checks(script, root, mod, meta)
        require(snapshot(root) == before, 'fixture changed')
        for mode, fastfind, count in CASES:
            flags = _flags(mode, fastfind)
            invoke(script, root, 'check', flags)
            require(snapshot(root, (VAULT,)) == before, 'check wrote files')
            invoke(script, root, 'enable', flags)
            invoke(script, root, 'verify')
            state = json_load(root / VAULT / 'active/state.json')
            require(state['mode'] == mode and state['fastfind'] is fastfind and len(state['files']) == count,
                    'wrong selection')
            for k, row in meta['payload'].items():
                path = root / k if k in VFS else root / VIRTUAL / k
                selected = row['layer'] in MODES[MODES.index(mode):] and (fastfind or k != FASTFIND)
                require(sha(path) == row['sha'] if selected else not exists(path), 'wrong payload ' + k)
            require(sha(root / 'ModOrganizer.ini') == before['ModOrganizer.ini'], 'INI changed')
            invoke(script, root, 'restore')
            require(snapshot(root, (VAULT,)) == before, 'restoration ' + mode)
            runs.append(dict(mode=mode, fastfind=fastfind, count=count, verified=True, restored=True))
    return dict(archive=spec['archive'], sha256=spec['sha256'], runs=runs, original_files=len(before),
                prerequisites=6 + sum(len(meta[k]) for k in ('required', 'dependencies', 'loader', 'beta1_loader')),
                ini_unchanged=True, live_install=False, launched_game=False, **results)


def check_live(base, proof):
    src = rooted(base)
    modes = []
    with _workspace(src, proof) as (spec, meta, kit):
        for mode, fastfind, count in CASES:
            warnings = []
            error = None
            try:
                msg = invoke(kit / 'manage.py', src, 'check', _flags(mode, fastfind))
                warnings = [line for line in msg.splitlines() if line.startswith('경고.')]
                require(f' {mode} {count} 개 파일' in msg, 'unexpected selection ' + mode)
            except (OSError, ValueError, subprocess.SubprocessError) as exc:
                error = str(exc).strip() or type(exc).__name__
            modes.append(dict(mode=mode, fastfind=fastfind, count=count, passed=error is None,
                              warnings=warnings, error=error))
    return dict(archive=spec['archive'], sha256=spec['sha256'], live_readonly=True, modes=modes,
                passed=all(m['passed'] for m in modes),
                default_passed=next(m['passed'] for m in modes if m['mode'] == 'clients' and m['fastfind']))


def main(argv=None):
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('action', nargs='?', default='pack', choices=('pack', 'rehearse', 'check'))
    cli.add_argument('--source', type=Path)
    cli.add_argument('--out', type=Path)
    args = cli.parse_args(argv)
    if args.action == 'pack':
        return pack()
    if not args.source:
        cli.error('--source is required for rehearse and check')
    src = rooted(args.source)
    if args.out:
        ensure_outside(args.out, src, '--out')
    run = drill if args.action == 'rehearse' else check_live
    result = run(src, DIRECT / 'package.json')
    raw = _json(result)
    if args.out:
        write_once(ensure_outside(args.out, src, '--out'), raw)
    print(raw.decode(), end='', flush=True)
    if args.action == 'check':
        require(result['passed'], '일부 구성 검사에 실패했습니다. 구성별 결과를 확인하세요.')
    return result


if __name__ == '__main__':
    main()
