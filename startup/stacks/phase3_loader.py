"""Compare loader stacks between the first source-list and first large-reference calls."""
import argparse
from collections import Counter, defaultdict
from datetime import datetime
import json
from pathlib import Path
import re

from startup.oar.compare import counters
from startup.sources.compare import load_accel
from startup.stacks.critical import frames, group
from startup.stacks.families import Functions, checksum, decode, table, GAME, GAME_SHA, LIB_SHA
from startup.suite.compare_trials import load, log, require
from startup.suite.phase3_timing import sample_rows
from startup.early import stamp


VERIFY = Path(__file__).resolve().parents[2] / 'verification'
LOOKUPS = {69201: 'insensitive', 69175: 'exact'}
FSS = 'fastersaveandstartuploading.dll'


def branch(ids):
    # A truncated stack can retain the child but lose its parent.
    if 13690 in ids:
        return '13690'
    return '13763_other' if 13763 in ids else 'other'


def roles(ids):
    """Inclusive labels. The first applicable role owns the exclusive sample."""
    for key, role in LOOKUPS.items():
        if key in ids:
            yield role
    if 14711 in ids:
        yield 'vm_task'
    if 104183 in ids:
        yield 'clear_bound'
    if 14350 in ids:
        yield '14350'


def pool_callers(rows):
    # Use the immediate caller, not the nearest preceding engine address.
    callers = {}
    for _, _, stack in rows:
        for (_, key, _), (module, _, addr) in zip(stack, stack[1:]):
            if key in LOOKUPS and module == GAME:
                require(callers.setdefault(addr, key) == key, 'Ambiguous lookup caller')
    return callers


def summarize(rows, callers, duration):
    split = defaultdict(Counter)
    inclusive, targets, string_targets = Counter(), Counter(), Counter()
    vm, callers_14350 = Counter(), Counter()
    overlap = partial = 0
    quartiles = [Counter() for _ in range(4)]
    for offset, loader, stack in rows:
        require(0 <= offset < duration and stack, 'Sample outside window')
        ids = [k for module, k, _ in stack if module == GAME]
        if not loader:
            if 14711 in ids:
                vm['other_threads'] += 1
            continue
        path = branch(ids)
        labels = list(roles(ids))
        owner = group([(m, addr) for m, _, addr in stack])
        # The personal build can redirect a lookup into FSS. Keep that proxy
        # cost separate from native calls and from other uses of the same DLL.
        forwarded = next((callers[addr] for (m, _, _), (parent, _, addr) in zip(stack, stack[1:])
                          if m == FSS and parent == GAME and addr in callers), None)
        if forwarded and LOOKUPS.keys().isdisjoint(ids):
            labels.insert(0, 'redirected_' + LOOKUPS[forwarded])
        category = labels[0] if labels else owner
        split[path][category] += 1
        inclusive.update(labels)
        quartiles[min(3, int(4*offset/duration))][category] += 1
        lookup = any(label in ('insensitive', 'exact', 'redirected_insensitive', 'redirected_exact')
                     for label in labels)
        if 14711 in ids:
            vm['loader'] += 1
            vm['quest'] += int(24971 in ids)
            overlap += int(lookup)
        if 13690 in ids:
            partial += int(13763 not in ids)
            i = ids.index(13690)
            child = str(ids[i-1]) if i and ids[i-1] else 'unknown'
            targets[child] += 1
            if lookup:
                string_targets[child] += 1
        if 14350 in ids:
            index = ids.index(14350)
            parent = ids[index+1] if index+1 < len(ids) else None
            callers_14350[str(parent or 'unknown')] += 1
    totals = sum(split.values(), Counter())
    require(totals and sum(q.total() for q in quartiles) == totals.total() and
            targets.total() == split['13690'].total(), 'Loader accounting mismatch')
    return dict(seconds=round(duration, 6), samples=totals.total(),
                paths={k: dict(samples=v.total(), exclusive=dict(v.most_common())) for k, v in split.items()},
                inclusive=dict(inclusive), vm=dict(vm), vm_lookup_overlap=overlap,
                callers_14350=dict(callers_14350), missing_parent=partial,
                targets_13690=dict(targets.most_common()), lookup_targets=dict(string_targets.most_common()),
                quarters=[dict(q.most_common()) for q in quartiles])


