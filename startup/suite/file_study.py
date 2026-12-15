"""Replay private game file timings and stock MO2 observations. Times include downstream work."""
from bisect import bisect_right
from collections import Counter, defaultdict
from datetime import datetime
import argparse
import hashlib
import json
from pathlib import Path
import re
import struct

from startup.suite.compare_drs import VERIFY, launcher
from startup.suite.compare_trials import distribution
from startup.suite.phase3_timing import (compare, load, loader_intervals, log, require, shader_summary,
                                         stamp, trial_summary)

IMAGES = ('SkyrimSE.exe', 'CRDW.dll', 'LoadAccel.dll', 'FasterCellLookup.dll', 'CommunityShaders.dll',
          'PGLite.dll', 'Modex.dll', 'po3_KeywordItemDistributor.dll', 'po3_PhotoMode.dll',
          'skee64.dll', 'EngineFixes.dll', 'wheeler.dll', 'unknown')
APIS = [name + suffix for suffix in 'AW' for name in
        ('CreateFile', 'GetFileAttributes', 'GetFileAttributesEx', 'FindFirstFile', 'FindFirstFileEx',
         'FindNextFile')] + ['fopen_s', '_wfopen_s', 'fopen']
EVENT = struct.Struct('<4Q6I')
TICKS = 10_000_000


def wall(ts):
    return round(ts*TICKS) + 11644473600*TICKS


def category(code):
    if code == 1:
        return 'wildcard'
    # Only publish known file classes.
    ext = code.to_bytes(4, 'big').lstrip(b'\0').decode('ascii', errors='replace')
    return ext if ext in 'esp esl esm bsa ini txt pex dll hkx nif dds wav fuz xwm lip xml swf'.split() else 'other'


def classify(api, error):
    if not error:
        return 'ok'
    if api in (5, 11) and error == 18:
        return 'end'
    if error == 2 or api < 12 and error == 3:
        return 'missing'
    return 'other_error'


def analyze(data, count, windows, masks, capture=None):
    require(len(data) == count*EVENT.size, 'Wrong trace length')
    groups = {label: defaultdict(Counter) for _, _, _, label in windows}
    seen = defaultdict(dict)
    last = {}
    for start, finish, path, options, tid, image, site, api, kind, error in EVENT.iter_unpack(data):
        if capture:
            require(capture[0] <= start <= finish <= capture[1], 'Call outside capture')
        require(start <= finish and last.get(tid, 0) <= start, 'Nested calls or invalid timestamps')
        last[tid] = finish
        require(image < len(IMAGES) and api < len(APIS), 'Invalid file event')
        name = IMAGES[image]
        require(name == 'unknown' or masks.get(name, 0) & (1 << api), 'Call from unobserved import')
        for thread, left, right, label in windows:
            if tid != thread or finish <= left or start >= right:
                continue
            duration = min(finish, right) - max(start, left)
            key = (name, APIS[api], category(kind), classify(api, error))
            row = groups[label][key]
            row['calls'] += 1
            row['ticks'] += duration
            if path and api not in (5, 11):
                # Same request signature does not imply same output or interchangeable handles.
                request = (image, api, path, options)
                if request in seen[label]:
                    if seen[label][request] == error:
                        row['repeat'] += 1
                        row['repeat_ticks'] += duration
                    else:
                        row['changed'] += 1
                seen[label][request] = error
            row['clipped'] += int(start < left or finish > right)
    report = {}
    for _, left, right, label in windows:
        totals = Counter()
        rows = []
        for (module, api, suffix, status), c in groups[label].items():
            totals.update(c)
            rows.append(dict(module=module, api=api, suffix=suffix, status=status, **convert(c)))
        require(totals['ticks'] <= right-left, 'Impossible single-thread timing')
        report[label] = dict(span_s=round((right-left)/TICKS, 6), **convert(totals),
                             groups=sorted(rows, key=lambda r: -r['ms']))
    return report


def convert(c):
    return dict(calls=c['calls'], ms=c['ticks']/10000, repeat=c['repeat'],
                repeat_ms=c['repeat_ticks']/10000, changed=c['changed'], clipped=c['clipped'])


def tree(folder, session):
    info = load(folder/'tree.json')
    events = info['events']
    require(info['mo_pid'] == session['mo_pid'] and events and
            events[-1]['name'].lower() == 'skyrimse' and events[-1]['value'] == session['game_pid'],
            'Different MO2 log')
    mo = datetime.fromisoformat(session['mo'])
    game = datetime.fromisoformat(session['game'])
    steps = launcher(log(folder, 'mo_interface'), mo, game)
    events = [dict(tree=e['name'], bytes=e['value'], observed_s=round(e['observed_ns']/1e9-mo.timestamp(), 4))
              for e in events if 'instance_' in e['name']]
    require(events and all(0 <= e['observed_s'] <= (game-mo).total_seconds()+1 for e in events),
            'No usable mapping observations')
    return dict(phases_s=steps, growth=events)


