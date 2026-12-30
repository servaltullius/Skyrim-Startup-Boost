"""Validate the isolated stock MO2 runtime fixture, including the actual loaded pair."""
from datetime import datetime
import hashlib
import json
from pathlib import Path
import re

from .check_exit import check_exit, check_oar_exit
from .compat import COMMON, FOLDERS, LOADER_ERROR, ROUTES, decisions, require, text_decisions
from ..package_nexus import BUILDS, RC1, RC2, RC3, RC4, RC8, RC10, RC12, RC13, RC14, RC14_INI, RC15, RC16, RC17, TEST7, TEST7_INI, since

METADATA = {TEST7: "01020032", RC1: "01020033", RC2: "01020034", RC3: "01020035", RC4: "01020036", RC8: "01020038", RC10: "01020039", RC12: "0102003B", RC13: "0102003C", RC14: "0102003D", RC15: "0102003E", RC16: "0102003F", RC17: "01020040"}
DEDICATED = since(RC4)  # Cell stream, KID file filter and startup icons.
SHARED = since(RC14)  # They report COMMON and ship RC14.ini.

RUNTIMES = {
    'se': ('1.5.97', '2.0.20', '01050610', 27),
    'prev': ('1.6.1170', '2.2.8', '01064920', 27),
    'ae': ('1.7.104', '2.3.1', '01070680', 26),
}


def read(path):
    return path.read_text(encoding='utf-8-sig')


