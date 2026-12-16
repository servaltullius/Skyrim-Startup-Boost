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


def engine_settings(ini, base):
    combo, tail = ini.split(b'[GlobalLocations]')
    enabled, audit, verify = combo_settings(combo, base)
    flags = re.fullmatch(rb'Enabled=([01])\s+Audit=([01])\s+\[MasterSize\]\s+Enabled=([01])\s+Audit=0', tail.strip())
    require(enabled and flags, 'Missing Combo or engine options')
    locations, full, master = map(int, flags.groups())
    require(full == verify and (not verify or locations and master), 'Invalid engine verification')
    return enabled, audit, verify, (locations, master)


def engine_metrics(lines, one, verify, locations, master):
    result = dict(mode='verify' if verify else 'fast' if master or locations else 'control')
    if master:
        row = one('MASTER_DONE')
        require(one('MASTER_START') == dict(installed=1) and row['calls'] == row['skipped'] > 0
                and not row['other'] and not row['disable'], 'Master skip failed')
        result['master'] = row
    else:
        require(not any(x.startswith('MASTER_') for x in lines), 'Unexpected master hook')
    if locations:
        row = one('LOCATION_DONE')
        # Older builds printed the per-loop pairs counter twice. Preserve archived rows.
        if 'same_loop' in row:
            require(row['same_loop'] == row['pairs'], 'Invalid legacy pair counter')
        require(one('LOCATION_START') == dict(installed=1, audit=verify) and not row['disable']
                and row['loops'] == row['empty']+row['single']+row['multi']
                and row['visits'] == row['single']+2*row['multi'] >= row['misses'] > 0 and row['peak'] == 2
                and row['pairs'] == row['multi'] == row['adjacent'] ==
                row['same_pointer'] == row['same_text'] > 0 and
                not any(row[k] for k in ('same_node','same_object','invalid','different')), 'Location audit incomplete')
        if verify:
            require(row['nodes'] == row['objects'] == 2 and row['prefixes'] == 1, 'Different locations')
        if 'eligible' in row:
            require(row['restored'] == 1 and row['visits'] == row['native']+row['skipped']
                    and row['eligible'] == row['checked']+row['skipped'] > 0
                    and not row['skipped' if verify else 'checked'], 'Wrong path or restoration')
        else:
            require(verify and row['pairs']*2 == row['misses'], 'Expected node-only probe')
        result['locations'] = row
    else:
        require(not any(x.startswith('LOCATION_') for x in lines), 'Unexpected location hook')
    return result


def measure(text, pid, enabled, audit, verify=None, engine=None, *, release=False):
    combo = verify is not None
    lines = [s.split('] ')[-1] for s in text.splitlines()]
    version = '1-2-1-5' if engine is not None else '1-2-1-4' if combo else '1-2-1-3'
    if release:
        require(combo and engine is None and not audit, 'Incompatible release checks')
        version = '1-2-1-6' if enabled else '1-2-0-6'
        require(not re.search(r'\] (?:SOURCE_|MASTER_|LOCATION_|PIXIMAGE|PIXLINE|PIXEND|OVERLAP_)', text),
                'Experimental activity in release')
    require(lines[0] == 'ActiveStartupSuite v'+version and 'callback_failed' not in text, 'Unexpected suite')

    def one(tag):
        row, = counters(lines, tag)
        return row

    init, data, menu, index, cache = map(one, (
        'SUITE_INIT1', 'SUITE_DATA1', 'SUITE_MENU1', 'KID_DONE', 'D3DEND1'))
    expected = (13 if release else 15) + (3 if combo else 2)*enabled + sum(engine or ())
    require(init['modules'] == expected and data['trampoline'] == 120 and data['menu'] == 1
            and init['pid'] == data['pid'] == menu['pid'] == pid, 'Wrong PID, modules or trampoline')
    require('OAR_DONE disable=0' in lines, 'OAR failed')
    if not release:
        source = one('SOURCE_DONE')
        require(source['digest'] == 9095302068080396876 and not source['different'] and not source['disable'],
                'Source lists changed')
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
    if engine is not None:
        result.update(engine_metrics(lines, one, verify, *engine))
    return result