def concentration(data, loader, start, source, dispatch, listeners):
    """Bound short-lived miss reuse and attribute inclusive API time to SKSE deliveries."""
    starts = [wall(item['utc_ns']/1e9) for item in listeners]
    ends = [s + round(item['observed_ms']*10000) for s, item in zip(starts, listeners)]
    targets = defaultdict(Counter)
    paths = defaultdict(Counter)
    previous = {}
    inside = defaultdict(Counter)
    for a, b, path, flags, tid, image, site, api, ext, error in EVENT.iter_unpack(data):
        if tid != loader or a < start:
            continue
        if a >= dispatch:
            i = bisect_right(starts, a) - 1
            if i >= 0 and b <= ends[i]:
                key = listeners[i]['plugin']
                inside[key]['calls'] += 1
                inside[key]['ticks'] += b-a
        if image != 0 or not path or api not in (2, 3):
            continue
        phase = 'input' if a < source else 'engine' if a < dispatch else 'dispatch'
        key = (phase, api, site)
        request = (key, path, flags)
        prior = previous.get(request)
        previous[request] = (error, b)
        if classify(api, error) != 'missing':
            continue
        c = targets[key]
        c['calls'] += 1
        c['ticks'] += b-a
        paths[key][path] += 1
        if prior and error == prior[0]:
            c['repeat'] += 1
            c['repeat_ticks'] += b-a
            for ms in (1, 10, 100, 1000):
                if a-prior[1] <= ms*10000:
                    c[ms] += b-a
    top = sorted(targets, key=lambda k: -targets[k]['ticks'])[:8]
    return dict(missing_sites=[dict(stage=k[0], api=APIS[k[1]], site=hex(k[2]), unique=len(paths[k]),
                                    max_count=max(paths[k].values()), **convert(targets[k]),
                                    within_ms={str(ms): targets[k][ms]/10000 for ms in (1, 10, 100, 1000)})
                               for k in top],
                listener_calls={name: dict(calls=c['calls'], ms=c['ticks']/10000)
                                for name, c in sorted(inside.items(), key=lambda item: -item[1]['ticks'])
                                if c['ticks'] >= 100000})


def missing_imports(text):
    """CommonLib logs each optional import lookup miss, before its module's mask."""
    pending = []
    found = []
    misses = 0
    for line in text.splitlines():
        if re.search(r'\[(?:W|E|C)\]', line):
            match = re.fullmatch(r'\[[\d:.]+\] \[\d+\] \[W\] Failed to find ([\w.-]+) \((\w+)\)', line)
            require(match, 'Unexpected suite diagnostic')
            pending.append(match.groups())
        mask = re.search(r'FILE_IMPORT image=(\S+) mask=(\d+) skipped=(\d+)$', line)
        if mask:
            found.append(mask[1])
            require(int(mask[3]) == 0, 'Changed or unavailable import slot')
            expected = [('KERNEL32.dll' if i < 12 else 'api-ms-win-crt-stdio-l1-1-0.dll', name)
                        for i, name in enumerate(APIS) if not int(mask[2]) & (1 << i)]
            require(pending == expected, 'Import warnings do not match mask')
            misses += len(pending)
            pending.clear()
    require(not pending and found == list(IMAGES[:-1]), 'Incomplete module inventory')
    return misses


def crdw_window(data, main, suite_start, begin, device):
    # Only successful opens and directory advances from CRDW on the main thread.
    start, last, ticks, opens, advances = None, 0, 0, 0, 0
    for a, b, _, _, tid, image, _, api, _, error in EVENT.iter_unpack(data):
        if tid != main or image != 1 or api not in (3, 5) or a >= device or (api == 3 and error):
            continue
        if start is None:
            start = a
        last = b
        ticks += b-a
        opens += int(api == 3)
        advances += int(api == 5)
    require(start is not None and suite_start < begin <= start <= last <= device, 'Incomplete CRDW traversal')
    return dict(init_to_first_s=round((start-suite_start)/TICKS, 6), postpost_to_first_s=round((start-begin)/TICKS, 6),
                first_to_last_s=round((last-start)/TICKS, 6), calls_ms=ticks/10000, opens=opens, advances=advances)


