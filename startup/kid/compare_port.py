"""Single-binary ABBA comparison. Earlier Phase 3 runs check content only."""
import argparse
import json
from datetime import datetime
from pathlib import Path
from statistics import mean

from startup.kid.compare_queries import measure, world_matches
from startup.oar.compare import compare, counters, log, require
from startup.suite.compare_trials import distribution, load

ORDER = ('Off1', 'On1', 'On2', 'Off2')


def paired(samples):
    fields = ('menu', 'load', 'kid_lookup', 'kid', 'listener_s', 'dispatch_s', 'other_s')
    pairs = []
    for off, on in (('Off1', 'On1'), ('Off2', 'On2')):
        pairs.append({k: round(samples[off][k] - samples[on][k], 6) for k in fields})
    averages = {mode: {k: round(mean(samples[mode + i][k] for i in '12'), 6) for k in fields}
                for mode in ('Off', 'On')}
    return dict(mean_s=averages, off_minus_on_s=pairs)


def reference_id(references, counts, index):
    for i, (known_counts, known_index) in enumerate(references, 1):
        if counts == known_counts and index == known_index:
            return i
    raise ValueError('KID distribution and index must match the same reference')


def study(root):
    folders = {k: root/('suitePort' + k)/'B1' for k in ('Audit', *ORDER)}
    if (root/'suitePortOn3').exists():
        folders['On3'] = root/'suitePortOn3/B1'
    stamps = [datetime.fromisoformat(load(path/'session.json')['mo']) for path in folders.values()]
    require(stamps == sorted(set(stamps)), 'Expected audit followed by ABBA')
    refs = [root/f'suiteQueryRef{i}/B1' for i in (1, 2)]
    rows = measure(refs, [path for key, path in folders.items() if key.startswith('On')],
                   folders['Audit'], [folders['Off1'], folders['Off2']])
    references = []
    for path in refs:
        ref = rows[path.parent.name + '/B1']
        require(world_matches(ref), 'Reference world or OAR changed')
        index, = counters(ref['modules'], 'KID_DONE')
        references.append((distribution(log(path, 'po3_KeywordItemDistributor')), index))

    # The original Phase 3 trials predate the SKSE delivery trace. Check the
    # third content reference separately and never include it in timing pairs.
    earlier = root/'suitePhase3Fast1/B1'
    previous = compare([refs[0], earlier], [])['suitePhase3Fast1/B1']
    require(world_matches(previous) and all(previous[k] == rows['suiteQueryRef1/B1'][k] for k in ('dll_sha256', 'ini_sha256'))
            and previous['kid_added'] == previous['kid_removed'] == 0, 'Different Phase 3 reference')
    index, = counters(previous['modules'], 'KID_DONE')
    references.append((distribution(log(earlier, 'po3_KeywordItemDistributor')), index))

    result = {}
    for mode, path in folders.items():
        row = rows[path.parent.name + '/B1']
        text = log(path, 'ActiveStartupSuite')
        lines = [s.split('] ')[-1] for s in text.splitlines()]
        require(lines[0] == 'ActiveStartupSuite v1-2-0-13', 'Unexpected suite version')
        init, = counters(lines, 'SUITE_INIT1')
        require(init['modules'] == (15 if mode.startswith('Off') else 16), 'Unexpected module count')
        index, = counters(row['modules'], 'KID_DONE')
        require(index['items'] > 0 and not any(index[k] for k in ('missed', 'fallback', 'disable')),
                'KID distribution accelerator changed')
        known = reference_id(references, distribution(log(path, 'po3_KeywordItemDistributor')), index)
        d3d, = counters(lines, 'D3DEND1')
        require(d3d['hits'] == d3d['compile'] + d3d['compile2'] > 0 and
                not any(d3d[k] for k in ('native', 'bypass', 'failed', 'ioErrors', 'outstanding')),
                'D3D cache not warm')
        data = {k: row.get(k) for k in ('dll_sha256', 'ini_sha256', 'bg_launch', 'bg_ready', 'cpu',
                'menu', 'load', 'kid_lookup', 'kid', 'kid_rows', 'kid_changes', 'effects',
                'effects_removed', 'effects_added', 'world_diff', 'oar_diffs', 'listeners', 'phases', 'query')}
        data.update(listener_s=round(row['kid_listener_ms']/1000, 6), index=index, kid_reference=known,
                    dispatch_s=row['intervals']['dispatch'], cache_hits=d3d['hits'])
        data['other_s'] = round(data['menu'] - data['listener_s'], 6)
        result[mode] = data
    require(len({r['cache_hits'] for r in result.values()}) == 1, 'Shader workload changed')
    failed = [name for name, row in result.items() if name != 'Audit' and not world_matches(row)]
    return dict(runs=result, comparison=paired(result), failed_world_checks=failed,
                kid_references=[path.parent.name for path in [*refs, earlier]])


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('root', type=Path)
    result = study(parser.parse_args().root)
    # Keep failed runs visible in the JSON and fail the command after reporting them.
    print(json.dumps(result, indent=2))
    if result['failed_world_checks']:
        raise SystemExit('World or OAR changed: ' + ', '.join(result['failed_world_checks']))
