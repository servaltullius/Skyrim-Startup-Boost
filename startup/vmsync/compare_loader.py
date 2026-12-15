"""AE 1170 startup loader diagnostic. All measurements preserve native return values."""
import argparse
import json
from pathlib import Path
import re
from datetime import datetime

from startup.oar.compare import compare, counters, log, require
from startup.suite.compare_trials import load, distribution
from startup.suite.phase3_timing import trial_summary
from startup.early import stamp


# Only the preliminary build recorded VM measurements without string hooks.
VM_ONLY_DLL = '9B96B7F2608B5761AFF7294F0733E9D76A4DF6EF7D5C44965FC6BB472C12339D'


def parse(text, thread, audit, *, vm_only=False):
    lines = re.findall(r'\] ((?:POOL_|VMSYNC_DATA1).+)', text)
    require(len(lines) == 5 and lines[0] == f'POOL_START installed={str(not vm_only).lower()} audit={str(audit).lower()}'
            and lines[3].startswith('POOL_END disable=0 ') and lines[4].startswith('VMSYNC_DATA1 '),
            'Missing loader diagnostic or teardown')
    end, = counters(lines, 'POOL_END')
    vm, = counters(lines, 'VMSYNC_DATA1')
    require(end.pop('thread') == thread and vm['armed'] == 1 and
            vm['submitted'] == vm['completedRun'] + vm['completedDtor'] > 0 and
            not any(vm[k] for k in ('pendingTasks', 'addFailed', 'nullTasks', 'syncFallback', 'timeouts',
                                    'unexpectedQuestPending')), 'Unexpected VM state or thread')
    require(0 < end['quest'] <= vm['syncQuest'] and end['clear'] == end['prepare'] > 0
            and min(end['admission'], end['span_us'], end['quest_us']) > 0, 'Empty VM measurement')
    vm.pop('pid')
    if vm_only:
        require(end['nested_us'] == end['probe_us'] == 0, 'Unexpected string work')
        for kind in ('ci', 'cs'):
            row, = counters(lines, f'POOL_LOOKUP kind={kind}')
            require(row and not any(row.values()), 'Partial string measurements')
        return dict(vm=vm, detail=end, lookups=None)
    values = {}
    for kind in ('ci', 'cs'):
        row, = counters(lines, f'POOL_LOOKUP kind={kind}')
        require(0 < row['calls'] and row['native_us'] > 0 and
                row['repeat'] + row['changed'] + row['excluded'] <= row['calls']
                and row['repeat_us'] + row['changed_us'] <= row['native_us'], 'Invalid lookup counters')
        if audit:
            require(row['repeat'] > 0 and row['repeat_us'] > 0, 'No repeated lookup')
        else:
            require(not any(row[k] for k in ('repeat', 'changed', 'excluded', 'repeat_us', 'changed_us')),
                    'Unexpected table in timing control')
        values[kind] = row
    strings = sum(v['native_us'] for v in values.values())
    repeated = sum(v['repeat_us'] for v in values.values())
    script = sum(end[k] for k in ('quest_us', 'clear_us', 'prepare_us', 'admission_us'))
    union = strings + script - end['nested_us']
    require(0 <= end['nested_us'] <= min(script, strings) and union <= end['span_us'],
            'Overlapping or invalid loader timing')
    return dict(vm=vm, detail=end, lookups=values, strings_us=strings, vm_us=script,
                nonoverlap_us=union, repeated_us=repeated, remaining_us=end['span_us']-union)


