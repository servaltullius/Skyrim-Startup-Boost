"""Rebuild paired Beta 2 + USVFS + FSSAL trials from private DevBench and USVFS logs."""
import argparse
import hashlib
from datetime import datetime, timezone
import json
from pathlib import Path
import re
from statistics import mean

from startup.engine.combat import INDOOR
from startup.engine.compare_combat import timeline
from startup.oar.capture_oarfcl import (
    KID, encode, LOGS, FCL, OAR, ORIGINAL, DLL, INI, OAR_SHA, archive, measure,
    intervals, timing, kid_times, groups, outcome, digest, components)
from startup.engine.compare import features
from startup.oar.compare_oarfcl import check_content
from startup.suite.compare_beta2 import caches
from startup.suite.compare_drs import launcher
from startup.usvfsOptional.compare import restored
from startup.suite.compare_phase3 import phases
from startup.suite.compare_trials import distribution, load, log, require
from startup.usvfsOptional2p.identity import BASE, ORIGINAL_2P, VERSION, sha

EVIDENCE = Path(__file__).resolve().parents[2]/'verification/usvfsOptional2p'
ORDER = ('A1','B1','C1','C2','B2','A2')
# A stock, B patched, C patched + FSSAL, D stock + FSSAL.
FACTORIAL = ('A1','D1','B1','C1','C2','B2','D2','A2')
FIELDS = ('mo_to_game','game_to_input','input_to_data','data_to_ready','menu_s','load_s')
COMBO = {'ActiveStartupSuite.dll':'A9C031FA4F7F9F32D3C90F73F7F833BF525B9EDDD955137BFE6F4ABCC5CFD6E9',
         'ActiveStartupSuite.ini':'49D232FD9EDC3E04052A284FB686E2EF223ABD382861B31D9B2FF7D64DD96AB2'}


FSSAL = 'FasterSaveAndStartupLoading'
EXTRA = {FSSAL+'.dll':'54DF659ADC51F31AE47CB95C13B890F2ECF89A178AB85092CE3CFA0719DC7D66',
         FSSAL+'.ini':'872870A2C2FAAC9A0184DDF24228BA031B7ECA0C4CDA2D6605FE669227ECB160'}


def vfs_log(raw, mo, child, candidate, build=VERSION):
    text = raw.decode('utf8','replace')
    version = build if candidate else BASE
    loaded = re.findall(r'^usvfs dll (\S+) initialized in process (\d+)\s*$',text,re.M)
    require({v for v,_ in loaded} == {version} and {mo, child} <= {int(pid) for _,pid in loaded},
            'Wrong VFS process or version')
    require(f'inithooks in process {child} successful' in text, 'Child VFS initialization failed')
    attached = re.findall(r'attached to mod_organizer_instance_\d+ with (\d+) nodes, size ([0-9,]+) B',text)
    require(attached and attached[0] == ('1','4,194,304') and len(attached)>1, 'Missing VFS tree')
    failures = [l for l in text.splitlines() if 'failed' in l.lower()]
    probes = sum('SkyrimDiag_write_probe_' in l and l.endswith('0xc000000f') for l in failures)
    require(len(failures)==probes, 'Review unexpected VFS failure')
    batches = [dict(roots=int(n),scan_ms=int(s),insert_ms=int(i),free_ms=int(f))
               for n,s,i,f in re.findall(r'parallel bulk link: (\d+) dirs scan=(\d+) ms insert=(\d+) ms free=(\d+) ms',text)]
    require(bool(batches)==candidate,'Unexpected parallel mapping state')
    return dict(sha256=sha(raw), version=version,batches=batches, attached_nodes=[int(n) for n,_ in attached],
                process_count=len(loaded), probe_misses=probes)


def validate_install(folder, evidence):
    ids = load(evidence/'identity.json')
    require({k:v['sha256'] for k,v in load(folder/'install.json').items()} ==
            {k:v['candidate']['sha256'] for k,v in ids.items()},'Untested candidate')