def components(text, projects=17):
    totals = [int(v)/1000 for v in re.findall(r'  Total: (\d+)ms', text)]
    updates = [int(v)/1000 for v in re.findall(r'  Updating animations in submods: (\d+)ms', text)]
    adding, = re.findall(r'  Adding mods: (\d+)ms', text)
    require(len(totals) == projects+1 and len(updates) == projects, 'Missing OAR timer')
    return dict(first_s=totals[0], second_s=totals[1], third_s=totals[2], adding_s=int(adding)/1000,
                updates_s=round(sum(updates[:2]), 3), submod_ms=[round(v*1000) for v in updates])


def summarize(folder, *, combo=False, engine=False, release=None):
    combo = combo or engine or release is not None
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
    if release is not None:
        from startup.suite import package_suite as pkg
        require(not engine and release in ('Cold', 'Verify', 'A1', 'B1', 'B2', 'A2'), 'Unknown release trial')
        enabled = not release.startswith('A')
        candidate = pkg.BETA2 if enabled else pkg.BETA
        expected = (pkg.BETA2_INI if enabled else pkg.BETA_INI).read_bytes()
        pkg.check_pin(expected, candidate.ini, 'Release INI')
        if release == 'Verify':
            expected = expected.replace(b'VerifyEnd=0', b'VerifyEnd=1')
        require(ini == expected and deploy['payload']['ActiveStartupSuite.dll'] == candidate.dll.sha256,
                'Unexpected release DLL or settings')
        flags = int(enabled), 0, int(release == 'Verify')
    else:
        parse = engine_settings if engine else combo_settings if combo else settings
        flags = parse(ini,(refs[0].parent/'staging/ActiveStartupSuite.ini').read_bytes())
    result = measure(log(folder, 'ActiveStartupSuite'), pid, *flags, release=release is not None)
    if engine:
        probe = deploy['payload']['ActiveStartupSuite.dll'] == '23A892B0C847B2AFB9B0F5464B59397FB30575E296A6ED19827C2A0D6D623632'
        if 'locations' in result:
            require(probe == ('eligible' not in result['locations']), 'Probe and final DLL mixed')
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
    reference = groups(log(refs[0], OAR))
    projects = 17
    if engine or release is not None:
        from startup.engine.combat import INDOOR
        if load(folder/'world.json')['save'] == INDOOR:
            # Save120 loads different animation projects. Keep the Riverwood
            # flags, warnings and errors and require the full indoor multisets.
            path = folder.parent.parent/'suiteH1IndoorRef/B1'
            require(sha256((path/'logs/OpenAnimationReplacer.log').read_bytes()).hexdigest() ==
                    'f0eb1a3125b7fc6dfef3f9704ddd0566ab41f30374c1f34d27366578adea10a2',
                    'Changed Dragonsreach reference')
            indoor = groups(log(path, OAR))
            projects = 7
            for key in ('projects','duplicates'):
                reference[key] = indoor[key]
    require(observed == reference and observed['projects'].total() == projects, 'OAR drift')
    window = outcome(log(folder,FCL))
    ref = Path(__file__).resolve().parents[2]/'verification/progress/comparison.json'
    coverage = load(ref)['runs'][0]['window']['coverage']
    if release == 'Cold':
        counts = coverage['counts']
        require(counts['generated'] == 0 and counts['cache-hits'] == 1889, 'Changed warm reference')
        counts['generated'], counts['cache-hits'] = counts['cache-hits'], 0
    require(window['fast'] == 0 and window['coverage'] == coverage, 'FCL cache or warning drift')
    return dict(result, logs=hashes, kid_matches=matches, kid_rows=dist.total(), listeners=len(order),
                evidence={k:dict(count=v.total(),sha256=digest(v)) for k,v in observed.items()},
                window=window, **components(text, projects))


def replay(folder, *, combo=False, engine=False):
    result = summarize(folder, combo=combo, engine=engine)
    require(encode(result) == (folder/'live.json').read_bytes(), 'Archive replay differs')
    return result


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('folder', type=Path)
    cli.add_argument('--replay', action='store_true')
    cli.add_argument('--combo', action='store_true', help='Check ComboTrial 1.2.1.4 including KID and VerifyEnd')
    cli.add_argument('--engine', action='store_true', help='Check EngineTrial 1.2.1.5 on ComboTrial')
    args = cli.parse_args()
    if args.replay:
        replay(args.folder, combo=args.combo, engine=args.engine)
        print('PASS seven-log replay (byte identical)')
    else:
        data = summarize(args.folder, combo=args.combo, engine=args.engine)
        with (args.folder/'live.json').open('xb') as output:
            output.write(encode(data))
        print({k: data[k] for k in ('mode','fcl_s','oar_s','first_s','updates_s')})
