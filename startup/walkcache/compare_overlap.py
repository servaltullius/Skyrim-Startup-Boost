"""Compare normalized CRDW membership and whole-record SHA-256 pairs. AE 1170 only."""
import argparse
from collections import Counter, defaultdict, namedtuple
import hashlib
import json
from pathlib import Path
import re
import struct

from startup.suite.compare_trials import load, require
from startup.oar.compare import counters

SEARCH = struct.Struct('<4Q6I2Q4I')
Request = namedtuple('Request', 'raw full parent top form root depth shape suffix special ns utc tid error match cwd')
DECODE = struct.Struct('<3Q8I32s32s')
Record = namedtuple('Record', 'utc ns hashing tid route size capacity consumed produced status flush src dst')
ROOT = ('outside', 'textures', 'meshes', 'interface', 'music', 'sound', 'scripts', 'grass', 'strings')
MATCH = ('outside', 'ambiguous', 'missing_parent', 'enumerated_query', 'pattern', 'file', 'directory', 'missing_leaf')
SHAPE = ('literal', 'all', 'pattern')
FORM = ('unknown', 'absolute_data', 'relative_data', 'absolute_other', 'relative_other')
EXT = ('other', 'esp', 'esm', 'esl', 'bsa', 'strings', 'dlstrings', 'ilstrings', 'ini', 'seq', 'pex', 'dds', 'nif', 'txt', 'swf')


def ms(ns):
    return round(ns / 1e6, 6)


def search_summary(rows):
    raw = {}
    normal = set()
    stats = defaultdict(Counter)
    changes = 0
    for x in rows:
        require(x.form and x.raw and x.cwd in range(1, 5) and (x.match == 0) == (x.root == 0), 'Bad path record')
        identity = (x.form if x.form > 2 else 1, x.full)
        repeat = x.raw in raw
        changes += raw.setdefault(x.raw, x.error) != x.error
        for category in ('all', 'cwd.'+('unknown','game','data','other','failed')[x.cwd], 'root.'+ROOT[x.root], 'tree.'+MATCH[x.match], 'shape.'+SHAPE[x.shape],
                         'form.'+FORM[x.form], 'depth.'+str(x.depth), 'suffix.'+EXT[x.suffix],
                         'error.'+str(x.error), 'special.'+str(x.special)):
            stats[category].update(calls=1, unique=int(not repeat), normalized=int(identity not in normal),
                                   ns=x.ns, repeats=int(repeat), repeat_ns=x.ns if repeat else 0)
        normal.add(identity)
    for values in stats.values():
        values['ms'] = ms(values.pop('ns'))
        values['repeat_ms'] = ms(values.pop('repeat_ns'))
    return dict(groups=dict(sorted(stats.items())), changed_status=changes,
                root_calls={k: stats['root.'+k]['calls'] for k in ROOT},
                tree_calls={k: stats['tree.'+k]['calls'] for k in MATCH},
                raw_set_sha256=hashlib.sha256(b''.join(struct.pack('<Q', k) for k in sorted(raw))).hexdigest(),
                parents=len({x.parent for x in rows if x.parent}), top_folders=len({x.top for x in rows if x.top}),
                threads=len({x.tid for x in rows}), max_count=max(Counter(x.raw for x in rows).values(), default=0))


def key(row):
    return row.size, row.src


def metrics(rows):
    return dict(calls=len(rows), unique=len({key(x) for x in rows}), input_bytes=sum(x.size for x in rows),
                output_bytes=sum(x.produced for x in rows), native_ms=ms(sum(x.ns for x in rows)),
                hash_ms=ms(sum(x.hashing for x in rows)), threads=len({x.tid for x in rows}))


