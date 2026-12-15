"""Validate completed AttrTrial runs, including game observations and restoration."""
import argparse
from datetime import datetime
from hashlib import sha256
import json
from pathlib import Path

from startup.attributes.capture_attr import replay
from startup.profile_start import event
from startup.suite.compare_trials import load, log, require


def sha(p):
    return sha256(p.read_bytes()).hexdigest().upper()


def study(folder):
    p = folder/'B1'
    live = replay(p)
    require(live['kid_matches'] and live['oar_match'] and live['listeners'] == 282 and
            live['modex_counts'] == [9809, 1926, 134529], 'Changed game workload')
    final = load(folder/'final.json')
    before = load(folder/'invariants-before.json')
    require(before == load(folder/'invariants-after.json') and final['snapshot_sha256'] ==
            sha(folder/'invariants-after.json'), 'Snapshot drift')
    screenshots = sum(x['files'] for x in before['screenshots'].values())
    require(before['saves']['count'] == final['saves_count'] == 355 and screenshots == 288, 'Save or screenshot drift')
    shutdown = load(p/'shutdown.json')
    require(not final['aborted'] and final['snapshot_unchanged'] and final['deployment_absent']
            and final['ini']['exact'] and not final['new_crashes'] and not final['save_drift']
            and not load(folder/'lock-after.json')['locked'] and not load(folder/'session-after.json')['running']
            and load(p/'complete.json')['ready'] and shutdown['rootbuilder_clear'] and not shutdown['processes']
            and not shutdown['failed'] and not shutdown['unexpected_save_changes'], 'Incomplete recovery')
    deploy = load(p/'deployment.json')
    payload = deploy['payload']
    removed = load(p/'restore.json')['deployment']
    require(deploy['stock_usvfs'] and deploy['stock_rootbuilder'] and len(removed) == len(payload) == 2 and
            all(x['in_recycle_bin'] for x in removed) and
            sorted(x['sha256'] for x in removed) == sorted(payload.values()) and
            all(sha(folder/'staging'/name) == value for name, value in payload.items()), 'Unexpected deployment')
    caches = {k: v['before']['sha256'] for k, v in final['caches'].items()
              if v['before'] == v.get('restored', v['trial_end']) == deploy['caches'][k]}
    require(len(caches) == 2, 'Cache drift')
    session, ready, quit_game, world, timing = (
        load(p/(k+'.json')) for k in ('session', 'readiness', 'quit', 'world', 'timing'))
    require(ready['controlsReady'] and ready['inputReady'] and ready['atMainMenu'] and
            'Loading Menu' not in ready['openMenus'] and not ready['messageBoxOpen'] and
            quit_game['owned'] and quit_game['command'] == 'qqq' and
            quit_game['pid'] == ready['gameProcessId'] == session['game_pid'], 'Readiness or exit missing')
    require(world['journal_open'] and world['journal_close'] and
            not world['messages'] and world['frames'] > 0 and world['settle_s'] == 35, 'World mismatch')
    suite = log(p, 'ActiveStartupSuite')
    game = datetime.fromisoformat(session['game'])

    def marker(tag):
        line, = [line for line in suite.splitlines() if '] '+tag+' ' in line]
        return event(game, line)

    data, menu = marker('SUITE_DATA1'), marker('SUITE_MENU1')
    require(game < data < menu < datetime.fromisoformat(timing['ready_at']), 'Phase drift')
    kid, = [line for line in suite.splitlines() if '] KID_DONE ' in line]
    require('OAR_DONE disable=0' in suite and kid.endswith(' missed=0 fallback=0 disable=0'), 'Incomplete OAR or KID')
    return dict(dll=payload['ActiveStartupSuite.dll'], ini=payload['ActiveStartupSuite.ini'],
                snapshot=final['snapshot_sha256'], caches=caches, start=session['mo'], end=final['time'],
                menu_s=timing['mo_to_ready_sec'], mo_game_s=timing['mo_to_game_sec'],
                data_menu_s=round((menu-data).total_seconds(), 3), load_s=world['load_s'], world=world,
                world_match=not world['world_diff'],
                live=live, saves=final['saves_count'], screenshots=screenshots, lock_after=False,
                ini_restored=final['ini']['exact'], new_crashes=len(final['new_crashes']),
                deployment_absent=final['deployment_absent'])


def compare(root, names):
    runs = {name: study(root/('suiteAttr'+name)) for name in names}
    rows = list(runs.values())
    require(all(datetime.fromisoformat(a['end']) < datetime.fromisoformat(b['start'])
                for a, b in zip(rows, rows[1:])), 'Overlapping or reordered launches')
    for field in ('dll', 'snapshot', 'caches'):
        require(all(r[field] == rows[0][field] for r in rows), 'Changed '+field)
    require(all(r['live']['listener_hash'] == rows[0]['live']['listener_hash'] for r in rows), 'Listener drift')
    baseline = load(root/('suiteAttr'+names[0])/'invariants-before.json')
    inputs = dict(providers={name: values[0]['sha256'] for name, values in baseline['providers_in_priority_order'].items()},
                  files={k: v for k, v in baseline['hashes'].items() if '/' not in k},
                  saves=baseline['saves']['listing_sha256'], screenshots=baseline['screenshots'])
    return dict(inputs=inputs, runs=runs)


def audits(root):
    report = compare(root, ['Audit', 'Audit2'])
    runs = list(report['runs'].values())
    require(runs[0]['ini'] == runs[1]['ini'], 'Audit INI changed')
    for run in runs:
        live = run['live']
        require(live['enabled'] == live['audit'] == 1, 'Expected full audit')
        row = live['counts']
        require(row['calls'] == row['native'] == row['sync'] == 175975 and
                row['file'] == 37282 and row['directory'] == 138562 and row['success'] == 131 and
                row['eligible'] == row['checked'] > 0 and row['active'] == 1 and not any(
                    row[k] for k in ('different','changed','cwd','rejected','other','skipped')), 'Audit failed')
        run['probe_minus_repeat_us'] = row['probe_us']-row['repeat_us']
        run['remaining_instrumentation_us'] = row['total_us']-row['api_us']-row['probe_us']-row['sample_us']
    report['all_world_checks_pass'] = all(run['world_match'] for run in runs)
    report['probe_more_expensive_both'] = all(run['probe_minus_repeat_us'] > 0 for run in runs)
    return report


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('root', type=Path)
    report = audits(cli.parse_args().root)
    print(json.dumps(report, indent=2))
    if not report['all_world_checks_pass']:
        raise SystemExit('FAIL world comparison (retained for No-Go analysis)')
