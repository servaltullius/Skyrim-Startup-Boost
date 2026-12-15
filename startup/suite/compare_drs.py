"""Replay the Phase 3 NVIDIA DRS switch with fixed async shader and profile settings."""
import argparse
from collections import Counter
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import re
from statistics import mean, median

from startup.suite.phase3_timing import (compare, counters, load, log, require, shader_summary,
                                         stamp, trial_summary)
from startup.suite.compare_trials import distribution

VERIFY = Path(__file__).resolve().parents[2] / 'verification/suitePhase3'
ORDER = ('Off1', 'On1', 'On2', 'Off2', 'On3', 'Off3')
STAGES = ('postpost', 'input', 'before', 'drained', 'menu', 'save')


def drs(text, enabled):
    lines = re.findall(r'\] (DRS_STUDY .+)', text)
    require(len(lines) == len(STAGES) and all(line.startswith(f'DRS_STUDY stage={stage} ')
            for stage, line in zip(STAGES, lines)), 'Incomplete DRS event sequence')
    stats = dict(zip(STAGES, counters(lines, 'DRS_STUDY'), strict=True))
    cumulative = ('creates', 'reused', 'fallback', 'loads', 'hits', 'real', 'loadNs', 'destroys',
                  'deferred', 'mutations')
    fields = set(cumulative) | {'requested', 'installed', 'active', 'refs', 'shared', 'pinned'}
    previous = None
    for stage, item in stats.items():
        require(set(item) == fields, 'Missing counters')
        require(item['requested'] == item['installed'] == enabled, 'Wrong DRS setting')
        require(not item['mutations'] and item['active'] == (enabled and stage in STAGES[:3]),
                'Unexpected DRS state change')
        require(item['loads'] == item['hits'] + item['real'] and item['reused'] <= item['creates']
                and item['deferred'] <= item['destroys'], 'Inconsistent DRS counts')
        if previous:
            require(all(item[k] >= previous[k] for k in cumulative), 'DRS counter decreased')
        if not enabled:
            require(not any(item.values()), 'Activity in control')
        previous = item
    after = stats['drained']
    if enabled:
        require(after['real'] == 1 and after['loadNs'] > 0 and after['hits'] > 0
                and after['creates'] == after['reused'] + 1 and not after['fallback']
                and after['creates'] - after['destroys'] == after['refs'], 'Unexpected DRS reuse')
        retained = after['refs']
        for key in STAGES[3:]:
            item = stats[key]
            require(item['hits'] == after['hits'] and item['reused'] == after['reused'] and
                    item['refs'] <= retained and item['shared'] == item['pinned'] == bool(item['refs']),
                    'Reuse after shutdown or invalid retained state')
            retained = item['refs']
    return stats


def launcher(text, mo, game):
    marks = [mo.timestamp()]
    for pattern in ('starting Mod Organizer version', 'using game plugin', '[RootBuilder] Generating root mod build data.',
                    '[RootBuilder] Build complete!'):
        time, = re.findall(r'^\[([\d:. -]+) I\] .*?' + re.escape(pattern), text, re.M)
        marks.append(datetime.fromisoformat(time).replace(tzinfo=timezone.utc).timestamp())
    marks.append(game.timestamp())
    require(all(a <= b for a, b in zip(marks, marks[1:])), 'MO2 clock mismatch')
    labels = ('startup', 'game_plugin', 'before_root', 'root_build', 'after_root')
    return {name: round(b-a, 6) for name, a, b in zip(labels, marks[:-1], marks[1:], strict=True)}


def segment(folder, summary, listeners):
    data = load(folder/'session.json')
    game, mo = (datetime.fromisoformat(data[k]) for k in ('game', 'mo'))
    suite, up = (log(folder, n) for n in ('ActiveStartupSuite', 'SkyrimUpscaler'))
    adapter, = re.findall(r'Using adapter: (.+?), DeviceId=(\w+), Vendor: (\d+)', up)
    resolution, = re.findall(r'created proxy SwapChain : (\d+ x \d+)', up)
    require(int(adapter[2]) == 0x10de, 'Different GPU vendor')
    summary['gpu'] = dict(name=adapter[0], device=adapter[1], resolution=resolution)
    summary['mo2'] = launcher(log(folder, 'mo_interface'), mo, game)
    marks = [game, stamp(suite, 'SUITE_INIT1', game), stamp(suite, 'DRS_STUDY stage=postpost', game),
             stamp(up, 'Calling original D3D11CreateDeviceAndSwapChain', game)]
    pieces = [(b-a).total_seconds() for a, b in zip(marks, marks[1:])]
    require(min(pieces) >= 0 and abs(sum(pieces)-summary['spans']['game_device']) < .00001,
            'Graphics setup timeline')
    summary['early'] = dict(zip(('before_suite', 'suite_postpost', 'postpost_device'), pieces))
    summary['listeners_s'] = {r['plugin']: round(r['observed_ms']/1000, 6)
                              for r in listeners if r['observed_ms'] >= 200}