def overlap(engine, modex):
    outputs = {}
    mismatches = 0
    for row in engine + modex:
        require(row.size >= row.consumed > 0 and row.capacity == row.produced > 0 and row.status == 1,
                'Unexpected decode result')
        value = (row.produced, row.dst)
        mismatches += outputs.setdefault(key(row), value) != value
    prior = {key(x) for x in engine}
    common = [x for x in modex if key(x) in prior]
    repeated, intersection, fresh = [], [], []
    seen = set()
    for x in modex:
        if key(x) in seen:
            repeated.append(x)
            if key(x) in prior:
                intersection.append(x)
        elif key(x) not in prior:
            fresh.append(x)
        seen.add(key(x))
    # Each later call contributes at most once, irrespective of earlier multiplicity.
    engine_only = {key(x): x.produced for x in engine}
    unique_bytes = sum(n + size for (n, _), size in engine_only.items())
    union_bytes = sum(n + size for (n, _), (size, _) in outputs.items())
    return dict(engine=metrics(engine), modex=metrics(modex), engine_to_modex=metrics(common),
                retain_engine_bytes=unique_bytes, retain_union_bytes=union_bytes,
                modex_repeat=metrics(repeated), both=metrics(intersection), cold=metrics(fresh),
                union_calls=len(modex)-len(fresh),
                union_ms=ms(sum(x.ns for x in modex)-sum(x.ns for x in fresh)), changed_outputs=mismatches)


def decode_summary(rows, live, loader):
    engine, modex, outside, local = [], [], [], []
    require(live['first'] < live['refs'] < live['modex'] and live['mx_start'] < live['mx_end'],
            'Inverted intervals')
    for row in rows:
        if row.route == 2:
            local.append(row)
        elif row.route == 1:
            require(row.tid == loader and live['modex'] <= row.utc < live['modex'] + live['modex_ms'] * 10000
                    and live['mx_start'] <= row.utc <= live['mx_end'] + 10000, 'Modex attribution mismatch')
            modex.append(row)
        elif row.route == 0 and row.tid == loader and live['first'] <= row.utc < live['refs']:
            engine.append(row)
        else:
            require(row.route == 0, 'Unknown probe')
            outside.append(row)
    ordered = engine + modex
    require(engine and modex and all(a.utc <= b.utc for a, b in zip(ordered, ordered[1:])),
            'Missing or unordered loader calls')
    result = overlap(engine, modex)
    sequence = hashlib.sha256()
    for x in ordered:
        sequence.update(struct.pack('<4I', x.route, x.size, x.consumed, x.produced))
        sequence.update(x.src)
        sequence.update(x.dst)
    result['ordered_pair_sha256'] = sequence.hexdigest()
    result.update(whole=overlap([x for x in engine if x.size == x.consumed],
                                [x for x in modex if x.size == x.consumed]),
                  trailing_bytes={k: dict(sorted(Counter(x.size-x.consumed for x in group if x.size != x.consumed).items()))
                                  for k, group in [('engine', engine), ('modex', modex)]},
                  internal=metrics(local), outside=metrics(outside),
                  flush=dict(Counter(x.flush for x in rows)), status=dict(Counter(x.status for x in rows)))
    return result


def parse(data, end, live):
    n = end['files'] * SEARCH.size
    require(n + end['calls'] * DECODE.size == len(data), 'Truncated or stale capture')
    paths = [Request(*x) for x in SEARCH.iter_unpack(data[:n])]
    records = [Record(*x) for x in DECODE.iter_unpack(data[n:])]
    # The suite's first add can be later than LoadAccel's first list lookup.
    require(end['begin'] < end['walked'] < end['input'] < live['first'] <= end['source'] < live['refs'],
            'Unexpected source boundaries')
    selected = [x for x in paths if end['input'] <= x.utc < live['first']]
    require(selected and all(x.tid == end['loader'] for x in selected), 'Missing expected search thread')
    searches = search_summary(selected)
    searches.update(after_first=len(paths)-len(selected),
                    last_to_first_ms=round((live['first']-max(x.utc for x in selected))/1e4, 4))
    return dict(trace_sha256=hashlib.sha256(data).hexdigest(), searches=searches,
                decode=decode_summary(records, live, end['loader']))


