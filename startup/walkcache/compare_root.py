"""Verify audit, A1/B1, B2/A2 runs and report paired differences in seconds (on minus off)."""
import argparse
from datetime import datetime
from hashlib import sha256
import json
from pathlib import Path
from statistics import mean

from startup.suite.compare_trials import load, log, require
from startup.profile_start import event
from startup.walkcache.capture_root import replay

MODES = {'Audit': (1, 1), 'A1': (0, 0), 'B1': (1, 0), 'B2': (1, 0), 'A2': (0, 0)}


def verify_mode(name, live):
    enabled, audit = MODES[name]
    start, row = live['mode'], live['search']
    require((start['enabled'], start['audit']) == (enabled, audit), 'Mode mismatch')
    require(not row['aborted'] and not row['different'] and not row['cwd'] and row['eligible'] > 0
            and row['calls'] == row['misses'] == 18837, 'Incomplete or divergent search')
    if audit:
        require(not row['skipped'] and row['checked'] > 0, 'Audit missing')
    elif enabled:
        require(row['skipped'] and row['checked'] >= 32, 'Acceleration or sampling missing')
    else:
        require(not row['checked'] and not row['skipped'] and not row['probe_us'], 'Control accelerated')


def study(folder, name):
    p = folder/'B1'
    live = replay(p)
    verify_mode(name, live)
    require(live['kid_matches'] and live['oar_match'] and live['listeners'] == 282 and
            live['modex_counts'] == [9809, 1926, 134529] and live['source_digest'] == 9095302068080396876,
            'Changed distribution, animations, listeners or source lists')
    final = load(folder/'final.json')
    before = load(folder/'invariants-before.json')
    screenshots = sum(x['files'] for x in before['screenshots'].values())
    locked = load(folder/'lock-after.json')['locked']
    require(before == load(folder/'invariants-after.json') and final['snapshot_sha256'] ==
            sha256((folder/'invariants-after.json').read_bytes()).hexdigest().upper(), 'Snapshot drift')
    require(before['saves']['count'] == final['saves_count'] == 355 and
            screenshots == 288, 'Save or screenshot drift')
    require(not final['aborted'] and final['snapshot_unchanged'] and final['deployment_absent']
            and final['ini']['exact'] and not final['new_crashes'] and not final['save_drift']
            and not locked and not load(folder/'session-after.json')['running']
            and load(p/'complete.json')['ready'] and load(p/'shutdown.json')['rootbuilder_clear'], 'Incomplete cleanup')
    deploy = load(p/'deployment.json')
    payload = deploy['payload']
    removed = load(p/'restore.json')['deployment']
    require(deploy['stock_usvfs'] and deploy['stock_rootbuilder'] and
            all(x['in_recycle_bin'] for x in removed) and
            sorted(x['sha256'] for x in removed) == sorted(payload.values()),
            'Unexpected deployment')
    caches = {k: v['before']['sha256'] for k, v in final['caches'].items()
              if v['before'] == v.get('restored', v['trial_end'])}
    require(len(caches) == 2, 'Cache drift')
    session, readiness, quit_game, world, timing = (
        load(p/(k+'.json')) for k in ('session', 'readiness', 'quit', 'world', 'timing'))
    require(readiness['controlsReady'] and readiness['inputReady'] and readiness['atMainMenu'] and
            'Loading Menu' not in readiness['openMenus'] and not readiness['messageBoxOpen'] and
            quit_game['owned'] and quit_game['command'] == 'qqq' and
            quit_game['pid'] == readiness['gameProcessId'] == session['game_pid'], 'Readiness or exit missing')
    require(not world['world_diff'] and world['journal_open'] and world['journal_close'] and
            not world['messages'] and world['frames'] > 0 and world['settle_s'] == 35, 'World mismatch')
    suite = log(p, 'ActiveStartupSuite')
    game = datetime.fromisoformat(session['game'])

    def unique_time(text, tag):
        line, = [line for line in text.splitlines() if tag in line]
        return event(game, line)

    root_start = unique_time(suite, '] ROOT_START ')
    first = unique_time(log(p, 'LoadAccel'), '] first call +')
    menu = unique_time(suite, '] SUITE_MENU1 ')
    require(game < root_start < first < menu < datetime.fromisoformat(timing['ready_at']), 'Invalid phases')
    data_line, = [line for line in suite.splitlines() if '] SUITE_DATA1 ' in line]
    require(data_line.endswith(' trampoline=120'), 'Unexpected trampoline use')
    kid, = [line for line in suite.splitlines() if '] KID_DONE ' in line]
    require('OAR_DONE disable=0' in suite and kid.endswith(' missed=0 fallback=0 disable=0'), 'Incomplete OAR or KID')
    return dict(dll=payload['ActiveStartupSuite.dll'], ini=payload['ActiveStartupSuite.ini'],
                trampoline=int(data_line.rsplit('=', 1)[1]),
                snapshot=final['snapshot_sha256'], caches=caches, start=session['mo'], end=final['time'],
                menu_s=timing['mo_to_ready_sec'], mo_game_s=timing['mo_to_game_sec'],
                root_to_first_s=round((first-root_start).total_seconds(), 3),
                first_to_menu_event_s=round((menu-first).total_seconds(), 3),
                game_ready_s=timing['game_to_ready_sec'], load_s=world['load_s'], world=world,
                search_s=live['search']['total_us']/1e6, span_s=live['search']['span_us']/1e6,
                live=live, saves=final['saves_count'], screenshots=screenshots, lock_after=locked,
                exact_ini=final['ini']['exact'], new_crashes=len(final['new_crashes']),
                deployment_absent=final['deployment_absent'])