def study(root, modes):
    refs = [root/f'suiteQueryRef{i}/B1' for i in (1, 2)]
    trials = [root/f'suitePool{mode}/B1' for mode in modes]
    menus = [p for p in trials if p.parent.name.endswith('Keys2')]
    normal = refs + [p for p in trials if p not in menus]
    rows = compare(normal, menus)
    pin = next(v for v in load(Path(__file__).resolve().parents[2]/'verification/suitePhase3/trials.json').values()
               if v['mode'] == 'fast')
    known = [distribution(log(p, 'po3_KeywordItemDistributor')) for p in refs]
    ini = (refs[0].parent/'staging/ActiveStartupSuite.ini').read_bytes()
    dll = sequence = None
    out = {}
    for p in normal + menus:
        row = rows[p.parent.name+'/B1']
        summary, listeners = trial_summary(p, row, pin, menu_only=p in menus)
        names = [e['plugin'] for e in listeners]
        sequence = sequence or names
        require(names == sequence, 'Different listener order')
        if p in refs:
            require(all(row[k] == pin[k] for k in ('dll_sha256', 'ini_sha256')), 'Baseline drift')
            continue
        mode = p.parent.name.removeprefix('suitePool')
        audit = mode.startswith('Keys')
        expected = ini.replace(b'[VMSync]\nEnabled=1\n', b'[VMSync]\nEnabled=1\nAudit=1\n') if audit else ini
        vm_only = mode in ('Keys1', 'Clock')
        if not vm_only:
            dll = dll or row['dll_sha256']
        require(row['dll_sha256'] == (VM_ONLY_DLL if vm_only else dll) and (p.parent/'staging/ActiveStartupSuite.ini').read_bytes() == expected,
                'Different diagnostic suite')
        current = distribution(log(p, 'po3_KeywordItemDistributor'))
        require(current in known, 'Unexpected KID distribution')
        text = log(p, 'ActiveStartupSuite')
        require('ActiveStartupSuite v1-2-0-14' in text and 'QUERY_' not in text, 'Wrong study')
        thread, = re.findall(r'\] first call \+.*?thread (\d+),', log(p, 'LoadAccel'))
        result = parse(text, int(thread), audit, vm_only=vm_only)
        if vm_only:
            result['runtime_hashes'] = dict(re.findall(r'LOADER_PIN id=(\d+) skip=true init=0 hash=([A-F0-9]{64})', text))
            require(set(result['runtime_hashes']) == {'69201', '69175'}, 'Missing runtime fingerprints')
        else:
            require(re.findall(r'LOADER_PIN id=(\d+) skip=false status=0', text) == ['69201', '69175'],
                    'Unconfirmed engine functions')
        # Keep the bound within one run. Never add a plugin's own nested timers.
        if not vm_only:
            selected_names = ('Modex.dll', 'PGLite.dll', 'po3_KeywordItemDistributor.dll', 'OpenAnimationReplacer.dll')
            game = datetime.fromisoformat(load(p/'session.json')['game'])
            end = stamp(text, 'POOL_END disable', game).timestamp()
            selected = [item for item in listeners if item['plugin'] in selected_names]
            require(len(selected) == len(selected_names) and all(item['utc_ns']/1e9 > end for item in selected),
                    'Overlapping loader and delivery')
            seconds = {item['plugin']: round(item['observed_ms']/1000, 6) for item in selected}
            summary['listeners_s'] = seconds
            summary['menu_without_measured_work_s'] = round(row['menu'] - sum(seconds.values())
                                                           - result['nonoverlap_us']/1e6, 6)
        summary.update(loader=result, kid_reference=known.index(current)+1, listeners=len(listeners),
                       bg_launch=row['bg_launch'], bg_ready=row['bg_ready'])
        out[mode] = summary
    if 'Keys1' in out and 'Clock' in out:
        require(out['Keys1']['loader']['runtime_hashes'] == out['Clock']['loader']['runtime_hashes'],
                'Engine code changed between controls')
    return {mode: out[mode] for mode in modes}


def partition(samples, worker, stages, listeners):
    """One loader-thread sample belongs to one interval and one subsystem."""
    from bisect import bisect_right
    from collections import Counter
    from startup.stacks.critical import group

    names = ('input_sources', 'sources_refs', 'large_refs', 'refs_dispatch')
    bounds = list(stages)
    require(len(bounds) == len(names) + 1 and all(a < b for a, b in zip(bounds, bounds[1:])),
            'Bad loader boundaries')
    require(listeners and listeners[0][0] == bounds[-1], 'Gap before listener delivery')
    bins = list(names)
    for start, end, dll in listeners:
        require(end >= start and abs(start - bounds[-1]) < .00001, 'Broken delivery order')
        bins.append(dll)
        bounds.append(end)
    counts = {}
    for ts, tid, stack in samples:
        if tid != worker or not bounds[0] <= ts < bounds[-1]:
            continue
        key = bins[bisect_right(bounds, ts) - 1]
        counts.setdefault(key, Counter())[group(stack)] += 1
    return counts


def shared_cost(root, traces, name):
    from startup.suite.phase3_timing import timing, sample_rows, loader_intervals

    folder = root/name/'B3'
    info = load(traces/name/'collector.json')
    session = load(folder/'session.json')
    arrivals = load(folder/'arrival.json')
    require(session['game'] == info['stamp'] and session['game_pid'] == info['pid']
            and session['mo_pid'] == info['mo_pid'] and info['complete'], 'Wrong trace')
    listeners = timing(folder)[1]
    ticks = loader_intervals(folder, listeners)[:5]
    windows = [(r['utc_ns']/1e9, r['utc_ns']/1e9 + r['observed_ms']/1000, r['plugin']) for r in listeners]
    samples = sample_rows(traces/name, info['pid'], ticks[0], windows[-1][1])
    groups = partition(samples, arrivals['tid'], ticks, windows)
    archived = load(Path(__file__).resolve().parents[2]/'verification/suitePhase3/timings.json')[name]['cpu_profile']
    for plugin in ('Modex.dll', 'PGLite.dll'):
        require(groups[plugin].total() == archived['listeners'][plugin]['samples'], 'Listener coverage changed')
    result = {}
    for category in ('decompression', 'VFS', 'allocation'):
        hits = {k: c[category] for k, c in groups.items() if c[category]}
        result[category] = dict(total=sum(hits.values()), by_stage=hits)
    result['all'] = sum(c.total() for c in groups.values())
    return result


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('root', type=Path)
    cli.add_argument('modes', nargs='+', choices=['Clock', 'Keys1', 'Keys2', 'Clock2', 'Keys3'])
    cli.add_argument('--traces', type=Path)
    args = cli.parse_args()
    report = {'runs': study(args.root, args.modes)}
    if args.traces:
        report['cpu_samples'] = {k: shared_cost(args.root, args.traces, k)
                                 for k in ('suitePSProfileOff', 'suitePSProfileOn')}
    print(json.dumps(report, indent=2))
