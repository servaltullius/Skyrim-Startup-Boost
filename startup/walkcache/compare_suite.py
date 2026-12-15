"""Separate validation of same-launch CRDW enumeration and optional MO2 catalog reuse."""
from datetime import datetime
import argparse
import json
from pathlib import Path
import re
from statistics import mean

from startup.suite.compare_drs import VERIFY, launcher
from startup.suite.compare_trials import distribution
from startup.suite.phase3_timing import compare, load, log, require, shader_summary, stamp, trial_summary
from startup.walkcache.inspect_cache import equivalent, scan
from startup.walkcache.mapper import ROOTS, generation

GENERATE = ('Gen1', 'Gen2')
ORDER = ('Off1', 'On1', 'On2', 'Off2')
AUDIT = ('Ref1', 'Audit1')


def catalog_events(events, mode):
    request, mapping, finish = events
    require(request == {'event': 'request', 'selected': True} and mapping['event'] == 'mapping'
            and finish['event'] == 'finished' and finish['code'] == 0, 'Invalid catalog event order')
    cache = mode in GENERATE
    require((cache or mode.startswith('On')) and
            (mapping['mode'], mapping['slot'], finish['status']) ==
            ('CACHE' if cache else 'LOAD', 'one' if mode == 'Gen1' else 'two', 'verified' if cache else 'reuse'),
            'Unexpected catalog mode or generation')
    require(re.fullmatch('[0-9a-f]{64}', mapping['key']) and re.fullmatch('[0-9a-f]{64}', mapping['stamp'])
            and mapping['seconds'] > 0, 'Missing catalog validation')
    return mapping


def catalog(folder, state, mode):
    crdw = log(folder, 'CRDW')
    require('CRDW AE 1.1.5' in crdw and not re.search(r'failed|fallback|\] \[(?!I\])\w\] ', crdw, re.I),
            'CRDW version or errors')
    file = folder/'catalog.jsonl'
    paths = [Path(s.strip()) for s in re.findall(r'Opening: ([^\r\n]+)', crdw)]
    active = re.findall(r'Accelerated data\\([A-Z]+)\\', crdw)
    if mode not in GENERATE and not mode.startswith('On'):
        require(not file.exists() and not paths and active ==
                'TEXTURES MESHES INTERFACE MUSIC SOUND SCRIPTS GRASS STRINGS'.split(), 'Not an original walk')
        return None
    mapping = catalog_events([json.loads(line) for line in file.read_text(encoding='utf8').splitlines()], mode)
    directory = state/'trees'/mapping['key']/mapping['slot']/'list'
    require(not active and sorted(paths) == sorted(directory/f'data_{k}_.cache' for k in ROOTS),
            'CRDW did not open the requested lists')
    return mapping


def verify_lists(state, key):
    path = state/'trees'/key
    copies = []
    for slot in ('one', 'two'):
        files = scan(path/slot/'list')
        require(files == generation(path/slot, key), 'Catalog proof or list changed')
        copies.append(files)
    require(equivalent(*copies), 'Different file names, order or sizes')
    return {name: {k: row[k] for k in ('items', 'sequence')} for name, row in copies[0].items()}


def observation(text, ahead):
    line, = re.findall(r'\] WALK_STUDY (.+)', text)
    stats = {k: int(v) for k, v in re.findall(r'(\w+)=(-?\d+)', line)}
    require(stats['ahead'] == stats['ready'] == int(ahead) and stats['installed'] == stats['restored'] == 1
            and stats['failed'] == 0 and stats['opens'] == stats['ends'] > 0 and stats['live'] > stats['files'] > 0
            and stats['wait_us'] > 0 and stats['live_us'] >= stats['api_us'] > 0, 'Incomplete native walk')
    if not ahead:
        require(not any(stats[k] for k in ('worker_us', 'lead_us', 'items', 'prepared', 'changed')),
                'Unexpected worker in control')
    stats['equal'] = bool(ahead and stats['prepared'] == stats['live'] and stats['items'] == stats['files']
                          and not any(stats[k] for k in ('changed', 'names', 'sizes', 'attrs', 'errors')))
    return stats


