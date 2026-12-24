"""Check an isolated launcher's status and its changed SKSE files after restore."""

import json
import hashlib
from pathlib import Path
import re
import sys


def check_exit(run: Path):
    logs = run / 'result' / 'logs'
    if not (logs / 'skse64.log').is_file():
        raise ValueError('Missing SKSE evidence')
    status = (run / 'status.txt').read_text(encoding='utf-8-sig').splitlines()
    faults = [p.name for p in logs.iterdir()
              if p.name.lower().startswith('crash-') and p.suffix.lower() in ('.log', '.dmp')]
    if faults:
        raise ValueError(f'New crash evidence: {sorted(faults)}')
    if not status or status[-1] != 'exit code=0':
        raise ValueError('Missing or nonzero exit code')
    before, after = (json.loads((run / name).read_bytes())
                     for name in ('before.json', 'restored.json'))
    if not before or before != after:
        raise ValueError('Restore mismatch')


def check_oar_exit(run: Path, *, menu_preload: bool, reload: bool, modules: int = 19):
    """Check the SE OAR fixture, not an arbitrary user's mod configuration."""
    check_exit(run)
    logs = run / 'result' / 'logs'
    suite = (logs / 'ActiveStartupSuite.log').read_text(encoding='utf-8-sig')
    play = (run / 'gameplay.txt').read_text(encoding='utf-8-sig').splitlines()
    pid = (run / 'owned').read_text(encoding='utf-8-sig').strip()
    if not pid.isdecimal() or f'verified={pid} mainMenu=True' not in play:
        raise ValueError('Missing owned menu')
    if reload and play[-2:] != ['cell=0x00032AE7', 'reload=0x00032AE7']:
        raise ValueError('Missing QASmoke reload')
    if not all(token in suite for token in (
            f'SUITE_INIT1 disabled=0 pid={pid} modules={modules} ', f'SUITE_MENU1 pid={pid}',
            'OAR_EXIT installed=true', 'OAR_PROJECTS installed=true', 'OAR_BATCH_START installed=1',
            'OAR_DISCOVERY dirs=5 expected=1 observed=1 matches=true', 'OAR_DONE disable=0')):
        raise ValueError('Missing suite or OAR startup evidence')
    if menu_preload and not re.search(r'OAR_BATCH projects=2 .*different=0\b', suite):
        raise ValueError('Missing menu batch')
    events = (logs / 'ActiveStartupSuite.exit.log').read_text().splitlines()
    count = 2 if menu_preload else 0
    expected = (['OAR exit armed'] + ['dummy created'] * count +
                ['scene manager live'] + ['dummy detached'] * count + ['engine stopped'])
    late = set(events[len(expected):])
    # Cores before 1.2.3.9 wrote one other line for the same step.
    if events[:len(expected)] != expected or late not in (set(), {'late reference ignored'}, {'retired project'}):
        raise ValueError('Unexpected OAR shutdown sequence')
    if (menu_preload or reload) and len(events) == len(expected):
        raise ValueError('Missing late release')


def check_full_se(run: Path, candidate: Path, *, menu_preload=True):
    """Check the portable Full fixture with two book rules and the GAR sample."""
    check_oar_exit(run, menu_preload=menu_preload, reload=True)
    menu = json.loads((run / 'menu.json').read_bytes())
    inputs = json.loads((run / 'inputs.json').read_bytes())
    pid = (run / 'owned').read_text().strip()
    digest = hashlib.sha256(candidate.read_bytes()).hexdigest().upper()
    if (str(menu['processId']) != pid or menu['hash'] != digest or
            inputs['candidateHash'] != digest):
        raise ValueError('Candidate drift')
    portable = run / 'MO2'
    plugin = portable / 'mods' / 'SE1597 Startup Suite QA' / 'SKSE' / 'Plugins'
    if ((plugin / candidate.name).read_bytes() != candidate.read_bytes() or
            (plugin / 'ActiveStartupSuite.ini').read_bytes() !=
            (Path(__file__).resolve().parents[1] / 'Universal.ini').read_bytes()):
        raise ValueError('Full overlay drift')
    saves = portable / 'profiles' / 'SE1597 Full QA' / 'saves'
    if not all((saves / f'BoostMoqaSE{pid}.{ext}').stat().st_size for ext in ('ess', 'skse')):
        raise ValueError('Empty save pair')
    if set(inputs['options']) != {'ModOrganizer.exe', 'usvfs_x64.dll', 'usvfs_x86.dll',
                                  'usvfs_proxy_x64.exe', 'usvfs_proxy_x86.exe'}:
        raise ValueError('Incomplete Full setup')
    for name, option in inputs['options'].items():
        if hashlib.sha256((portable / name).read_bytes()).hexdigest().upper() != option['Hash']:
            raise ValueError(f'Changed option: {name}')
    usvfs = f'usvfs dll 0.5.7.2-pr99-alpha.9-opt.2p.1 initialized in process {pid}'
    if not any(usvfs in p.read_text(errors='replace').splitlines()
               for p in (portable / 'logs').glob('usvfs-*.log')):
        raise ValueError('Missing in-game USVFS evidence')
    logs = run / 'result' / 'logs'
    suite = (logs / 'ActiveStartupSuite.log').read_text(encoding='utf-8-sig')
    for pattern in (
        r'THFAST_INIT1 .*armed=1 error=0', r'CHILD1 \d+ 2', r'FORM1 \d+ false 26',
        r'Placement1 .*fast=1', r'InitWait1 .*fast=1 guard=1', r'D3DSTART1 \d+ 1 [01] 1',
        r'FONTSTART1 .*armed=1 error=0', r'VMSYNC_INIT1 .*armed=1 .*error=0',
        r'IniLearn1 .*learned=\d+', r'CNO_WAIT installed=true', r'FCL_DONE .*joined=1 disable=0',
        r'KID_DONE items=1041 candidates=968 total=2082 accepted=968 missed=0 fallback=0',
        r'QUERY_RESULT .*failed=false queries=[1-9]', r'PIXIMAGE1 \d+ \d+ \d+ [1-9]',
        r'PIXLINE1 \d+ \d+ \d+ [1-9]', r'PIXEND1 false 0', r'PIXSAVE1 false [1-9]\d* [1-9]',
        r'GRAPHICS_END queued=([1-9]\d*) compiled=\1 failed=0',
    ):
        if not re.search(pattern, suite):
            raise ValueError(f'Unverified feature: {pattern}')
    loader = (logs / 'ActiveStartupSuite.Loader.log').read_text(encoding='utf-8-sig')
    if 'files mapped 5 ' not in loader or re.search(r'MISMATCHES [1-9]', loader):
        raise ValueError('Loader mismatch')


if __name__ == '__main__':
    for name in sys.argv[1:]:
        check_exit(Path(name))
        print('Clean exit and restore:', Path(name).name)
