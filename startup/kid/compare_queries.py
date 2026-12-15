"""KID query trials on the Phase 3 suite, with externally timed SKSE deliveries."""
import argparse
import json
from pathlib import Path
import re

from startup.suite.phase3_timing import plugin_details, timing
from startup.oar.compare import compare, counters, log, require, validate_trial
from startup.oar.compare_beta import attributes
from startup.sources.compare import load_accel, module
from startup.suite.compare_phase3 import discovery, phases, pixels
from startup.suite.compare_trials import distribution, load


def queries(text, mode):
    lines = re.findall(r'\] (QUERY_[^\n]+)', text)
    if mode == 'control':
        require(not lines, 'Query module in reference')
        return None
    audit = mode == 'audit'
    require(mode in ('audit', 'fast') and len(lines) == 3 and lines[0] == 'QUERY_START installed=true'
            and lines[-1] == 'QUERY_END disable=0'
            and lines[1].startswith(f'QUERY_RESULT audit={str(audit).lower()} failed=false '),
            'Incomplete KID query trial')
    m, = counters(lines, 'QUERY_RESULT')
    require(0 < m['checks'] <= m['queries'] and 0 < m['candidates'] < m['total']
            and m['different'] == 0 and (m['checks'] == m['queries']) == audit
            and 0 <= m['verified'] <= m['hits'] <= m['visits'] and m['roots'] > 0
            and min(m['lookup_us'], m['reference_us'], m['deps_us']) > 0, 'Invalid KID counters')
    if audit:
        require(m['verified'] == m['hits'], 'Incomplete dependency audit')
    else:
        require(0 < m['verified'] < m['hits'], 'No verified dependency skips')
    return m


def measure(control, fast, audit, disabled=()):
    require(control and fast, 'Missing speed comparison')
    folders = control + fast + list(disabled)
    runs = compare(folders, [audit])
    ref = next(iter(runs.values()))
    phase3 = load(Path(__file__).resolve().parents[2] / 'verification/suitePhase3/trials.json')
    pin = next(r for r in phase3.values() if r['mode'] == 'fast')
    require(all(ref[k] == pin[k] for k in ('dll_sha256', 'ini_sha256')), 'Incorrect Phase 3 reference')
    default = (control[0].parent / 'staging/ActiveStartupSuite.ini').read_bytes()
    baseline = distribution(log(control[0], 'po3_KeywordItemDistributor'))
    dll = None
    order = None
    for folder, row in zip(folders + [audit], runs.values(), strict=True):
        mode = row['mode'] = 'control' if folder in control else 'audit' if folder == audit else 'fast'
        if folder in disabled:
            mode = row['mode'] = 'disabled'
        text = log(folder, 'ActiveStartupSuite')
        ini = default
        if mode != 'control':
            ini += b'\r\n[KidQueries]\r\nEnabled=1\r\nAudit=' + (b'1' if mode == 'audit' else b'0') + b'\r\n'
            if mode == 'disabled':
                ini = ini.replace(b'[KidQueries]\r\nEnabled=1', b'[KidQueries]\r\nEnabled=0')
            dll = dll or row['dll_sha256']
        require((folder.parent / 'staging/ActiveStartupSuite.ini').read_bytes() == ini and
                row['dll_sha256'] == (ref['dll_sha256'] if mode == 'control' else dll), 'Build drift')
        require(not row['warnings'] and row['form_cache'], 'Suite status changed')
        row['query'] = queries(text, 'control' if mode == 'disabled' else mode)
        row['phases'] = phases(folder, row)
        row['plugin_details'] = plugin_details(folder)
        row['intervals'], listeners = timing(folder)
        names = [r['plugin'] for r in listeners]
        order = order or names
        require(names == order, 'Listener order changed')
        row['listeners'] = len(listeners)
        row['kid_listener_ms'], = (s['observed_ms'] for s in listeners
                                   if s['plugin'] == 'po3_KeywordItemDistributor.dll')
        row['top'] = [{k: v for k, v in listener.items() if k != 'utc_ns'}
                      for listener in sorted(listeners, key=lambda x: -x['observed_ms'])[:15]]
        validate_trial(row, False)
        attributes(row['oar_modules'], 'fast')
        discovery(row['oar_modules'], 'fast')
        pixels(text, 'fast', menu_only=mode == 'audit')
        accel = load_accel(log(folder, 'LoadAccel'), mode == 'audit')
        stage = accel['kDataLoaded']
        source = module(text, 'fast', stage)
        row['engine'] = dict(lists=stage['seconds'], refs=stage['ref_engine'], checks=stage['ref_checks'],
                             digest=source['digest'], rows=stage['rows'])
        require(row['engine']['digest'] == ref['engine']['digest'] and stage['rows'] == ref['engine']['rows'],
                'Source lists changed')
        require(row['oar_default_duplicates'] == ref['oar_default_duplicates'], 'Duplicates changed')
        for key in ('warnings', 'errors'):
            require(row['oar_digests'][key] == ref['oar_digests'][key], 'OAR diagnostics changed')
        for a, b in zip(counters(ref['oar_modules'], 'OAR_INPUT'), counters(row['oar_modules'], 'OAR_INPUT'), strict=True):
            require(all(a[k] == b[k] for k in ('base', 'requests', 'members', 'verified')), 'OAR content changed')
        kid = distribution(log(folder, 'po3_KeywordItemDistributor'))
        changes = list((baseline-kid).elements()) + list((kid-baseline).elements())
        row['kid_changes'] = changes
        require(len(changes) in (0, 2) and kid.total() == baseline.total()
                and len({name for name, _, _ in changes}) <= 1 and all(
                    name.startswith('HighHeel [') and value in (499, 503) and total == 24607
                    for name, value, total in changes), 'Unexpected distribution drift')
    checked = next(r['query'] for r in runs.values() if r['mode'] == 'audit')
    for row in runs.values():
        if row['mode'] == 'fast':
            require(all(row['query'][field] == checked[field] for field in
                        ('queries', 'total', 'candidates', 'roots')), 'KID query population changed')
    return runs


def world_matches(row):
    return row['world_diff'] == [] and row['oar_diffs'] == {}


def collect(control, fast, audit, disabled=()):
    runs = measure(control, fast, audit, disabled)
    for row in runs.values():
        if row['mode'] != 'audit':
            require(world_matches(row), 'World or OAR changed')
    return runs


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--control', type=Path, nargs='+', required=True)
    parser.add_argument('--fast', type=Path, nargs='+', required=True)
    parser.add_argument('--audit', type=Path, required=True)
    parser.add_argument('--disabled', type=Path, nargs='*', default=[])
    args = parser.parse_args()
    print(json.dumps(collect(args.control, args.fast, args.audit, args.disabled), indent=2))