def study(folder, traces):
    p = folder / 'B1'
    final = load(folder/'final.json')
    require(not final['aborted'] and final['snapshot_unchanged'] and final['deployment_absent']
            and final['ini']['exact'] and not final['new_crashes'] and not final['save_drift']
            and not load(folder/'lock-after.json')['locked'] and not load(folder/'session-after.json')['running']
            and load(p/'complete.json')['ready'] and load(p/'shutdown.json')['rootbuilder_clear']
            and load(p/'quit.json')['owned'], 'Run or restoration incomplete')
    before = load(folder/'invariants-before.json')
    require(before == load(folder/'invariants-after.json') and final['snapshot_sha256'] ==
            hashlib.sha256((folder/'invariants-after.json').read_bytes()).hexdigest().upper(), 'Changed snapshot')
    world, live, timing = (load(p/name) for name in ('world.json', 'live.json', 'timing.json'))
    require(not world['world_diff'] and world['journal_open'] and world['journal_close'] and not world['messages']
            and live['kid_matches'] and live['oar_match'], 'Changed world, distribution or animations')
    suite = (p/'logs/ActiveStartupSuite.log').read_text(encoding='utf-8-sig')
    require('ActiveStartupSuite v1-2-0-15' in suite and 'callback_failed' not in suite, 'Wrong plugin or failed callback')
    lines = re.findall(r'\] ((?:OVERLAP_|WALK_STUDY|SOURCE_DONE).+)', suite)

    def single(tag):
        values = counters(lines, tag)
        require(len(values) == 1, 'Expected one '+tag)
        return values[0]

    start, end, walk, source = map(single, ('OVERLAP_START', 'OVERLAP_END', 'WALK_STUDY', 'SOURCE_DONE'))
    watches = counters(lines, 'OVERLAP_WATCH')
    require(start['path'] == start['engine'] == start['modex'] == end['saved'] == end['restored'] == 1
            and not end['disable'] and not end['failed'] and end['roots'] == 8 and end['seeks']
            and end['loader'] == load(p/'arrival.json')['tid'] and source['digest'] == 9095302068080396876
            and not source['different'] and not source['disable'], 'Incomplete study')
    require([w['id'] for w in watches] == list(range(4)), 'Missing watchers')
    require(not any(w['lost'] or w['error'] for w in watches), 'Incomplete physical observation')
    require(start['marker'] == end['mapped'] and (not start['marker'] or
            sum(watches[3]['marker'+str(i)] for i in range(3))), 'Missing control change')
    require(walk['installed'] == walk['restored'] == walk['ready'] == 1 and not walk['failed']
            and walk['opens'] == walk['ends'] == end['dirs'], 'Incomplete tree')
    result = parse((traces / f"Overlap15-{end['begin']}.bin").read_bytes(), end, live)
    deploy = load(p/'deployment.json')
    require(deploy['stock_usvfs'] and deploy['stock_rootbuilder'] and
            sorted(x['sha256'] for x in load(p/'restore.json')['deployment']) == sorted(deploy['payload'].values()),
            'Unexpected deployment')
    require(load(p/'readiness.json')['controlsReady'] and load(p/'readiness.json')['inputReady']
            and load(p/'quit.json')['command'] == 'qqq', 'Readiness or exit missing')
    result.update(snapshot_unchanged=final['snapshot_unchanged'], deployment_absent=final['deployment_absent'],
                  lock_after=load(folder/'lock-after.json')['locked'], new_crashes=len(final['new_crashes']),
                  dll=deploy['payload']['ActiveStartupSuite.dll'], ini=deploy['payload']['ActiveStartupSuite.ini'],
                  providers={k: deploy['providers'][k] for k in ('modex.dll', 'crdw.dll', 'fastdecompressskyrim.dll')},
                  game=before['hashes']['SkyrimSE.exe'], menu_s=timing['mo_to_ready_sec'], mo_game_s=timing['mo_to_game_sec'],
                  world=world, live=live, walk=walk, start=start, end=end, watches=watches,
                  source_digest=source['digest'], saves=before['saves']['count'],
                  screenshots=sum(x['files'] for x in before['screenshots'].values()),
                  snapshot=final['snapshot_sha256'], exact_ini=final['ini']['exact'],
                  caches={k: v['before']['sha256'] for k,v in final['caches'].items() if
                          v['before'] == v.get('restored', v['trial_end'])})
    require(len(result['caches']) == 2, 'Cache drift')
    return result


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('root', type=Path)
    cli.add_argument('traces', type=Path)
    cli.add_argument('runs', nargs='+')
    args = cli.parse_args()
    results = {k: study(args.root / ('suiteOverlap'+k), args.traces) for k in args.runs}
    for field in ('dll', 'ini', 'providers', 'game', 'caches', 'snapshot'):
        require(all(row[field] == next(iter(results.values()))[field] for row in results.values()), 'Different '+field)
    print(json.dumps(results, indent=2))