def check_runtime(run: Path, fixture: str, *, release=TEST7, mods=None):
    require(release in METADATA, "Unknown runtime build")
    require(mods is None or (fixture == 'prev' and (
            (release == RC1 and mods in ('before', 'after')) or
            (release in DEDICATED and mods in ('before', 'combined')) or
            (release in (RC2, RC3) and mods in ('before', 'after', 'combined')))),
            'Unexpected update profile')
    version, skse, packed, modules = RUNTIMES[fixture]
    if release in SHARED:
        modules += len(COMMON)
    check_exit(run)
    restored = json.loads((run / 'restored.json').read_bytes())
    require({'cache/startup-v1.bin', 'fonts/fonts-v1.bin'} <= restored.keys(), 'Shared cache coverage')
    portable = run / 'MO2'
    logs = run / 'result' / 'logs'
    pid = read(run / 'owned').strip()
    menu = json.loads((run / 'menu.json').read_bytes())
    inputs = json.loads((run / 'inputs.json').read_bytes())
    require(pid.isdecimal() and str(menu['processId']) == pid, 'Unowned menu')
    require(not (run / 'dialog.json').exists() and not list(run.glob('*.dmp')) and
            not list(portable.rglob('crash-*.log')), 'Modal or crash evidence')
    overlay = portable / 'mods' / 'Startup Suite QA' / 'SKSE' / 'Plugins'
    for name, digest, field in [('ActiveStartupSuite.dll', BUILDS[release], 'candidateHash'),
                                ('ActiveStartupSuite.ini', RC14_INI if release in SHARED else TEST7_INI, 'iniHash')]:
        require(inputs[field] == digest == hashlib.sha256((overlay / name).read_bytes()).hexdigest().upper(),
                'Unverified overlay file')
    require(menu['hash'] == BUILDS[release] and Path(menu['module']) ==
            run.parent / 'MO2' / overlay.relative_to(portable) / 'ActiveStartupSuite.dll', 'Wrong loaded DLL')
    options = inputs['options']
    hashes = json.loads((Path(__file__).parents[1] / 'options/originals.json').read_bytes())['files']
    official = {name: pins['mo2-2.5.2-official'] for name, pins in hashes.items()}
    require({name: v['Hash'] for name, v in options.items()} == official, 'Unexpected MO2/USVFS')
    for name, digest in official.items():
        require(hashlib.sha256((portable / name).read_bytes()).hexdigest().upper() == digest, 'MO2 binary drift')
    skse_log = read(logs / 'skse64.log')
    require(f'version = {skse} {packed} ' in skse_log and
            f'ActiveStartupSuite {METADATA[release]}) loaded correctly' in skse_log, 'SKSE runtime or plugin mismatch')
    play = read(run / 'gameplay.txt').splitlines()
    require(play == [f'verified={pid} mainMenu=True', 'cell=0x00032AE7', 'reload=0x00032AE7'],
            'QASmoke not confirmed')
    slot = f'BoostMoqaSE{pid}'
    saves = portable / 'profiles' / f'Runtime {fixture} QA' / 'saves'
    require(all((saves / f'{slot}.{ext}').stat().st_size > 0 for ext in ('ess', 'skse')), 'Empty save pair')
    require(f"game load '{slot}'" in read(logs / 'devbench.log'), 'Missing actual load')
    suite = read(logs / 'ActiveStartupSuite.log')
    require(f'SUITE_INIT1 disabled=0 pid={pid} modules={modules} ' in suite and
            f'SUITE_MENU1 pid={pid}' in suite, 'Missing suite event')
    require(not re.search(r'\[E\]|callback_failed=1|different=[1-9]|selfRejected=[1-9]|auditMismatch=[1-9]', suite),
            'Suite error or mismatch')
    for pattern in (r'FONTEND1 .*armed=1 error=0', r'VMSYNC_INIT1 .*armed=1 .*error=0',
                    r'IniLearn1 .*learned=[1-9]', r'Placement1 .*fast=1\b',
                    r'InitWait1 .*fast=1 guard=1 .*errors=0', rf'CHILD1 {pid} 2\b',
                    r'GRAPHICS_END queued=([1-9]\d*) compiled=\1 failed=0'):
        require(re.search(pattern, suite), f'Unverified feature {pattern}')
    loader = read(logs / 'ActiveStartupSuite.Loader.log')
    mapped = re.search(r'\[PluginFileMap\] SUMMARY at kPostLoadGame: on, files mapped ([1-9]\d*) ', loader)
    require(mapped and not LOADER_ERROR.search(loader), 'Loader mismatch')
    if release in (RC1, RC2, RC3, *DEDICATED):
        require('LoaderWindow1' not in suite, 'Experimental loader window in RC')
        check_rc_routes(suite, fixture, mods, release)
        if mods:
            check_mod_update(logs, overlay, mods, release)
    if release in (RC2, RC3, *DEDICATED):
        check_text_routes(suite, mods, release)
        if mods:
            check_shared_work(loader)
    check_features(logs, suite, fixture, release)
    if fixture == 'se':
        check_oar_exit(run, menu_preload=True, reload=True, modules=modules)
    start, ready = (datetime.fromisoformat(read(run / name).strip()) for name in ('start.utc', 'menu-ready.utc'))
    elapsed = (ready - start).total_seconds()
    require(0 < menu['menuSeconds'] <= elapsed, 'Inconsistent clocks')
    windows = json.loads((run / 'windows.json').read_bytes())
    require(windows.pop('pid') == int(pid), 'Wrong Windows event PID')
    check_windows(windows, start, ready)
    details = check_counters(suite, fixture)
    return dict(runtime=version, skse=skse, menu_s=round(menu['menuSeconds'], 3), verified_menu_s=round(elapsed, 3),
                mapped=int(mapped[1]), shaders=int(re.search(r'GRAPHICS_END queued=(\d+)', suite)[1]),
                reload='0x00032AE7', exit=0, restored_files=len(restored), windows=windows, **details)


def check_windows(evidence, start, ready):
    since, restored, through = (datetime.fromisoformat(evidence[key])
                                for key in ('from_utc', 'restored_utc', 'through_utc'))
    require(since == start < ready < restored <= through, 'Incomplete Windows event window')
    require(evidence['application_1000'] == evidence['wer_dumps'] == 0, 'Windows error evidence')