def file_profile(folder, trace):
    from startup.stacks.critical import group
    from startup.suite.phase3_timing import sample_rows, loader_intervals, timing
    session = load(folder/'session.json')
    capture = load(trace/'collector.json')
    require(capture['complete'] and capture['pid'] == session['game_pid'] and
            capture['stamp'] == session['game'] and capture['mo_pid'] == session['mo_pid'], 'Trace mismatch')
    game = datetime.fromisoformat(session['game'])
    text = log(folder, 'SkyrimUpscaler')
    main, = re.findall(r'\[\s*(\d+)\s*\] \[I\] Calling original D3D11CreateDeviceAndSwapChain', text)
    end = stamp(text, 'Calling original D3D11CreateDeviceAndSwapChain', game).timestamp()
    # Three seconds fully covered by both traces, ending before GPU setup.
    start = end-3
    loader = load(folder/'arrival.json')['tid']
    events = timing(folder)[1]
    ticks = loader_intervals(folder, events)
    done = events[-1]['utc_ns']/1e9 + events[-1]['observed_ms']/1000
    require(datetime.fromisoformat(capture['began']).timestamp() < start < end < ticks[0] < done <
            datetime.fromisoformat(capture['end']).timestamp(), 'Truncated trace')
    samples = Counter()
    work = Counter()
    leaves = Counter()
    for ts, tid, stack in sample_rows(trace, capture['pid'], start, done):
        if start <= ts < end and tid == int(main):
            label = 'last3_before_device'
        elif tid == loader and ticks[0] <= ts < done:
            label = ('input_sources' if ts < ticks[1] else 'sources_refs' if ts < ticks[2]
                     else 'refs_dispatch' if ts < ticks[4] else 'dispatch')
        else:
            continue
        samples[label] += 1
        if group(stack) == 'VFS':
            work[label] += 1
            module = stack[0][0]
            if module.startswith('usvfs'):
                leaves[label, 'usvfs'] += 1
            elif module in ('ntdll.dll', 'kernel32.dll', 'kernelbase.dll'):
                leaves[label, 'windows'] += 1
    require(len(samples) == 5, 'Missing VFS sample window')
    return {label: dict(samples=n, vfs=work[label], usvfs_leaf=leaves[label, 'usvfs'],
                        windows_leaf=leaves[label, 'windows']) for label, n in samples.items()}


def reference(root, traces):
    """Historical times are comparisons only. No addition of gains across configurations."""
    studies = load(VERIFY/'timings.json')
    reports = {}
    for label in ('suiteQueryRef1', 'suiteQueryRef2'):
        item = studies[label]
        values = item['phases']
        data = load(root/label/'B1/session.json')
        game, mo = (datetime.fromisoformat(data[k]) for k in ('game', 'mo'))
        chunks = launcher(log(root/label/'B1', 'mo_interface'), mo, game)
        reports[label] = dict(mo_to_game=values['mo_to_game'], game_to_input=values['game_to_input'],
                              dispatch=item['spans']['dispatch'], ready=item['menu'], mo2=chunks,
                              listeners={k: v['observed_ms']/1000 for k, v in item['delivery']['listeners'].items()})
    for stage, labels in [('portableClients', ('B3', 'B4', 'B7')), ('catalogOnly', ('B3', 'B4', 'B5'))]:
        old = VERIFY.parent/stage
        runs = {r['label']: r['seconds'] for r in load(old/'comparison.json')['runs']}
        messages = {r['label']: r for r in load(old/'dispatch.json')}
        for tag in labels:
            s = runs[tag]
            listeners = {r['plugin']: r['observed_ms']/1000 for r in messages[tag]['rows']}
            require(len(listeners) == messages[tag]['count'] and
                    abs(sum(listeners.values()) - s['dispatch_elapsed']) < .001, 'Historical clock mismatch')
            reports[stage+'/'+tag] = dict(mo_to_game=s['mo_to_game'], game_to_input=s['game_to_input'],
                                          dispatch=s['dispatch_elapsed'], ready=s['mo_to_ready'], listeners=listeners)
    # Rank on the current controls. Keep only identifiable recipients common to all builds.
    common = set.intersection(*(set(r['listeners']) for r in reports.values()))
    names = sorted(common, key=lambda n: (-sum(reports[k]['listeners'][n] for k in
                                            ('suiteQueryRef1', 'suiteQueryRef2')), n))
    for row in reports.values():
        row['listeners'] = {n: round(row['listeners'][n], 6) for n in names[:15]}
    profiles = {n: file_profile(root/n/'B3', traces/n) for n in ('suitePSProfileOff', 'suitePSProfileOn')}
    return dict(history=reports, file_samples=profiles)