def paired(runs):
    require(list(runs) == list(MODES), 'Expected audit and ABBA')
    rows = list(runs.values())
    require(all(datetime.fromisoformat(a['end']) < datetime.fromisoformat(b['start'])
                for a, b in zip(rows, rows[1:])), 'Overlapping or reordered launches')
    for field in ('dll', 'snapshot', 'caches'):
        require(all(r[field] == rows[0][field] for r in rows), 'Changed '+field)
    require(rows[1]['ini'] == rows[4]['ini'] and rows[2]['ini'] == rows[3]['ini']
            and len({r['ini'] for r in rows}) == 3, 'INI mismatch')
    require(all(r['live']['search']['digest'] == rows[0]['live']['search']['digest'] and
                r['live']['listener_hash'] == rows[0]['live']['listener_hash'] for r in rows), 'Order drift')
    result = {}
    for key in ('menu_s', 'mo_game_s', 'game_ready_s', 'load_s', 'search_s', 'span_s',
                'root_to_first_s', 'first_to_menu_event_s'):
        a, b, c, d = (row[key] for row in rows[1:])
        result[key] = {k: round(v, 6) for k, v in dict(off=mean([a, d]), on=mean([b, c]),
                        pair1=b-a, pair2=c-d, delta=mean([b-a, c-d])).items()}
    return result


def compare(root):
    runs = {name: study(root/('suiteRoot'+name), name) for name in MODES}
    previous = load(Path(__file__).resolve().parents[2]/'verification/suitePhase3/root-reference.json')['prior']
    require(all(r['digest'] == runs['Audit']['live']['search']['digest'] for r in previous.values()),
            'Prior search stream changed')
    baseline = load(root/'suiteRootAudit/invariants-before.json')
    providers = baseline['providers_in_priority_order']
    inputs = dict(providers={name: providers[name][0]['sha256']
                             for name in ('crdw.dll', 'modex.dll', 'fastdecompressskyrim.dll', 'devbench.dll')},
                  files={k: v for k, v in baseline['hashes'].items() if '/' not in k},
                  saves=baseline['saves']['listing_sha256'], screenshots=baseline['screenshots'])
    return dict(inputs=inputs, runs=runs, paired=paired(runs))


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('root', type=Path)
    args = cli.parse_args()
    print(json.dumps(compare(args.root), indent=2))