def verify_kid(live, counts):
    # Check exact historical counters in addition to the full distribution.
    # The same accepted keywords can come from two different candidate masks.
    high_heel, = [n for key,n,total in counts if key.startswith('HighHeel [') and total==24607]
    refs = load(EVIDENCE.parent/'suiteBeta2/comparison.json')['runs']
    def matches(r):
        return (high_heel==r['high_heel'] and live['kid_matches']==r['live']['kid_matches']
                and live['index']==r['live']['index'])

    if not any(matches(r) for r in refs if r['tag'] in ('Cold','B1')):
        # Require independent agreement of the pre-existing engine and combat
        # runs. No tolerance on candidate count or accepted count.
        prior = EVIDENCE.parent/'suitePhase3'
        require(matches(load(prior/'engine.json')['runs']['Verify2']) and
                matches(load(prior/'combat.json')['runs']['M1']),
                'Unknown KID distribution or index')
    return high_heel


def verify_indoor(world):
    # world_diff is relative to suiteQueryRef1 (outdoors). Compare all six
    # fingerprints against the committed Save120 reference instead.
    reference, = [r for r in load(EVIDENCE.parent/'suiteBeta2/comparison.json')['runs'] if r['tag']=='B1']
    require(reference['save']=='Save120 / Dragonsreach' and len(reference['fingerprints'])==6
            and world['fingerprints']==reference['fingerprints'], 'Save120 fingerprint drift')


GRAPHICS = {
    'AsyncShaderStartup.dll':'25F34394CD92454B740D7B1BE5AA3853399F8DDBBE2FE95B2204FF9E39A2A45A',
    'AsyncShaderStartup.ini':'7141D0A01FB76C411E7B8DDE484652B1603C2448F6F64B8DEF67B46373ADA820',
    'SkyrimStartupPixels.dll':'F285E2995D78F10D534C38C019BCFA9EA55EECCB393C51A16200C09EAC8ED604',
    'SkyrimStartupPixels.fast':'2A92174B1122E287EDB7FC24536CF716814DB2125EE83D00B7AF3A74900E5EAD',
}


def graphics_metrics(shader, pixels, pid):
    (queued, compiled), = re.findall(r'queued (\d+), compiled (\d+), failed 0, syncFallback 0 ',shader)
    (loads,hits,real,refs), = re.findall(
        r'loads (\d+) \(hits (\d+), real (\d+) in [\d.]+ s\), destroys .*?mutations 0; .*?openRefs (\d+)',shader)
    require(int(queued)>0 and queued==compiled and int(loads)==int(hits)+int(real)
            and int(hits)>0 and int(real)==1, 'Shader or DRS drift')
    require(f'PIX1 {pid} ' in pixels and 'PIXEND1 false 0' in pixels and 'PIXSAVE1 false ' in pixels,
            'Wheeler lifecycle')
    result = dict(compiled=int(compiled),drs_hits=int(hits),drs_refs=int(refs))
    for key in ('IMAGE','LINE'):
        (calls, area, checked, fast), = re.findall(
            rf'PIX{key}1 (\d+) (\d+) (\d+) (\d+) 0 0 0 \d+', pixels)
        require(int(calls)==int(checked)+int(fast) and min(int(checked),int(fast))>0,'Pixel check failed')
        result[key] = dict(calls=int(calls), pixels=int(area), checked=int(checked), fast=int(fast))
    return result


