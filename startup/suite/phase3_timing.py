"""Reconcile the Phase 3 menu clock, SKSE deliveries and process-scoped CPU samples."""
import argparse
from collections import Counter
from datetime import datetime
import gzip
import json
from pathlib import Path
import re

from startup.dispatch.analyze import intervals
from startup.early import stamp
from startup.oar.compare import compare, counters, log, require, validate_trial
from startup.sources.compare import load_accel, module
from startup.suite.compare_trials import load
from startup.suite.compare_phase3 import discovery, phases, pixels


def timing(folder):
    session = load(folder / 'session.json')
    game = datetime.fromisoformat(session['game'])
    rows = intervals((folder / 'logs/skse64.log').read_bytes(), load(folder / 'arrival.json'), session['game_pid'])
    fcl, cs, up, accel = (log(folder, name) for name in
                          ('FasterCellLookup', 'CommunityShaders', 'SkyrimUpscaler', 'LoadAccel'))
    by_name = {row['plugin']: row for row in rows}
    require(len(by_name) == len(rows), 'Repeated plugin names')
    for name, anchor in [('FasterCellLookup', 'Phase: kDataLoaded'), ('po3_KeywordItemDistributor', '***LOOKUP***')]:
        boundary = stamp(log(folder, name), anchor, game)
        skew_ms = by_name[name + '.dll']['utc_ns']/1e6 - boundary.timestamp()*1000
        require(abs(skew_ms) < 30, 'Dispatch log and plugin marker disagree')
    marks = [game, stamp(up, 'Calling original D3D11CreateDeviceAndSwapChain', game),
             stamp(up, 'created proxy SwapChain', game), stamp(cs, 'Calling original Init3D', game),
             stamp(fcl, 'Phase: kInputLoaded', game), stamp(accel, '] first call +', game),
             stamp(accel, 'large refs: first call +', game), stamp(fcl, 'Phase: kDataLoaded', game)]
    names = ['game_device', 'device_proxy', 'proxy_init3d', 'init3d_input', 'input_sources',
             'sources_refs', 'refs_data']
    spans = {name: (b-a).total_seconds() for name, a, b in zip(names, marks, marks[1:])}
    require(min(spans.values()) >= 0, 'Unexpected engine marker order')
    first = stamp(cs, 'BSShader::LoadShaders called on ', game)
    last = stamp(cs, 'BSShader::LoadShaders called on ', game, last=True)
    spans['shader_markers'] = (last-first).total_seconds()
    spans['dispatch'] = round(sum(r['observed_ms'] for r in rows) / 1000, 6)
    return spans, rows


def plugin_details(folder):
    # These two logs were added to the capture after the first baseline.
    if not (folder / 'logs/Modex.log').exists() and not (folder / 'logs/PGLite.log').exists():
        return None
    game = datetime.fromisoformat(load(folder / 'session.json')['game'])
    modex, pg = log(folder, 'Modex'), log(folder, 'PGLite')
    start = stamp(modex, 'GraphicManager Initialized.', game)
    end = stamp(modex, 'OK: Cached ', game)
    require(start <= end, 'Modex markers out of order')
    counts, = re.findall(r'Cached (\d+) cells from (\d+) mods. Raw records (\d+)', modex)
    pg_info, = re.findall(r'Data-load work done in (\d+) ms: offline output (\d+) ms, uses (\d+) ms, '
                          r'plan (\d+) ms, streams (\d+) ms, records (\d+) ms, light placer (\d+) ms, '
                          r'facegen paths (\d+) ms', pg)
    held, = re.findall(r'The main menu was held for (\d+) ms', pg)
    return dict(modex_ms=round((end-start).total_seconds()*1000), modex_counts=list(map(int, counts)),
                pg_hold_ms=int(held), pg_ms=dict(zip(('total', 'offline', 'uses', 'plan', 'streams', 'records',
                                                       'lights', 'facegen'), map(int, pg_info), strict=True)))