def profile(folder, traces, listeners):
    session = load(folder/'session.json')
    suite = log(folder, 'ActiveStartupSuite')
    marker, = re.findall(r'FILE_DONE pid=(\d+) begin=(\d+) end=(\d+) count=(\d+) slots=(\d+) failed=(\d+) saved=(\d+)', suite)
    pid, begin, end, count, slots, failed, saved = map(int, marker)
    imports = re.findall(r'FILE_IMPORT image=(\S+) mask=(\d+) skipped=(\d+)', suite)
    masks = {name: int(mask) for name, mask, _ in imports}
    require(pid == session['game_pid'] and saved == 1 and count and not failed and
            sum(m.bit_count() for m in masks.values()) == slots and masks.get('SkyrimSE.exe') and
            masks.get('CRDW.dll'), 'Incomplete file study')
    owner, = re.findall(r'Placement1 pid=(\d+) main=(\d+) tid=(\d+)', suite)
    game = datetime.fromisoformat(session['game'])
    device = wall(stamp(log(folder, 'SkyrimUpscaler'), 'Calling original D3D11CreateDeviceAndSwapChain', game).timestamp())
    process, main, loader = map(int, owner)
    ticks = [wall(t) for t in loader_intervals(folder, listeners)]
    require(process == pid and loader == load(folder/'arrival.json')['tid'] and main != loader and
            begin < device - 3*TICKS < device < ticks[0] < ticks[4] < end, 'Invalid time coverage')
    windows = [(main, begin, device-3*TICKS, 'early'),
               (main, device-3*TICKS, device, 'before_device'),
               (main, device, ticks[0], 'device_to_input'),
               (loader, ticks[0], ticks[1], 'input_sources'),
               (loader, ticks[1], ticks[2], 'sources_refs'),
               (loader, ticks[2], ticks[4], 'refs_dispatch'),
               (loader, ticks[4], end, 'dispatch_menu')]
    data = (traces/f'{pid}.bin').read_bytes()
    suite_start = wall(stamp(suite, 'SUITE_INIT1 disabled=0', game).timestamp())
    return dict(trace_sha256=hashlib.sha256(data).hexdigest(), crdw=crdw_window(data, main, suite_start, begin, device),
                imports={n: [a for i, a in enumerate(APIS) if m & (1 << i)] for n, m in masks.items()},
                skipped={n: int(s) for n, _, s in imports if int(s)}, count=count,
                windows=analyze(data, count, windows, masks, (begin, end)), mo2=tree(folder, session),
                **concentration(data, loader, ticks[0], ticks[1], ticks[4], listeners))


def study(root, traces, names):
    folders = [root/name/'B1' for name in names]
    records = compare(folders, [])
    pin = next(v for v in load(VERIFY/'trials.json').values() if v['mode'] == 'fast')
    approved = load(VERIFY/'timings.json')['suitePSOff1']
    references = [distribution(log(root/f'suiteQueryRef{i}'/'B1', 'po3_KeywordItemDistributor')) for i in (1, 2)]
    result = {}
    dll = order = None
    for folder, row in zip(folders, records.values(), strict=True):
        dll = dll or row['dll_sha256']
        require(row['dll_sha256'] == dll and row['ini_sha256'] == approved['ini_sha256'], 'Different diagnostic setup')
        misses = missing_imports(log(folder, 'ActiveStartupSuite'))
        require(misses == row['warnings'], 'Unaccounted suite warnings')
        summary, listeners = trial_summary(folder, dict(row, warnings=row['warnings'] - misses), pin)
        summary['absent_imports'] = misses
        shader_summary(log(folder, 'ActiveStartupSuite'), False, summary)
        sequence = [r['plugin'] for r in listeners]
        order = order or sequence
        require(sequence == order and summary['d3d_cache']['hits'] == approved['d3d_cache']['hits'], 'Workload drift')
        current = distribution(log(folder, 'po3_KeywordItemDistributor'))
        require(current in references, 'KID distribution differs from both controls')
        summary['kid_reference'] = references.index(current) + 1
        summary['files'] = profile(folder, traces, listeners)
        summary['listeners_ms'] = {r['plugin']: round(r['observed_ms'], 3)
                                   for r in listeners if r['observed_ms'] >= 200}
        result[folder.parent.name] = summary
    return result


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('root', type=Path)
    parser.add_argument('traces', type=Path)
    parser.add_argument('runs', nargs='+')
    args = parser.parse_args()
    print(json.dumps(study(args.root, args.traces, args.runs), indent=2))