def contrasts(rows):
    def values(r):
        p, s = r['phases'], r['spans']
        return dict(mo_game=p['mo_to_game'], game_device=s['game_device'],
                    device_input=p['game_to_input']-s['game_device'],
                    input_data=p['input_to_data'], data_ready=p['data_to_ready'],
                    game_input=p['game_to_input'], menu=r['menu'], load=r['load'])

    pairs = []
    for a, b in zip(ORDER[::2], ORDER[1::2]):
        off, on = (a, b) if a.startswith('Off') else (b, a)
        left, right = values(rows[off]), values(rows[on])
        delta = {name: round(left[name]-right[name], 6) for name in left}
        require(abs(sum(delta[k] for k in ('mo_game', 'game_input', 'input_data', 'data_ready')) -
                    delta['menu']) < .00001, 'Inconsistent phases')
        pairs.append(dict(order=[a, b], off_minus_on_s=delta))
    means = {}
    for mode in ('Off', 'On'):
        group = [values(rows[k]) for k in ORDER if k.startswith(mode)]
        means[mode] = {k: round(mean(r[k] for r in group), 6) for k in group[0]}
    return dict(pairs=pairs, mean_s=means)


def study(root, state, modes=GENERATE + ORDER + AUDIT):
    def folder(name):
        return root/('suiteWalk' + name)/'B1'

    full = [folder(k) for k in modes if k not in GENERATE]
    menus = [folder(k) for k in modes if k in GENERATE]
    records = compare(full, menus)
    pin = next(v for v in load(VERIFY/'trials.json').values() if v['mode'] == 'fast')
    reference = load(VERIFY/'timings.json')['suitePSOff1']
    ini = (root/'suitePSOff1/staging/ActiveStartupSuite.ini').read_bytes()
    kid = [distribution(log(root/f'suiteQueryRef{i}'/'B1', 'po3_KeywordItemDistributor')) for i in (1, 2)]
    key = stamp_id = order = audit_dll = None
    results = {}
    for mode in modes:
        f = folder(mode)
        row = records[f.parent.name+'/B1']
        final = load(f.parent/'final.json')
        require(not final['aborted'] and final['snapshot_unchanged'] and final['deployment_absent']
                and not (final['save_drift'] or final['new_crashes'] or load(f.parent/'session-after.json')['locked']),
                'Incomplete restoration')
        summary, listeners = trial_summary(f, row, pin, menu_only=f in menus)
        suite = log(f, 'ActiveStartupSuite')
        shader_summary(suite, False, summary)
        sequence = [r['plugin'] for r in listeners]
        order = order or sequence
        require(sequence == order and summary['d3d_cache']['hits'] == reference['d3d_cache']['hits'],
                'Different recipients or compiler cache')
        current = distribution(log(f, 'po3_KeywordItemDistributor'))
        require(current in kid, 'KID distribution outside both controls')
        summary.update(kid_reference=kid.index(current)+1, bg_launch=row['bg_launch'], bg_ready=row['bg_ready'])
        if mode.startswith(('Audit', 'Ref')):
            ahead = mode.startswith('Audit')
            audit_dll = audit_dll or row['dll_sha256']
            expected = ini + b'\r\n[WalkAudit]\r\nAhead=' + str(int(ahead)).encode() + b'\r\n'
            require(row['dll_sha256'] == audit_dll and (f.parent/'staging/ActiveStartupSuite.ini').read_bytes()
                    == expected, 'Different audit setup')
            summary['walk'] = observation(suite, ahead)
        else:
            require(all(row[k] == reference[k] for k in ('ini_sha256', 'dll_sha256')), 'Different shader-off setup')
        session = load(f/'session.json')
        game, mo = (datetime.fromisoformat(session[k]) for k in ('game', 'mo'))
        summary['launcher'] = launcher(log(f, 'mo_interface'), mo, game)
        start = stamp(suite, 'PS_STUDY stage=postpost', game)
        device = stamp(log(f, 'SkyrimUpscaler'), 'Calling original D3D11CreateDeviceAndSwapChain', game)
        summary['postpost_device'] = (device-start).total_seconds()
        report = catalog(f, state, mode)
        if report:
            key, stamp_id = key or report['key'], stamp_id or report['stamp']
            require((key, stamp_id) == (report['key'], report['stamp']), 'Different resource inventory')
            summary['mapper_s'] = round(report['seconds'], 6)
        results[mode] = summary
    out = dict(runs=results)
    if key and all(k in modes for k in GENERATE):
        out['lists'] = verify_lists(state, key)
    if all(k in results for k in ORDER):
        out['comparison'] = contrasts(results)
    return out


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('root', type=Path)
    parser.add_argument('state', type=Path)
    args = parser.parse_args()
    print(json.dumps(study(args.root, args.state), indent=2))