def split_delivery(rows, start, stop, closed, known):
    """Clip at FCL's own marker. Never allocate a sub-timer twice."""
    require(start < closed <= stop and len(rows) > 0, 'Invalid dispatch interval')
    names = [row['plugin'] for row in rows]
    require(len(set(names)) == len(names) and set(known) <= set(names), 'Unidentified delivery')
    bins = {}
    done = rows[0]['utc_ns']/1e9
    require(done <= start + .030, 'Missing dispatch beginning')
    for row in rows:
        name = row['plugin']
        begin = row['utc_ns']/1e9
        require(0 <= row['min_ms'] <= row['observed_ms'] <= row['max_ms'] and row['cpu_ms'] >= 0,
                'Invalid time bounds')
        require(abs(begin-done) < .00001 and row['observed_ms'] >= 0, 'Non-contiguous deliveries')
        done = begin + row['observed_ms']/1000
        elapsed = max(0, done-max(begin, start))
        attributed = known.get(name, 0)
        require(0 <= attributed <= elapsed + .030, 'Nested timer outside parent')
        bins[name] = dict(observed_ms=round(row['observed_ms'], 3), cpu_ms=round(row['cpu_ms'], 3),
                          same_read=row['same_read'],
                          min_ms=round(row['min_ms'], 3), max_ms=round(row['max_ms'], 3),
                          clipped_ms=round(elapsed*1000, 3), remaining_ms=round((elapsed-attributed)*1000, 3))
    require(done <= closed+.030, 'Menu closed before dispatch ended')
    parts = {'before_dispatch': max(0, rows[0]['utc_ns']/1e9-start), 'dispatch_to_closed': closed-done,
             'closed_to_probe': stop-closed}
    seconds = sum(row['remaining_ms'] for row in bins.values())/1000 + sum(parts.values())
    require(abs(seconds + sum(known.values()) - (stop-start)) < .0003, 'Time mismatch')
    return dict(pre_fcl=round(start-rows[0]['utc_ns']/1e9, 6), data_ready=round(stop-start, 6), remaining=round(seconds, 6), nested=known,
                outside={k: round(v, 6) for k, v in parts.items()}, listeners=bins)


def delivery(folder, row, listeners):
    game = datetime.fromisoformat(load(folder/'session.json')['game'])
    start = stamp(log(folder, 'FasterCellLookup'), 'Phase: kDataLoaded', game).timestamp()
    closed = stamp(log(folder, 'zzzz_TypeMode'), 'Loading Menu is Closed', game).timestamp()
    stop = datetime.fromisoformat(load(folder/'timing.json')['ready_at']).timestamp()
    known = {'OpenAnimationReplacer.dll': sum(row['oar_sections']),
             'po3_KeywordItemDistributor.dll': row['kid_lookup'] + row['kid'],
             'SkyPatcher.dll': row['skypatcher']}
    return split_delivery(listeners, start, stop, closed, known)


def sample_rows(path, pid, begin, end):
    # extract.session stores three columns without the optional CPU identifier.
    with gzip.open(path/'cost.tsv.gz', 'rt', encoding='utf8') as f:
        header = json.loads(next(f))
        require(header['pid'] == pid, 'Wrong sample process')
        names = [name.lower() for name in header['modules']]
        origin = datetime.fromisoformat(header['start']).timestamp()
        for line in f:
            us, tid, trace = line.split('\t')
            ts = origin + int(us)/1e6
            if begin <= ts < end:
                yield ts, int(tid), [(names[int(n)], int(x, 16))
                                     for n, x in (pair.split(':') for pair in trace.split())]


def loader_intervals(folder, listeners):
    game = datetime.fromisoformat(load(folder/'session.json')['game'])
    accel, fcl = (log(folder, name) for name in ('LoadAccel', 'FasterCellLookup'))
    begin = stamp(fcl, 'Phase: kInputLoaded', game).timestamp()
    source = stamp(accel, '] first call +', game).timestamp()
    refs = stamp(accel, 'large refs: first call +', game).timestamp()
    window = re.search(r'window \+([\d.]+) s to \+([\d.]+) s after plugin load; \d+ worldspaces', accel)
    require(window and float(window[2]) >= float(window[1]), 'Missing large refs interval')
    a, b = map(float, window.groups())
    end = stamp(fcl, 'Phase: kDataLoaded', game).timestamp()
    boundaries = [begin, source, refs, refs+(b-a), listeners[0]['utc_ns']/1e9, end]
    require(all(l < h for l, h in zip(boundaries, boundaries[1:])), 'Bad engine markers')
    return boundaries