def capture_release(folder, combined, graphics=False):
    session = load(folder/'session.json')
    pid = session['game_pid']
    added = ('AsyncShaderStartup','SkyrimStartupPixels') if graphics else ()
    skse, hashes = archive(folder, datetime.fromisoformat(session['game']).timestamp(), LOGS+(FCL,)+((FSSAL,) if combined else ())+added)
    deploy = load(folder/'deployment.json')
    for file, expected in ((KID+'.dll',ORIGINAL),(FCL+'.dll',DLL),(FCL+'.ini',INI),(OAR+'.dll',OAR_SHA)):
        require(deploy['providers'][file.lower()] == expected, 'Provider changed '+file)
    for name, expected in deploy['payload'].items():
        require(hashlib.sha256((folder.parent/'staging'/name).read_bytes()).hexdigest().upper() == expected,
                'Staging drift')
    refs = [folder.parent.parent/f'suiteQueryRef{i}/B1' for i in (1, 2)]
    result = measure(log(folder, 'ActiveStartupSuite'), pid, 1, 0, 0, release=True)
    if combined:
        extra = log(folder,FSSAL)
        result['fssal'] = features(extra)
        require('IAT slot restored to VCRUNTIME140!__RTDynamicCast' in extra and
                '[warn]' not in extra, 'FSSAL warning or IAT restoration failure')
    rows = intervals(skse, load(folder/'arrival.json'), pid)
    order = [r['plugin'] for r in rows]
    baseline = [r['plugin'] for r in timing(refs[0])[1]]
    if graphics:
        result['graphics'] = graphics_metrics(log(folder,added[0]),log(folder,added[1]),pid)
        for name in added:
            require(load(folder.parent/(name+'-before.json'))==load(folder.parent/(name+'-after.json')),
                    'Graphics log restore drift')
    expected_extra = [n+'.dll' for n in added+((FSSAL,) if combined else ())]
    require(len(baseline)==282 and all(order.count(n)==1 for n in expected_extra)
            and [p for p in order if p not in expected_extra]==baseline,'Listener drift')
    targets = [(FCL,'fcl'),(OAR,'oar'),(KID,'kid')]
    for name, key in targets:
        listener, = [r for r in rows if r['plugin'] == name+'.dll']
        require(not listener['same_read'], 'Indistinguishable dispatch boundaries')
        result[key+'_s'] = round(listener['observed_ms']/1000, 6)
        result[key+'_bounds_ms'] = [listener['min_ms'], listener['max_ms']]
    modex, = re.findall(r'Cached (\d+) cells from (\d+) mods. Raw records (\d+)', log(folder, 'Modex'))
    require(list(map(int, modex)) == [9809, 1926, 134529] and '] first call +' in log(folder, 'LoadAccel'),
            'LoadAccel or Modex drift')
    text = log(folder, KID)
    result.update(kid_times(text))
    result['combined_s'] = round(sum(result[key+'_s'] for _, key in targets), 6)
    dist = distribution(text)
    matches = [i for i, ref in enumerate(refs, 1) if distribution(log(ref, KID)) == dist]
    require(matches and dist.total() == 5786, 'KID distribution mismatch')
    text = log(folder, OAR)
    observed = groups(text)
    reference = groups(log(refs[0], OAR))
    path = folder.parent.parent/'suiteH1IndoorRef/B1'
    require(hashlib.sha256((path/'logs/OpenAnimationReplacer.log').read_bytes()).hexdigest() ==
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
    require(window['fast'] == 0 and window['coverage'] == coverage, 'FCL cache or warning drift')
    return dict(result, logs=hashes, kid_matches=matches, kid_rows=dist.total(), listeners=len(order),
                evidence={k:dict(count=v.total(),sha256=digest(v)) for k,v in observed.items()},
                window=window, **components(text, projects))


def read_run(folder, tag, capture=False, *, factorial=False, graphics=False):
    row = observe_run(folder, tag, capture, factorial=factorial, graphics=graphics)
    row['high_heel'] = verify_kid(row['live'], distribution(log(folder/'B1',KID)))
    return row


def observe_run(folder, tag, capture=False, *, factorial=False, graphics=False):
    """Validate lifecycle and raw results. read_run additionally gates KID index identity."""
    p = folder/'B1'
    is_b = tag[0] in 'BC'
    combined = tag[0] in 'CD'
    expected = COMBO | (EXTRA if combined else {}) | (GRAPHICS if graphics else {})
    deploy = load(p/'deployment.json')
    require(deploy['stock_usvfs'] is (not is_b) and deploy['stock_rootbuilder'] and deploy['payload']==expected,
            'Wrong arm or Beta 2 payload')
    if is_b:
        validate_install(folder, EVIDENCE/"revision1" if factorial else EVIDENCE)
    else:
        require(not (folder/'install.json').exists(),'Unexpected stock replacement')
    result = lifecycle(folder, tag, expected)
    session = load(p/'session.json')
    vfs = vfs_log((p/'usvfs.log').read_bytes(),session['mo_pid'],session['game_pid'],is_b, VERSION if factorial else ORIGINAL_2P)
    live = capture_release(p, combined, graphics)
    if combined:
        require(load(folder/'optional-before.json')==load(folder/'optional-after.json'),'FSSAL log restore drift')
    require(live['logs']==load(p/'hashes.json'), 'Log archive drift')
    if capture and not (p/'live.json').exists():
        with (p/'live.json').open('xb') as output:
            output.write(encode(live))
    require(encode(live)==(p/'live.json').read_bytes(),'Non-deterministic log replay')
    require(live['mode']=='fast' and len(live['logs'])==7+int(combined)+2*int(graphics) and live['kid_rows']==5786,
            'Release options or archived log drift')
    return dict(result, live=live, vfs=vfs)


def lifecycle(folder, tag, expected):
    """Replay common launch, payload recovery, Save120, CPU and shutdown gates."""
    p = folder/'B1'
    checks = restored(folder)
    removed = load(p/'restore.json')['deployment']
    require(all(x['in_recycle_bin'] for x in removed)
            and sorted(x['sha256'] for x in removed)==sorted(expected.values()),'SKSE deployment recovery')
    session = load(p/'session.json')
    ready = load(p/'readiness.json')
    quit_game = load(p/'quit.json')
    shutdown = load(p/'shutdown.json')
    final = load(folder/'final.json')
    require(not final['aborted'] and not shutdown['failed'] and shutdown['rootbuilder_clear']
            and not shutdown['processes'] and not load(folder/'session-after.json')['running']
            and load(p/'complete.json')['ready'] and ready['controlsReady'] and ready['inputReady']
            and ready['atMainMenu'] and 'Loading Menu' not in ready['openMenus'] and not ready['messageBoxOpen']
            and quit_game['owned'] and quit_game['command']=='qqq'
            and quit_game['pid']==ready['gameProcessId']==session['game_pid'], 'Incomplete game lifecycle')
    checks['cell_offsets'], _ = caches(folder,False)
    audit = load(folder/'restored.json')
    require(not audit['added'] and not audit['changed'], 'Extended audit drift')
    world = load(p/'world.json')
    require(world['save']==INDOOR and world['journal_open']
            and world['journal_close'] and not world['messages'] and world['settle_s']==35, 'World readiness')
    samples = load(p/'combat.json')
    events = timeline(samples,world)
    verify_indoor(world)
    require(world['actor_in_combat'] is False and world['frames']>0 and not events['combat_samples']
            and not events['hostile_samples'] and not any(x['hostile'] for x in samples),'World drift')
    require(not shutdown['new_crashes'] and not shutdown['unexpected_save_changes'],'Shutdown drift')
    timing = load(p/'timing.json')
    start, game, end = [datetime.fromisoformat(t) for t in (session['mo'],session['game'],timing['ready_at'])]
    require(round((game-start).total_seconds(),3)==timing['mo_to_game_sec'] and
            round((end-start).total_seconds(),3)==timing['mo_to_ready_sec'], 'Timestamp drift')
    split = phases(p,dict(mo_game=timing['mo_to_game_sec'],menu=timing['mo_to_ready_sec']))
    cpu = load(p/'bgload-launch.json')
    require(cpu==load(p/'bgload-history.json')['samples'][-1] and cpu['background_cores']<=2
            and cpu['seconds']>=3,'CPU gate')
    memory = load(p/'memory.json')
    require(memory['gib']>=45 and datetime.fromisoformat(memory['time'])<=start, 'Commit gate')
    return dict(tag=tag,commit_gib=memory['gib'],start=session['mo'],end=final['time'],background_cores=cpu['background_cores'],
                preflight_cores=[s['background_cores'] for s in load(p/'bgload-history.json')['samples']],
                ready_cores=load(p/'bgload-ready.json')['background_cores'],
                **split,menu_s=timing['mo_to_ready_sec'],load_s=world['load_s'],
                combat_samples=events['combat_samples'],hostile_samples=events['hostile_samples'],
                world=world['fingerprints'],journal=[world['journal_open'],world['journal_close']],
                settle_s=world['settle_s'],restoration=checks)


def summary(rows, *, factorial=False):
    order = FACTORIAL if factorial else ORDER
    require(tuple(row['tag'] for row in rows)==order, 'Expected '+''.join(t[0] for t in order))
    require(all(datetime.fromisoformat(a['end'])<datetime.fromisoformat(b['start']) for a,b in zip(rows,rows[1:])),
            'Runs overlap')
    require(all(x['restoration']==rows[0]['restoration'] for x in rows),'Baseline drift')
    result = {}
    arms = 'ABCD' if factorial else 'ABC'
    contrasts = ('B-A','C-B','C-A') + (('D-A','C-D') if factorial else ())
    for key in FIELDS:
        samples = {arm:[r[key] for r in rows if r['tag'][0]==arm] for arm in arms}
        pairs = {c:[x-y for x,y in zip(samples[c[0]],samples[c[2]])] for c in contrasts}
        if factorial:
            pairs['interaction'] = [x-y for x,y in zip(pairs['C-D'],pairs['B-A'])]
        result[key] = {k:round(mean(values),6) for k,values in (samples | pairs).items()}
        result[key]['pairs'] = {k:[round(x,6) for x in values] for k,values in pairs.items()}
    for row in rows:
        require(row['world']==rows[0]['world'], 'World fingerprint drift')
        check_content(rows[0]['live'],row['live'])
    identical = all(rows[0]['live']['kid_matches']==row['live']['kid_matches'] for row in rows)
    report = dict(gap60=round(result['menu_s']['C']-60,6),
                gap20=round(result['menu_s']['C']-20,6),
                save='Save120 / Dragonsreach',same_world_indoor=True,kid_identical_across_runs=identical)
    report['factorial' if factorial else 'abccba'] = result
    return report


def delivery_bounds(folder):
    """Each SKSE dispatch window once. CPU and nested timers are not additive."""
    session = load(folder/'session.json')
    raw, _ = archive(folder,datetime.fromisoformat(session['game']).timestamp(),['skse64'])
    rows = intervals(raw,load(folder/'arrival.json'),session['game_pid'])
    result = {row['plugin']:{k:round(row[k],3) for k in ('min_ms','observed_ms','max_ms','cpu_ms')}
              for row in rows}
    require(len(result)==len(rows), 'Duplicate SKSE dispatch')
    return result


def launcher_times(folder, row):
    """Split at the same Root Builder markers as the historical package."""
    session = load(folder/'B1/session.json')
    mo, game = (datetime.fromisoformat(session[k]) for k in ('mo','game'))
    raw = (folder/'held'/hashlib.sha256(b'logs/mo_interface.log').hexdigest()).read_bytes()
    text = raw.decode('utf8')
    require('usvfs: dll is '+row['vfs']['version']+',' in text, 'MO2 version mismatch')
    parts = launcher(text,mo,game)
    stamp, = re.findall(r'^\[([\d:. -]+) I\] .*?\[RootBuilder\] Usvfs mappings generated!',text,re.M)
    mapping = datetime.fromisoformat(stamp).replace(tzinfo=timezone.utc)
    tail = (game-mapping).total_seconds()
    require(0 <= tail <= parts['after_root'] and
            round(sum(parts.values()),3)==row['mo_to_game'], 'MO2 phase clock drift')
    return dict(parts,sha256=sha(raw),mappings_to_game=tail,
                mo_before_root=round(sum(parts[k] for k in ('startup','game_plugin','before_root')),6))


def largest_windows(first, second):
    require(first.keys()==second.keys(), 'SKSE dispatch set drift')
    def cost(name):
        return first[name]['observed_ms'] + second[name]['observed_ms']
    return {name:dict(mean_ms=round(cost(name)/2,3), C1=first[name], C2=second[name])
            for name in sorted(first, key=cost, reverse=True)[:10]}


def kid_input_order(text):
    """Hash logged inputs in sequence. This cannot recover filter evaluation order."""
    lines = [re.sub(r'^\[.*?\]\s*', '', line) for line in text.splitlines()]
    def fingerprint(rows):
        return dict(rows=len(rows), sha256=hashlib.sha256('\n'.join(rows).encode()).hexdigest())
    return dict(ini=fingerprint([line for line in lines if line.startswith('INI : ')]),
                rules=fingerprint([line for line in lines if line.startswith('[') and '_KID.ini]' in line]))


def kid_precedence(text, high_heel):
    # Same pre-index order as profile_start.py and the 38th trial's in-memory replay.
    resolved = re.findall(r'^\[[\d:]+\] \t\t(.+?) \[KYWD:[\dA-F]+\]\s*$', text, re.M)
    names = ('HighHeel', 'OCF_FeetTypeHeels_Boots')
    require(all(resolved.count(k)==1 for k in names), 'Missing or duplicate KID filter')
    positions = {name: resolved.index(name)+1 for name in names}
    delta = positions[names[0]] - positions[names[1]]
    require((delta, high_heel) in ((-1,499),(1,503)), 'KID precedence mismatch')
    return positions


def compare(root, *, factorial=False):
    order = FACTORIAL if factorial else ORDER
    prefix = 'opt2p1' if factorial else 'opt2p'
    rows = [read_run(root/(prefix+tag),tag,factorial=factorial) for tag in order]
    names={'inventory','quests','mcm','skyui','player','difficulty'}
    require(all(set(row['world'])==names for row in rows), 'Incomplete world fingerprints')
    require(all(row['vfs']['attached_nodes'][1]==rows[0]['vfs']['attached_nodes'][1]+(4 if row['tag'][0] in 'CD' else 0) for row in rows),
            'Initial child VFS node count differs')
    normalized, inputs, precedence = [], [], {}
    for row in rows:
        tag = row['tag']
        text = log(root/(prefix+tag)/'B1',KID)
        counts = distribution(text)
        if factorial:
            inputs.append(kid_input_order(text))
            precedence[tag] = kid_precedence(text, row['high_heel'])
        normalized.append({k:v for k,v in counts.items() if not k[0].startswith('HighHeel [')})
    require(all(x==normalized[0] for x in normalized), 'KID drift outside HighHeel')
    report = dict(combo=COMBO,optional=EXTRA,runs=rows, **summary(rows,factorial=factorial))
    if factorial:
        require(inputs[0]['ini']['rows']==356 and inputs[0]['rules']['rows']==7828 and
                all(x==inputs[0] for x in inputs), 'KID logged input order drift')
        report['kid_logged_inputs'] = inputs[0]
        report['kid_resolved_positions'] = precedence
        report['launcher'] = {row['tag']:launcher_times(root/(prefix+row['tag']),row) for row in rows}
        report['combined_dispatch'] = largest_windows(
            *(delivery_bounds(root/(prefix+tag)/'B1') for tag in ('C1','C2')))
    return report


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root',type=Path,default=Path('.local'))
    parser.add_argument('--output',type=Path)
    parser.add_argument('--factorial',action='store_true')
    parser.add_argument('--replay',action='store_true')
    parser.add_argument('--run',choices=FACTORIAL)
    args=parser.parse_args()
    if not args.output:
        args.output = (EVIDENCE/'revision1' if args.factorial else EVIDENCE)/'comparison.json'
    if args.run:
        require(args.factorial or args.run in ORDER, 'D requires --factorial')
        prefix = 'opt2p1' if args.factorial else 'opt2p'
        row=read_run(args.root/(prefix+args.run),args.run,capture=not args.replay,factorial=args.factorial)
        print(args.run,row['menu_s'],row['load_s'],row['vfs']['version'])
        raise SystemExit
    report=compare(args.root,factorial=args.factorial)
    data=(json.dumps(report,indent=2,sort_keys=True)+'\n').encode()
    if args.replay:
        require(args.output.read_bytes()==data,'Comparison replay differs')
        print('PASS byte-identical Beta 2 indoor comparison')
    else:
        with args.output.open('xb') as out:
            out.write(data)
    print(json.dumps(report['factorial' if args.factorial else 'abccba']))