def check_counters(suite, fixture):
    def fields(name):
        lines = re.findall(rf'\b{name} ([^\n]+)', suite)
        require(len(lines) == 1, f'Missing or duplicate {name}')
        return dict(re.findall(r'(\w+)=(\S+)', lines[0]))

    schedule = fields('Schedule1')
    require(schedule['error'] == '0' and schedule['armed'] == schedule['started'] == schedule['done'] == '1',
            'Schedule failure')
    place = fields('Placement1')
    require(place['err'] == place['workererr'] == '0' and
            place['chosen'] == place['during'] != '0' and place['before'] == place['restored'] and
            place['workertarget'] == place['duringworker'] != '0', 'Placement failure')
    font = fields('FONTEND1')
    require(all(font[k] == '0' for k in ('fontsFallback', 'glyphsFallback', 'selfRejected', 'ioErrors')),
            'Font fallback or I/O failure')
    hits = int(font['fontsHit'])
    require(hits > 0 or fixture == 'se', 'Font hits missing')
    children = re.findall(r'\bCHILDEND1 ([^\n]+)', suite)
    require(len(children) == 1, 'Missing or duplicate child summary')
    cols = children[0].split()
    require(len(cols) == 16 and int(cols[0]) > 0 and cols[7:10] == ['0', '0', 'false'], 'ChildWalk failure')
    return dict(child_calls=int(cols[0]), child_direct=int(cols[6]), font_hits=hits)


def check_features(logs: Path, suite: str, fixture: str, release=TEST7):
    if fixture == 'ae':
        require('SUITE_RUNTIME version=1.7.104 address_library=5' in suite and
                re.findall(r'module=(\w+) native=runtime_170104', suite) ==
                ['CompassWait' if release in since(RC8) else 'RaceModelProbe'], 'Missing 1.7.104 policy')
        require(release not in since(RC8) or not re.search(r'\bCNO_(?:WAIT|DONE|EXIT) ', suite), 'Compass ran on 1.7.104')
    if fixture == 'se':
        require(re.search(r'CNO_DONE skipped_waits=\d+ disable=0\b', suite) and
                'CNO_EXIT installed=true' in suite and
                read(logs / 'ActiveStartupSuite.compass.log').splitlines() == ['retired display object'] * 2,
                'Missing Compass teardown')
        require('KID_DONE items=1041 candidates=968 total=2082 accepted=968 missed=0 fallback=0' in suite,
                'KID fixture mismatch')


def check_shared_work(loader):
    """Require actual work in the engine even if an individual mod changes ABI."""
    for name, stage, metric in (('BSStringPoolFast', 'DataLoaded', 'hits'),
                                ('PluginFileMap', 'PostLoadGame', 'reads'),
                                ('DynamicCastCache', 'PostLoadGame', 'hits')):
        rows = re.findall(rf'\[{name}\] SUMMARY at k{stage}: ([^\n]+)', loader)
        require(len(rows) == 1 and re.search(rf'\b{metric} ~?[1-9]\d*\b', rows[0]) and
                re.search(r'\bchecks [1-9]\d*, MISMATCHES 0\b', rows[0]), f'No verified work for {name}')


def check_text_routes(suite, mods, release=RC2):
    rows = text_decisions(suite)
    expected = {'Modex', 'PhotoMode'} if mods == 'combined' else {'Modex'} if mods == 'after' else set()
    if release in (RC3, *DEDICATED) and mods in ('combined', 'after'):
        expected.add('KID')
    require(rows.keys() == expected, 'Unexpected or missing text integration')
    for name, row in rows.items():
        # The two-rule 5.0.1 fixture does not call the Windows conversion APIs
        # during this window. Keep that observation distinct from acceleration.
        if name == 'KID' and row['state'] == 'unused':
            require(row == dict(state='unused', checked=0, used=0, different=0, restored=1),
                    'Invalid idle KID conversion path')
            continue
        require(row['state'] == 'active' and row['checked'] and row['used'] and
                row['restored'] and not row['different'], f'No verified text acceleration for {name}')