def profile(folder, traces, listeners, engine, ids):
    from startup.stacks.critical import group
    from startup.stacks.families import FAMILIES, assign
    session = load(folder/'session.json')
    game = datetime.fromisoformat(session['game'])
    info = load(traces/'collector.json')
    require(session['game'] == info['stamp'] and session['game_pid'] == info['pid']
            and session['mo_pid'] == info['mo_pid'] and info['complete'], 'Incomplete session')
    placement, = re.findall(r'Placement1 pid=(\d+) main=(\d+) tid=(\d+)', log(folder, 'ActiveStartupSuite'))
    pid, main, worker = map(int, placement)
    require(pid == info['pid'], 'Wrong placement session')
    require(worker == load(folder/'arrival.json')['tid'] and main != worker, 'Incorrect loader')
    up = log(folder, 'SkyrimUpscaler')
    marks = [stamp(up, text, game).timestamp() for text in
             ('Calling original D3D11CreateDeviceAndSwapChain', 'created proxy SwapChain')]
    marks += loader_intervals(folder, listeners)
    finish = listeners[-1]['utc_ns']/1e9 + listeners[-1]['observed_ms']/1000
    require(datetime.fromisoformat(info['began']).timestamp() < marks[0] and
            datetime.fromisoformat(info['end']).timestamp() > finish, 'Partial recording')
    frames = list(sample_rows(traces, info['pid'], marks[0], finish))
    result = {}
    labels = ('device_proxy', 'proxy_input', 'input_sources', 'sources_refs',
              'large_refs', 'refs_dispatch', 'dispatch_fcl')
    for label, left, right in zip(labels, marks, marks[1:]):
        rows = [(t, tid, stack) for t, tid, stack in frames if left <= t < right]
        part = result[label] = dict(seconds=round(right-left, 6))
        for name, tid in (('main', main), ('loader', worker)):
            active = [(t, stack) for t, thread, stack in rows if thread == tid]
            if not active:
                continue
            groups = Counter(group(stack) for _, stack in active)
            # Inclusive frame counts, not leaf times. Do not add them.
            ancestry = [{ids.get(engine.resolve(addr)) for mod, addr in stack if mod == 'skyrimse.exe'}
                        for _, stack in active]
            calls = Counter(k for keys in ancestry for k in keys if k)
            part[name] = dict(samples=len(active), first_s=round(active[0][0]-left, 6),
                              groups=dict(groups.most_common(10)), engine_ids=dict(calls.most_common(10)))
            if name == 'loader' and label == 'sources_refs':
                families = {}
                for keys, (_, stack) in zip(ancestry, active, strict=True):
                    families.setdefault(assign(keys, FAMILIES), Counter())[group(stack)] += 1
                part['families'] = {k: dict(samples=c.total(), groups=dict(c.most_common(5)))
                                    for k, c in families.items()}
        if label == 'input_sources':
            startup = [(ts, tid) for ts, tid, stack in rows if tid not in (main, worker)
                       and any(mod == 'skyrimse.exe' and ids.get(engine.resolve(addr)) == 36798 for mod, addr in stack)]
            require(len({tid for _, tid in startup}) == 1, 'Unidentified handoff')
            part['worker_first'] = round(startup[0][0]-left, 6)
            part['worker_last'] = round(startup[-1][0]-left, 6)
    windows = {}
    for row in listeners:
        if row['observed_ms'] < 250:
            continue
        left = row['utc_ns']/1e9
        right = left + row['observed_ms']/1000
        groups = Counter(group(stack) for ts, tid, stack in frames if tid == worker and left <= ts < right)
        windows[row['plugin']] = dict(observed_ms=round(row['observed_ms'], 3),
                                     cpu_ms=round(row['cpu_ms'], 3),
                                     samples=groups.total(), groups=dict(groups.most_common(5)))
    result['listeners'] = windows
    return result


def shader_stats(text, enabled):
    lines = re.findall(r'\] (PS_STUDY .+)', text)
    expected = str(enabled).lower()
    require(len(lines) == 4 and all(line.startswith(
        f'PS_STUDY stage={key} requested={expected} installed={expected} ')
        for line, key in zip(lines, ('postpost', 'input', 'before', 'drained'))), 'Incorrect shader mode')
    startup, start, before, final = counters(lines, 'PS_STUDY')
    require(startup['queued'] == 0 and start['queued'] <= before['queued'] <= final['queued']
            and all(0 <= s['compiled'] <= s['queued'] for s in (startup, start, before, final))
            and final['compiled'] == final['queued'] and (final['queued'] > 0) == enabled
            and not any(final[k] for k in ('failed', 'sync', 'backpressure', 'waits', 'syncQi', 'replay')), 'Shader work incomplete')
    return dict(input_queued=start['queued'], compiled_before_drain=before['compiled'], **final)