def window(folder, personal):
    session = load(folder/'session.json')
    game = datetime.fromisoformat(session['game'])
    accel = (folder/'LoadAccel.log').read_text(encoding='utf-8-sig') if personal else log(folder, 'LoadAccel')
    stage = load_accel(accel, '] SUMMARY at kPostLoadGame:' not in accel)['kDataLoaded']
    source_tid, = re.findall(r'\] first call \+[^\n]+?thread (\d+),', accel)
    first, refs = [stamp(accel, mark, game).timestamp() for mark in
                   ('] first call +', 'large refs: first call +')]
    require(game.timestamp() < first < refs, 'Inverted source window')
    inputs = load(VERIFY/'overlapcheck/records.json')['profile_inputs']
    if personal:
        identity = {k: session[k] for k in inputs}
    else:
        hashes = load(folder.parent/'invariants-before.json')['hashes']
        identity = {k: hashes[k+'.txt'] for k in inputs}
    require(identity == inputs, 'Profile inputs changed')
    counts = {key: stage[key] for key in ('total', 'rows', 'calls', 'own', 'found', 'appended',
                                         'refs', 'walks_skipped')}
    return first, refs, counts, stage, int(source_tid)


def capture(folder, trace, engine, keys, personal):
    begin, end, counts, stage, source_tid = window(folder, personal)
    session = load(folder/'session.json')
    info = load(trace/'collector.json')
    require(info['pid'] == session['game_pid'] and info['mo_pid'] == session['mo_pid']
            and info['stamp'] == session['game'] and info['complete']
            and datetime.fromisoformat(info['began']).timestamp() < begin < end <
            datetime.fromisoformat(info['end']).timestamp(), 'Recording mismatch')
    arrival = load(folder/'arrival.json')
    loader = arrival['tid']
    require(loader == source_tid and arrival['pid'] == info['pid'] and arrival['closed'],
            'Wrong loader process')
    source = frames(trace, 'game', info['pid'], begin, end) if personal else sample_rows(
        trace, info['pid'], begin, end)
    rows = [(ts-begin, tid == loader,
             [(m, keys.get(engine.resolve(addr)) if m == GAME else None, addr) for m, addr in stack])
            for ts, tid, stack in source]
    return rows, end-begin, counts, stage, info

def device_window(folder, personal, start):
    upscaler = ((folder if personal else folder/'logs')/'SkyrimUpscaler.log').read_text(encoding='utf-8-sig')
    game = datetime.fromisoformat(start)
    trigger = 'Calling original D3D11CreateDeviceAndSwapChain'
    tid, = re.findall(r'\[\s*(\d+)\s*\] \[I\] ' + trigger, upscaler)
    size, = re.findall(r'created proxy SwapChain : (\d+ x \d+)', upscaler)
    begin, end = [stamp(upscaler, mark, game).timestamp() for mark in (trigger, 'created proxy SwapChain')]
    require(game.timestamp() < begin < end, 'Invalid device interval')
    data = dict(seconds=round(end-begin, 6), resolution=size)
    if personal:
        text = (folder/'AsyncShaderStartup.log').read_text(encoding='utf-8-sig')
        row, = re.findall(r'NvapiDrsPool\] SUMMARY at kDataLoaded:.+?loads (\d+) \(hits (\d+), real (\d+) '
                          r'in ([\d.]+) s\).+?mutations (\d+).+?openRefs (\d+)', text)
        loads, hits, real, seconds, mutations, refs = row
        require(int(loads) == int(hits) + int(real), 'DRS accounting mismatch')
        data['drs_at_data'] = dict(loads=int(loads), hits=int(hits), real=int(real),
                                   seconds=float(seconds), mutations=int(mutations), open_refs=int(refs))
    return data, begin, end, int(tid)


def device(folder, trace, personal, info):
    """Earlier non-overlapping device creation interval in the same process."""
    data, begin, end, main = device_window(folder, personal, info['stamp'])
    require(datetime.fromisoformat(info['began']).timestamp() < begin < end <
            datetime.fromisoformat(info['end']).timestamp(), 'Incomplete device samples')
    source = frames(trace, 'game', info['pid'], begin, end) if personal else sample_rows(
        trace, info['pid'], begin, end)
    samples = 0
    callers = Counter()
    for _, thread, stack in source:
        if thread != main:
            continue
        samples += 1
        if group(stack) == 'nvapi64_impl.dll':
            # Record one outer module per sample even when several clients appear.
            last = max(i for i, (m, _) in enumerate(stack) if m == 'nvapi64_impl.dll')
            callers[stack[last+1][0] if last+1 < len(stack) else 'unknown'] += 1
    require(samples > 0, 'No device samples')
    data.update(samples=samples, nvapi=callers.total(), callers=dict(callers.most_common()))
    return data