def contrasts(rows):
    keys = ('mo_game', 'game_device', 'device_proxy', 'proxy_input', 'input_data',
            'data_ready', 'game_ready', 'menu', 'load')

    def values(row):
        t, s = row['phases'], row['spans']
        return (t['mo_to_game'], s['game_device'], s['device_proxy'], s['proxy_init3d'] + s['init3d_input'],
                t['input_to_data'], t['data_to_ready'], row['game_menu'], row['menu'], row['load'])

    pairs = []
    for left, right in zip(ORDER[::2], ORDER[1::2], strict=True):
        off, on = (left, right) if left.startswith('Off') else (right, left)
        require(off.startswith('Off') and on.startswith('On'), 'Pair without a control')
        delta = {key: round(a-b, 6) for key, a, b in zip(keys, values(rows[off]), values(rows[on]), strict=True)}
        require(abs(sum(delta[k] for k in keys[:6])-delta['menu']) < .00001, 'Unreconciled pair')
        pairs.append(dict(order=[left, right], off_minus_on_s=delta))
    means, medians = {}, {}
    for mode in ('Off', 'On'):
        runs = [values(v) for k, v in rows.items() if k.startswith(mode)]
        columns = dict(zip(keys, zip(*runs, strict=True), strict=True))
        means[mode] = {k: round(mean(v), 6) for k, v in columns.items()}
        medians[mode] = {k: median(v) for k, v in columns.items()}
    return dict(pairs=pairs, mean_s=means, median_s=medians)


def collect(root):
    folders = [root/('suiteDRS'+mode)/'B1' for mode in ORDER]
    records = compare(folders, [])
    phase = load(VERIFY/'trials.json')
    pin = next(v for v in phase.values() if v['mode'] == 'fast')
    approved = load(VERIFY/'timings.json')['suitePSOn1']
    base = (root/'suitePSOn1/staging/ActiveStartupSuite.ini').read_bytes()
    require(hashlib.sha256(base).hexdigest().upper() == approved['ini_sha256'], 'Changed shader settings')
    control = next(iter(records.values()))
    sequence = gpu = shader_count = None
    known_kid = [distribution(log(root/f'suiteQueryRef{i}'/'B1', 'po3_KeywordItemDistributor'))
                 for i in (1, 2)]
    result = {}
    for mode, folder, row in zip(ORDER, folders, records.values(), strict=True):
        enabled = mode.startswith('On')
        expected = base + b'\r\n[DrsProbe]\r\nEnabled=' + (b'1' if enabled else b'0') + b'\r\n'
        require(row['dll_sha256'] == control['dll_sha256'] and
                (folder.parent/'staging/ActiveStartupSuite.ini').read_bytes() == expected,
                'Diagnostic DLL or unrelated setting changed')
        summary, listeners = trial_summary(folder, row, pin)
        text = log(folder, 'ActiveStartupSuite')
        shader_summary(text, True, summary)
        summary['drs'] = drs(text, enabled)
        segment(folder, summary, listeners)
        names = [v['plugin'] for v in listeners]
        sequence = sequence or names
        gpu = gpu or summary['gpu']
        shader_count = shader_count or summary['shader']['compiled']
        require(names == sequence and summary['gpu'] == gpu and summary['shader']['compiled'] == shader_count
                and summary['d3d_cache']['hits'] == approved['d3d_cache']['hits'], 'Workload drift')
        summary.update(bg_launch=row['bg_launch'], bg_ready=row['bg_ready'])
        current = distribution(log(folder, 'po3_KeywordItemDistributor'))
        require(current in known_kid, 'KID assignment differs from both Phase 3 controls')
        summary['kid_reference'] = known_kid.index(current) + 1
        result[mode] = summary
    return result


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('root', type=Path)
    parser.add_argument('traces', type=Path)
    args = parser.parse_args()
    rows = collect(args.root)
    print(json.dumps(dict(runs=rows, comparison=contrasts(rows), **reference(args.root, args.traces)), indent=2))
