"""Rebuild the complete KidTrial audit and chronological ABBA report from the archives."""
import argparse
from datetime import datetime
from hashlib import sha256
from pathlib import Path
from statistics import mean
import re
import sys

from startup.kid.capture_trial import KID, ORIGINAL, encode, replay
from startup.oar.compare import counters
from startup.suite.compare_trials import distribution, load, log, require

MODES = dict(Audit='audit', A1='control', B1='fast', B2='fast', A2='control')
FIELDS = ('lookup_s', 'distribution_s', 'listener_s', 'menu_s', 'load_s')


def study(folder, name):
    p = folder/'B1'
    live = replay(p)
    require(live['mode'] == MODES[name], 'Wrong mode')
    # Existing controls have two candidate masks for each 5,786-row
    # distribution. Require an exact historical tuple, never a tolerance.
    references = []
    current = distribution(log(p, KID))
    for ref_name in ('suiteQueryRef1','suiteQueryRef2','suitePhase3Fast1','suiteAttrAudit2'):
        ref = folder.parent/ref_name/'B1'
        if current != distribution(log(ref, KID)):
            continue
        original, = counters([line.split('] ')[-1] for line in log(ref,'ActiveStartupSuite').splitlines()], 'KID_DONE')
        if live['index']['accepted'] != original['accepted']:
            continue
        if name == 'Audit' and sum(r['before'] for r in live['kinds']) != original['candidates']:
            continue
        if live['mode'] == 'control' and live['index'] != original:
            continue
        references.append(ref_name)
    require(references, 'Changed KID distribution, count or control mask')
    return verified_run(folder, live, references, current, FIELDS[:3])


def verified_run(folder, live, references, current, fields, *, save='TN_autotest_base'):
    '''Validate the shared one-launch DevBench protocol and its restoration.'''
    p = folder/'B1'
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
    require(world['save'] == save and world['journal_open'] and world['journal_close'] and
            not world['messages'] and world['frames'] > 0 and world['settle_s'] == 35, 'World probe incomplete')
    require(set(payload) == {'ActiveStartupSuite.dll','ActiveStartupSuite.ini'}
            and deploy['providers'][KID.lower()+'.dll'] == ORIGINAL, 'Deployment drift')
    high_heel, = [n for (editor,n,total) in current if editor.startswith('HighHeel [') and total == 24607]
    return dict(references=references, high_heel=high_heel, dll=payload['ActiveStartupSuite.dll'], ini=payload['ActiveStartupSuite.ini'],
                snapshot=final['snapshot_sha256'], caches=caches, start=session['mo'], end=final['time'],
                cpu=timing['cpu_at_launch'], mo_game_s=timing['mo_to_game_sec'],
                menu_s=timing['mo_to_ready_sec'], load_s=world['load_s'], world=world,
                **{k:live[k] for k in fields}, live=live, saves=final['saves_count'], screenshots=screenshots,
                lock_after=locked, exact_ini=final['ini']['exact'], new_crashes=len(final['new_crashes']),
                deployment_absent=final['deployment_absent'])


def paired(runs, fields=FIELDS, *, validation='Audit'):
    require(list(runs) == [validation,'A1','B1','B2','A2'], 'Expected validation and ABBA')
    rows = list(runs.values())
    require(all(datetime.fromisoformat(a['end']) < datetime.fromisoformat(b['start'])
                for a, b in zip(rows, rows[1:])), 'Overlapping or reordered launches')
    for field in ('dll', 'snapshot', 'caches'):
        require(all(r[field] == rows[0][field] for r in rows), 'Changed '+field)
    require(rows[1]['ini'] == rows[4]['ini'] and rows[2]['ini'] == rows[3]['ini']
            and len({r['ini'] for r in rows}) == 3, 'INI mismatch')
    result = {}
    for key in fields:
        a, b, c, d = (row[key] for row in rows[1:])
        result[key] = {k: round(v, 6) for k, v in dict(off=mean([a, d]), on=mean([b, c]),
                       pair1=b-a, pair2=c-d, delta=mean([b-a, c-d])).items()}
    return result


def source_reference(root, audit):
    # Only the three source-optimized runs. Match groups by their unique
    # record counts in this profile. Never include them in timing pairs.
    by_size = {r['forms']: r for r in audit['live']['kinds']}
    require(len(by_size) == 18, 'Ambiguous group sizes')
    result = {}
    for tag in ('B3', 'B4', 'B7'):
        raw = (root/'portableClientsTrial'/tag/(KID+'.log')).read_bytes()
        text = raw.decode('utf-8-sig', errors='replace')
        groups = re.findall(r'Startup (.*?) records=(\d+) candidates=(\d+)/(\d+) ms=\d+ audit=false mismatches=0', text)
        require(len(groups) == 18 and {int(g[1]) for g in groups} == by_size.keys()
                and sum(int(g[3]) for g in groups) == audit['live']['index']['total'], 'Wrong 145 inputs')
        candidates = {by_size[int(n)]['kind']: int(count) for _, n, count, _ in groups}
        us = {}
        for key, label in (('lookup','Form lookup'), ('distribution','Distribution')):
            value, = re.findall(label+r' took (\d+)',text)
            us[key+'_us'] = int(value)
        result[tag] = dict(log_sha256=sha256(raw).hexdigest(), candidates=sum(candidates.values()),
                           by_kind=dict(sorted(candidates.items())), **us)
    return result


def historical_gap(root, source):
    verification = Path(__file__).resolve().parents[2]/'verification'
    io = load(verification/'suitePhase3/files.json')
    dispatch = load(verification/'portableClients/dispatch.json')
    control = {}
    for tag in ('suiteIO2', 'suiteIO3'):
        raw = (root/tag/'B1/logs'/(KID+'.log')).read_bytes()
        text = raw.decode('utf-8-sig', errors='replace')
        lookup, = re.findall(r'Form lookup took (\d+)', text)
        distribution_us, = re.findall(r'Distribution took (\d+)', text)
        control[tag] = dict(log_sha256=sha256(raw).hexdigest(), lookup_us=int(lookup),
                            distribution_us=int(distribution_us),
                            listener_ms=io[tag]['listeners_ms'][KID+'.dll'])
    rows = {}
    for name, group in source.items():
        listener, = [r['observed_ms'] for run in dispatch if run['label'] == name
                     for r in run['rows'] if r['plugin'] == KID+'.dll']
        rows[name] = dict(group, listener_ms=listener)
    result = {}
    for key, scale in (('lookup_us', 1e6), ('distribution_us', 1e6), ('listener_ms', 1e3)):
        result[key.split('_')[0]+'_s'] = round((mean(r[key] for r in control.values()) -
                                               mean(r[key] for r in rows.values()))/scale, 7)
    return dict(file_study=control, source145=rows, gap=result)


def compare(root):
    runs = {name: study(root/('suiteKid18'+name), name) for name in MODES}
    failed = [name for name, run in runs.items() if run['world']['world_diff']]
    a, b = [distribution(log(root/f'suiteQueryRef{i}/B1', KID)) for i in (1,2)]
    require((a-b).total() == (b-a).total() == 1 and
            all(k.startswith('HighHeel [') and total == 24607 and n in (499,503)
                for k,n,total in (a-b)+(b-a)), 'Unexpected reference variation')
    return dict(original=ORIGINAL, history=historical_gap(root, source_reference(root, runs['Audit'])),
                runs=runs, paired=paired(runs), failed_world_checks=failed)


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('root', type=Path)
    args = cli.parse_args()
    sys.stdout.buffer.write(encode(compare(args.root)))
