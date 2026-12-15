"""Capture OAR/FCL from seven original logs. Replay never writes to the archive."""
import argparse
from datetime import datetime
from hashlib import sha256
import json
from pathlib import Path
import re

from startup.dispatch.analyze import intervals
from startup.kid.capture_trial import archive, encode, kid_metrics, kid_times, KID, ORIGINAL
from startup.progress.verify import outcome, DLL, INI
from startup.oar.compare import digest, validate_trial
from startup.oar.compare import counters, groups
from startup.suite.compare_trials import distribution, load, log, require
from startup.suite.phase3_timing import timing
from startup.walkcache.capture_root import LOGS

OAR = 'OpenAnimationReplacer'
FCL = 'FasterCellLookup'
OAR_SHA = 'A433CF83AF7878DCAD14177FD6FF209FBE5DBA5059741F18B4DF82E24400AF4E'


def settings(ini, base):
    head, tail = ini.split(b'[FclCompletion]')
    flags = re.fullmatch(rb'Enabled=([01])\s+Audit=([01])\s+\[OarBatch\]\s+Enabled=\1\s+Audit=\2', tail.strip())
    require(head.strip() == base.strip() and flags and flags.groups() != (b'0', b'1'), 'Bad paired settings')
    return tuple(map(int, flags.groups()))


def combo_settings(ini, base):
    head, tail = ini.split(b'[FclCompletion]')
    flags = re.fullmatch(rb'Enabled=([01])\s+Audit=0\s+\[OarBatch\]\s+Enabled=\1\s+Audit=0\s+'
                         rb'VerifyEnd=([01])\s+\[KidTrial\]\s+Enabled=\1\s+Audit=0', tail.strip())
    require(head.strip() == base.strip() and flags and flags.groups() != (b'0', b'1'), 'Bad ComboTrial settings')
    enabled, verify = map(int, flags.groups())
    return enabled, 0, verify


def measure(text, pid, enabled, audit, verify=None):
    combo = verify is not None
    lines = [s.split('] ')[-1] for s in text.splitlines()]
    version = '1-2-1-4' if combo else '1-2-1-3'
    require(lines[0] == 'ActiveStartupSuite v'+version and 'callback_failed' not in text, 'Unexpected suite')

    def one(tag):
        row, = counters(lines, tag)
        return row

    init, data, menu, source, index, cache = map(one, (
        'SUITE_INIT1', 'SUITE_DATA1', 'SUITE_MENU1', 'SOURCE_DONE', 'KID_DONE', 'D3DEND1'))
    require(init['modules'] == 15+(3 if combo else 2)*enabled and data['trampoline'] == 120 and data['menu'] == 1
            and init['pid'] == data['pid'] == menu['pid'] == pid, 'Wrong PID, modules or trampoline')
    require(source['digest'] == 9095302068080396876 and not source['different'] and not source['disable']
            and 'OAR_DONE disable=0' in lines, 'Source lists or OAR changed')
    require(cache['hits'] == cache['compile']+cache['compile2'] == 118 and
            not any(cache[k] for k in ('native','bypass','failed','ioErrors','outstanding')), 'Cold shader cache')
    require(index['items'] == 91436 and index['total'] == 271716103 and
            not any(index[k] for k in ('missed','fallback','disable')), 'KID index changed')
    results = validate_trial(dict(oar_modules=lines), bool(audit))
    orders = counters(lines, 'OAR_ORDER')
    inputs = counters(lines, 'OAR_INPUT')
    require(len(results) == len(inputs) == 2, 'Wrong default projects')
    result = dict(mode='audit' if audit else 'fast' if enabled else 'control', trampoline=data['trampoline'],
                  cache_hits=cache['hits'], projects=results, inputs=inputs, orders=orders)
    batches = counters(lines, 'OAR_BATCH')
    if enabled:
        require(one('FCL_COMPLETION') == one('OAR_BATCH_START') == dict(installed=1, audit=audit)
                and one('FCL_DONE') == dict(skipped=1, polls=1, joined=1, disable=0), 'Hook or UI failure')
        add = one('OAR_ADD')
        require(add['waits'] == add['gets'] == add['adds'] == 205 and add['add_ns'] > 0
                and 0 < add['wait_ns'] <= add['get_ns']
                and not add['disable'], 'Missing get/register coverage')
        require(len(batches) == 2, 'Missing batch results')
        for i, (order, batch) in enumerate(zip(orders, batches), 1):
            require((batch['submods'],batch['visits']) == [(3150,3150),(3324,6462)][i-1]
                    and batch['projects'] == i and batch['proven'] == order['stationary'] > 0
                    and not batch['different'] and batch['visits'] > batch['skipped']
                    and (batch['skipped'] == batch['bypassed'] == 0 if audit else
                         batch['bypassed'] > batch['skipped'] > 0), 'Invalid batch audit')
        result.update(batch=batches, registration=add, completion=one('FCL_DONE'))
    else:
        require(not re.search(r'FCL_|OAR_BATCH|OAR_ADD ', text), 'Extension in control')
    require([o['updates'] + (batches[i]['bypassed'] if enabled else 0) for i, o in enumerate(orders)]
            == [3320100, 6794328], 'Incomplete project visits')
    if combo:
        require(not audit and (enabled or not verify), 'Unexpected ComboTrial audit')
        result.update(kid_metrics(text, lines, one, index, enabled, audit))
        end = counters(lines, 'OAR_END')
        require(len(end) == 2*verify, 'Missing or unexpected end check')
        if verify:
            for i, row in enumerate(end):
                require(row['lists'] == orders[i]['lists'] == (1054,2103)[i] and
                        row['rows'] == (21496,43560)[i] and row['ties'] > 0 and row['ns'] > 0 and
                        row['order_diff'] == row['flag_diff'] == row['invalid'] == 0,
                        'Incomplete or divergent end check')
            result.update(mode='verify', end=end)
    return result