def analyze(root, traces, binary, library):
    require(checksum(binary) == GAME_SHA and checksum(library) == LIB_SHA, 'Unsupported game or library')
    engine = Functions(binary)
    keys = table(decode(library.read_bytes()), engine.ranges)
    baseline = load(VERIFY/'suitePhase3/timings.json')
    prior = root/'catalogPartsTrial'
    result = {'profiles': {}, 'unprofiled_s': {}, 'unprofiled_device': {}}
    callers = None
    for name in ('suitePSProfileOff', 'suitePSProfileOn', 'B6', 'B7'):
        personal = name in ('B6', 'B7')
        folder = prior/name if personal else root/name/'B3'
        trace = folder if personal else traces/name
        rows, duration, counts, stage, info = capture(folder, trace, engine, keys, personal)
        require(result.setdefault('load_counts', counts) == counts, 'Different source operations')
        if not personal:
            observed = pool_callers([row for row in rows if row[1]])
            callers = observed if callers is None else callers
            require(callers == observed and set(callers.values()) == set(LOOKUPS), 'Inconsistent callers')
        else:
            text = (folder/'FasterSaveAndStartupLoading.log').read_text(encoding='utf-8-sig')
            match, = re.findall(r'BSStringPoolFast\] installed: CI \+0x([\dA-F]+), CS \+0x([\dA-F]+)', text)
            require([keys.get(int(s, 16)) for s in match] == list(LOOKUPS), 'Unverified pool functions')
        data = summarize(rows, callers, duration)
        data.update(ref_appends=stage['ref_appends'], ref_digest=stage['ref_digest'],
                    device=device(folder, trace, personal, info))
        if not personal:
            vm, = counters(re.findall(r'\] (VMSYNC_DATA1 .+)', log(folder, 'ActiveStartupSuite')), 'VMSYNC_DATA1')
            require(vm['pid'] == info['pid'] and vm['armed'] == 1 and
                    vm['submitted'] == vm['completedRun'] > 0 and vm['syncQuest'] > 0 and
                    not any(vm[k] for k in ('syncFallback', 'pendingTasks', 'timeouts', 'unexpectedQuestPending')),
                    'Incomplete VM synchronization')
            data['vm_at_data'] = {k: vm[k] for k in ('submitted', 'completedRun', 'syncQuest', 'waits')}
            ref = baseline[name]['cpu_profile']['device_proxy']
            require(data['device']['seconds'] == ref['seconds'] and
                    data['device']['samples'] == ref['main']['samples'] and
                    data['device']['nvapi'] == ref['main']['groups']['nvapi64_impl.dll'], 'Device mismatch')
            pin = baseline[name]['cpu_profile']['sources_refs']
            require(data['samples'] == pin['loader']['samples'] and data['seconds'] == pin['seconds']
                    and data['paths']['13690']['samples'] == pin['families']['13690']['samples']
                    and data['paths']['13763_other']['samples'] == pin['families']['13763']['samples'],
                    'Phase 3 sample mismatch')
        result['profiles'][name] = data
    for name in ('suiteQueryRef1', 'suiteQueryRef2', 'B3', 'B4', 'B5'):
        personal = name.startswith('B')
        path = prior/name if personal else root/name/'B1'
        first, refs, counts, _, _ = window(path, personal)
        require(counts == result['load_counts'], 'Unprofiled counts differ')
        seconds = round(refs-first, 6)
        earlier, _, stopped, _ = device_window(path, personal, load(path/'session.json')['game'])
        require(stopped < first, 'Overlapping clocks')
        result['unprofiled_device'][name] = earlier
        if not personal:
            require(earlier['seconds'] == baseline[name]['spans']['device_proxy'], 'Control device mismatch')
            require(seconds == baseline[name]['loader_s']['sources_refs'], 'Control duration changed')
        result['unprofiled_s'][name] = seconds
    return result


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for arg in ('root', 'traces', 'binary', 'library'):
        parser.add_argument(arg, type=Path)
    print(json.dumps(analyze(**vars(parser.parse_args())), indent=2))