def check_data_list(suite):
    """Require that the game got the shared list of Data. The row of MissingFiles also counts other answers.

    No mod of the fixtures lists Data, so used= can stay 0."""
    rows = {}
    for name in ('START', 'GAME', 'RESULT'):
        found = re.findall(rf'\bDATA_LIST_{name} ([^\r\n]*)', suite)
        require(len(found) == 1, f'No single record of the shared list: {name}')
        rows[name] = dict(re.findall(r'(\w+)=("[^"]*"|\S+)', found[0]))
    start, game, result = rows.values()
    require((start.get('shared'), start.get('notified'), game.get('attached')) == ('1', '1', '1'), 'The shared list did not start')
    require(all(result.get(key, '').isdigit() and int(result[key]) for key in ('names', 'game', 'checked')),
            'The game did not use the shared list, or nothing checked it')
    require(result.get('different') == '0' and result.get('ended') == '""', 'The shared list ended before the menu')


def check_rc_routes(suite, fixture, mods=None, release=RC3):
    # Two features of the core may use the same function of a mod. Neither may keep the other one out.
    require(' skipped=imports' not in suite, 'A feature found its import taken')
    rows = decisions(suite)
    wanted = {**(COMMON if release in SHARED else {}), **(FOLDERS if release in since(RC16) else {})}
    common = {name: rows.pop(name) for name in COMMON | FOLDERS if name in rows}
    require(set(common) == set(wanted), 'Missing or unexpected common decision')
    for name, row in common.items():
        # The game always asks for files that are absent and, without CRDW, always reads its folders.
        # The fixtures have no CRDW, and they may have no plugin for AddressLists and PluginMemory.
        allowed = {'MissingFiles': {('active', 'applied')}, 'FolderLists': {('active', 'applied')},
                   'SteamInput': {('native', 'runtime') if fixture == 'se' else ('active', 'applied')}}.get(
                       name, {('active', 'applied'), ('native', 'no_eligible_input')})
        require((row['state'], row['reason']) in allowed, f'Unexpected outcome for {name}')
        require(name not in ('MissingFiles', 'FolderLists') or row['checked'], f'Answers of {name} that nothing checked')
    if release in since(RC17):
        check_data_list(suite)
    updated = release in DEDICATED and mods == 'combined'
    dedicated = release in DEDICATED and mods in ('before', 'combined')
    limited = release not in since(RC12)  # These cores leave no feature out for the game version alone.
    expected_routes = dict(ROUTES)
    if updated:
        expected_routes.update(PhotoMode='wic_icons', KID='plugin_filter')
    require({name: row['route'] for name, row in rows.items()} == expected_routes, 'Missing compatibility decision')
    for name, row in rows.items():
        if dedicated and name in ('Modex', 'PhotoMode', 'KID'):
            require(row['state'] == 'active' and row['reason'] == 'applied'
                    and row['checked'] > 0 and row['used'] > 0 and not row['different']
                    and not row['image'].endswith('-00000000'), f'Unverified dedicated work for {name}')
            continue
        if (name == 'Modex' and mods) or (name == 'PhotoMode' and mods == 'combined'):
            expected = ('active', 'applied') if mods == 'before' else ('native', 'unsupported')
            require((row['state'], row['reason']) == expected and not row['image'].endswith('-00000000'),
                    f'Unexpected {name} update decision')
            continue
        se_reasons = {'Wheeler': 'runtime' if limited else 'missing', 'OARRefresh': 'runtime_or_existing',
                      'OARNames': 'absent_runtime_or_existing'}
        expected = se_reasons.get(name, 'missing') if fixture == 'se' else 'missing'
        require(row['state'] == 'native' and row['reason'] == expected,
                f'Unexpected profile outcome for {name}')
    require(suite.count('MODEX_CELLS skipped=unverified_runtime') == int(limited and fixture != 'prev')
            and suite.count('MODEX_CELLS installed=1') == int(mods == 'before' or updated), 'Modex runtime guard')