def components(text):
    totals = [int(v)/1000 for v in re.findall(r'  Total: (\d+)ms', text)]
    updates = [int(v)/1000 for v in re.findall(r'  Updating animations in submods: (\d+)ms', text)]
    adding, = re.findall(r'  Adding mods: (\d+)ms', text)
    require(len(totals) == 18 and len(updates) == 17, 'Missing OAR timer')
    return dict(first_s=totals[0], second_s=totals[1], third_s=totals[2], adding_s=int(adding)/1000,
                updates_s=round(sum(updates[:2]), 3), submod_ms=[round(v*1000) for v in updates])


def summarize(folder, *, combo=False):
    session = load(folder/'session.json')
    pid = session['game_pid']
    skse, hashes = archive(folder, datetime.fromisoformat(session['game']).timestamp(), LOGS+(FCL,))
    deploy = load(folder/'deployment.json')
    for file, expected in ((KID+'.dll',ORIGINAL),(FCL+'.dll',DLL),(FCL+'.ini',INI),(OAR+'.dll',OAR_SHA)):
        require(deploy['providers'][file.lower()] == expected, 'Provider changed '+file)
    for name, expected in deploy['payload'].items():
        require(sha256((folder.parent/'staging'/name).read_bytes()).hexdigest().upper() == expected,
                'Staging drift')
    refs = [folder.parent.parent/f'suiteQueryRef{i}/B1' for i in (1, 2)]
    ini = (folder.parent/'staging/ActiveStartupSuite.ini').read_bytes()
    parse = combo_settings if combo else settings
    flags = parse(ini,(refs[0].parent/'staging/ActiveStartupSuite.ini').read_bytes())
    result = measure(log(folder, 'ActiveStartupSuite'), pid, *flags)
    rows = intervals(skse, load(folder/'arrival.json'), pid)
    order = [r['plugin'] for r in rows]
    require(len(order) == 282 and order == [r['plugin'] for r in timing(refs[0])[1]], 'Listener drift')
    targets = [(FCL,'fcl'),(OAR,'oar')]
    if combo:
        targets.append((KID,'kid'))
    for name, key in targets:
        listener, = [r for r in rows if r['plugin'] == name+'.dll']
        require(not listener['same_read'], 'Indistinguishable dispatch boundaries')
        result[key+'_s'] = round(listener['observed_ms']/1000, 6)
        result[key+'_bounds_ms'] = [listener['min_ms'], listener['max_ms']]
    modex, = re.findall(r'Cached (\d+) cells from (\d+) mods. Raw records (\d+)', log(folder, 'Modex'))
    require(list(map(int, modex)) == [9809, 1926, 134529] and '] first call +' in log(folder, 'LoadAccel'),
            'LoadAccel or Modex drift')
    text = log(folder, KID)
    if combo:
        result.update(kid_times(text))
        result['combined_s'] = round(sum(result[key+'_s'] for _, key in targets), 6)
    dist = distribution(text)
    matches = [i for i, ref in enumerate(refs, 1) if distribution(log(ref, KID)) == dist]
    require(matches and dist.total() == 5786, 'KID distribution mismatch')
    text = log(folder, OAR)
    observed = groups(text)
    require(observed == groups(log(refs[0], OAR)), 'OAR drift')
    window = outcome(log(folder,FCL))
    ref = Path(__file__).resolve().parents[2]/'verification/progress/comparison.json'
    require(window['fast'] == 0 and window['coverage'] == load(ref)['runs'][0]['window']['coverage'],
            'FCL cache or warning drift')
    return dict(result, logs=hashes, kid_matches=matches, kid_rows=dist.total(), listeners=len(order),
                evidence={k:dict(count=v.total(),sha256=digest(v)) for k,v in observed.items()},
                window=window, **components(text))


def replay(folder, *, combo=False):
    result = summarize(folder, combo=combo)
    require(encode(result) == (folder/'live.json').read_bytes(), 'Archive replay differs')
    return result


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('folder', type=Path)
    cli.add_argument('--replay', action='store_true')
    cli.add_argument('--combo', action='store_true', help='Check ComboTrial 1.2.1.4 including KID and VerifyEnd')
    args = cli.parse_args()
    if args.replay:
        replay(args.folder, combo=args.combo)
        print('PASS seven-log replay (byte identical)')
    else:
        data = summarize(args.folder, combo=args.combo)
        with (args.folder/'live.json').open('xb') as output:
            output.write(encode(data))
        print({k: data[k] for k in ('mode','fcl_s','oar_s','first_s','updates_s')})