def trial_summary(folder, row, pin, *, menu_only=False):
    validate_trial(row, False)
    require(not row['warnings'] and row['form_cache'], 'Suite warnings')
    text = log(folder, 'ActiveStartupSuite')
    pixels(text, 'fast', menu_only=menu_only)
    discovery(row['oar_modules'], 'fast')
    stage = load_accel(log(folder, 'LoadAccel'), menu_only)['kDataLoaded']
    source = module(text, 'fast', stage)
    require(source['digest'] == pin['source']['digest'], 'Source lists changed')
    if not menu_only:
        require(row['world_diff'] == [] and row['oar_diffs'] == {}, 'First load changed')
    spans, listeners = timing(folder)
    ticks = loader_intervals(folder, listeners)
    intervals = {key: round(b-a, 6) for key, a, b in zip(
        ('input_sources', 'sources_refs', 'large_refs', 'refs_dispatch', 'dispatch_fcl'),
        ticks[:-1], ticks[1:], strict=True)}
    summary = {k: row[k] for k in
        ('menu', 'load', 'cpu', 'game_menu', 'dll_sha256', 'ini_sha256', 'effects', 'kid_rows',
         'kid_removed', 'kid_added', 'oar_counts', 'world_diff', 'oar_diffs')}
    summary.update(phases=phases(folder, row), spans=spans, loader_s=intervals,
                   extra=plugin_details(folder), source_digest=source['digest'],
                   effects_added=row.get('effects_added'), effects_removed=row.get('effects_removed'))
    require(abs(sum(intervals.values())-summary['phases']['input_to_data']) < .00001,
            'Input interval mismatch')
    return summary, listeners


def shader_summary(text, enabled, summary):
    summary['shader'] = shader_stats(text, enabled)
    d3d, = counters(re.findall(r'\] (D3DEND1 .+)', text), 'D3DEND1')
    require(d3d['hits'] == d3d['compile'] + d3d['compile2'] > 0 and
            not any(d3d[k] for k in ('native', 'bypass', 'failed', 'ioErrors', 'outstanding')),
            'Compile cache changed')
    summary['d3d_cache'] = dict(hits=d3d['hits'], native=d3d['native'], total_us=d3d['totalUs'])


def study(root, traces, binary, library):
    from startup.stacks.families import Functions, checksum, GAME_SHA, LIB_SHA, decode, table
    require(checksum(binary) == GAME_SHA and checksum(library) == LIB_SHA, 'Unsupported game or library')
    engine = Functions(binary)
    ids = table(decode(library.read_bytes()), engine.ranges)
    refs = [root/f'suiteQueryRef{i}'/'B1' for i in (1, 2)]
    regular = [root/name/'B1' for name in ('suitePSOn1', 'suitePSOff1', 'suitePSOff2', 'suitePSOn2')]
    profiles = [root/name/'B3' for name in ('suitePSProfileOff', 'suitePSProfileOn')]
    groups = refs + regular + profiles
    recordings = compare(refs + regular, profiles)
    base = (refs[0].parent/'staging/ActiveStartupSuite.ini').read_bytes()
    phase = load(Path(__file__).resolve().parents[2]/'verification/suitePhase3/trials.json')
    pin = next(v for v in phase.values() if v['mode'] == 'fast')
    dll = order = reference = None
    result = {}
    for folder, row in zip(groups, recordings.values(), strict=True):
        name = folder.parent.name
        summary, listeners = trial_summary(folder, row, pin, menu_only=folder in profiles)
        result[name] = summary
        sequence = [e['plugin'] for e in listeners]
        order = order or sequence
        require(sequence == order, 'Delivery order changed')
        if folder in refs:
            require(all(row[k] == pin[k] for k in ('dll_sha256', 'ini_sha256')), 'Different reference build')
            summary['delivery'] = delivery(folder, row, listeners)
            continue
        enabled = 'On' in name
        expected = base + b'\r\n[ShaderProbe]\r\nEnabled=' + (b'1' if enabled else b'0') + b'\r\n'
        dll = dll or row['dll_sha256']
        require(row['dll_sha256'] == dll and (folder.parent/'staging/ActiveStartupSuite.ini').read_bytes()
                == expected, 'Changed diagnostic build or settings')
        shader_summary(log(folder, 'ActiveStartupSuite'), enabled, summary)
        if enabled:
            reference = reference or summary['shader']['compiled']
            require(reference == summary['shader']['compiled'], 'Different shader counts')
        if folder in profiles:
            summary['cpu_profile'] = profile(folder, traces/name, listeners, engine, ids)
    return result


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for arg in ('root', 'traces', 'binary', 'library'):
        parser.add_argument(arg, type=Path)
    print(json.dumps(study(**vars(parser.parse_args())), indent=2))