def check_mod_update(logs, overlay, mods, release=RC3):
    old = mods == 'before'
    pair = ('f8dc4af473b89131eecbdbe1ff19e33149b22ff73fcbb035fe5bbce0dd4bd712',
            'e7526b84193e04cab0b73735698311a36c0851c3726c7ef6cf57e2c6aa2065ce') if old else (
            'bdca47f63131972a0767bf1f6be44084dc4e85dca04f6811e83822759086f5a4',
            '5191d62c0baf864146c5c4dfed9b5d3143f48013d4fa936e309a1244297b6496')
    skse = read(logs / 'skse64.log')
    binaries = {'Modex.dll': pair[0], 'po3_KeywordItemDistributor.dll': pair[1],
                'po3_Tweaks.dll': '41a1bf46ce1f44784e112da46b6092a9335f80016d7b4359d68c509ee639864b'}
    if release in DEDICATED and old:
        binaries['po3_PhotoMode.dll'] = 'a3599e46d8b7321075d795ba881d265cd543ffc515c3b041f4b6e90f3a63d024'
    if mods == 'combined':
        binaries.update({
            'po3_PhotoMode.dll': 'a0d431489c68858ccb2e022bf3e512859bfe2e4fe82f133132f82028f3451956',
            'RaceSwapper.dll': '5d3fbdc2a6434776a2a28c8c5a8b204671903aaf09c681128eee5d5bb90f5a9a',
        })
        require('Installed console command' in read(logs / 'po3_PhotoMode.log')
                and 'Finished categorizing' in read(logs / 'RaceSwapper.log'), 'Incomplete mod initialization')
    for name, digest in binaries.items():
        require(hashlib.sha256((overlay / name).read_bytes()).hexdigest() == digest
                and re.search(rf'^plugin {re.escape(name)} .* loaded correctly', skse, re.M),
                f'Unexpected update input {name}')
    modex = read(logs / 'Modex.log')
    require('Modex API Ready.' in modex and '[error]' not in modex, 'Modex initialization failed')
    require(modex.count('Cached 2347 cells from 5 mods. Raw records 73723') == 1, 'Modex result changed')
    kid = read(logs / 'po3_KeywordItemDistributor.log')
    folder = 'Data\\' if old else 'Data\\KeywordItemDistributor\\'
    require(folder + 'BoostSample_KID.ini' in kid and
            re.findall(r'(BoostTestBook\w*) .*?added to (\d+/\d+)', kid) ==
            [('BoostTestBook', '821/1042'), ('BoostTestBookTwo', '147/1042')], 'KID distribution changed')
    suite = read(logs / 'ActiveStartupSuite.log')
    require(('KID_INDEX skipped=absent_or_unsupported' in suite) == (not old and release not in DEDICATED)
            and ('KID_INDEX installed=true' in suite) == old, 'Unexpected KID activation')
    if release in DEDICATED:
        require('MODEX_CELL_RESULT visits=8 eligible=8 used=7 checked=1 records=76682 named=3489 '
                'different=0 other=0 disable=0 sequence=1cc94d810c1d0693' in suite, 'Changed cell stream')
    if old:
        require('KID_DONE items=1042 candidates=968 total=2084 accepted=968 missed=0 fallback=0 disable=0' in suite
                and (release in DEDICATED or 'MODEX_CELL_RESULT visits=5 eligible=5 used=4 checked=1' in suite),
                'Missing active feature evidence')
    elif release in DEDICATED:
        require('KID_DONE' not in suite and re.search(r'KID_FILTER workers=[1-9]\d* criteria=1 disable=0\b', suite)
                and sum(decisions(suite)['KID'][k] for k in ('checked', 'used')) == 2084,
                'New dedicated routes missing or legacy KID unexpectedly active')
    else:
        require('KID_DONE' not in suite and 'MODEX_CELL_RESULT' not in suite, 'Unexpected update hook')
