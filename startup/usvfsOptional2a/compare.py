"""Rebuild four Beta 2 + USVFS trials from private DevBench and USVFS logs."""
import argparse
from datetime import datetime
import json
from pathlib import Path
import re
from statistics import mean

from startup.engine.combat import INDOOR
from startup.engine.compare_combat import timeline
from startup.oar.capture_oarfcl import KID, summarize, encode
from startup.oar.compare_oarfcl import check_content
from startup.suite.compare_beta2 import caches
from startup.usvfsOptional.compare import restored
from startup.suite.compare_phase3 import phases
from startup.suite.compare_trials import distribution, load, log, require
from startup.usvfsOptional2a.identity import BASE, VERSION, sha

EVIDENCE = Path(__file__).resolve().parents[2]/'verification/usvfsOptional2a'
ORDER = ('A1','B1','B2','A2')
FIELDS = ('mo_to_game','game_to_input','input_to_data','data_to_ready','menu_s','load_s')
COMBO = {'ActiveStartupSuite.dll':'A9C031FA4F7F9F32D3C90F73F7F833BF525B9EDDD955137BFE6F4ABCC5CFD6E9',
         'ActiveStartupSuite.ini':'49D232FD9EDC3E04052A284FB686E2EF223ABD382861B31D9B2FF7D64DD96AB2'}


def vfs_log(raw, mo, child, candidate):
    text = raw.decode('utf8','replace')
    version = VERSION if candidate else BASE
    loaded = re.findall(r'^usvfs dll (\S+) initialized in process (\d+)\s*$',text,re.M)
    require({v for v,_ in loaded} == {version} and {mo, child} <= {int(pid) for _,pid in loaded},
            'Wrong VFS process or version')
    require(f'inithooks in process {child} successful' in text, 'Child VFS initialization failed')
    attached = re.findall(r'attached to mod_organizer_instance_\d+ with (\d+) nodes, size ([0-9,]+) B',text)
    require(attached and attached[0] == ('1','4,194,304') and len(attached)>1, 'Missing VFS tree')
    failures = [l for l in text.splitlines() if 'failed' in l.lower()]
    probes = sum('SkyrimDiag_write_probe_' in l and l.endswith('0xc000000f') for l in failures)
    require(len(failures)==probes, 'Review unexpected VFS failure')
    return dict(sha256=sha(raw), version=version, attached_nodes=[int(n) for n,_ in attached],
                process_count=len(loaded), probe_misses=probes)


def validate_install(folder):
    ids = load(EVIDENCE/'identity.json')
    require({k:v['sha256'] for k,v in load(folder/'install.json').items()} ==
            {k:v['candidate']['sha256'] for k,v in ids.items()},'Untested candidate')


def verify_kid(live, counts):
    # Match the full distribution (summarize) AND the corresponding released
    # index. The two historical masks differ in just the HighHeel count.
    high_heel, = [n for key,n,total in counts if key.startswith('HighHeel [') and total==24607]
    refs = load(EVIDENCE.parent/'suiteBeta2/comparison.json')['runs']
    require(any(r['tag'] in ('Cold','B1') and high_heel==r['high_heel']
                and live['kid_matches']==r['live']['kid_matches']
                and live['index']==r['live']['index'] for r in refs), 'Unknown KID distribution or index')
    return high_heel


def verify_indoor(world):
    # world_diff is relative to suiteQueryRef1 (outdoors). Compare all six
    # fingerprints against the committed Save120 reference instead.
    reference, = [r for r in load(EVIDENCE.parent/'suiteBeta2/comparison.json')['runs'] if r['tag']=='B1']
    require(reference['save']=='Save120 / Dragonsreach' and len(reference['fingerprints'])==6
            and world['fingerprints']==reference['fingerprints'], 'Save120 fingerprint drift')


def read_run(folder, tag, capture=False):
    p = folder/'B1'
    is_b = tag.startswith('B')
    deploy = load(p/'deployment.json')
    require(deploy['stock_usvfs'] is (not is_b) and deploy['stock_rootbuilder'] and deploy['payload']==COMBO,
            'Wrong arm or Beta 2 payload')
    if is_b:
        validate_install(folder)
    else:
        require(not (folder/'install.json').exists(),'Unexpected replacement in A')
    checks = restored(folder)
    removed = load(p/'restore.json')['deployment']
    require(all(x['in_recycle_bin'] for x in removed)
            and sorted(x['sha256'] for x in removed)==sorted(COMBO.values()),'SKSE deployment recovery')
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
    vfs = vfs_log((p/'usvfs.log').read_bytes(),session['mo_pid'],session['game_pid'],is_b)
    # The release parser uses B1 to select the 16-module RC in both VFS arms.
    live = summarize(p,release='B1')
    require(live['logs']==load(p/'hashes.json'), 'Log archive drift')
    if capture and not (p/'live.json').exists():
        with (p/'live.json').open('xb') as output:
            output.write(encode(live))
    require(encode(live)==(p/'live.json').read_bytes(),'Non-deterministic log replay')
    checks['cell_offsets'], _ = caches(folder,False)
    audit = load(folder/'restored.json')
    require(not audit['added'] and not audit['changed'], 'Extended audit drift')
    require(live['mode']=='fast' and len(live['logs'])==7 and live['kid_rows']==5786,
            'Release options or archived log drift')
    high_heel = verify_kid(live,distribution(log(p,KID)))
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
    return dict(tag=tag,start=session['mo'],end=final['time'],background_cores=cpu['background_cores'],
                preflight_cores=[s['background_cores'] for s in load(p/'bgload-history.json')['samples']],
                ready_cores=load(p/'bgload-ready.json')['background_cores'],
                **split,menu_s=timing['mo_to_ready_sec'],load_s=world['load_s'],
                combat_samples=events['combat_samples'],hostile_samples=events['hostile_samples'],
                world=world['fingerprints'],journal=[world['journal_open'],world['journal_close']],
                settle_s=world['settle_s'],high_heel=high_heel,live=live,vfs=vfs,restoration=checks)


def summary(rows):
    require(tuple(row['tag'] for row in rows)==ORDER,'Expected ABBA')
    require(all(datetime.fromisoformat(a['end'])<datetime.fromisoformat(b['start']) for a,b in zip(rows,rows[1:])),
            'Runs overlap')
    require(all(x['restoration']==rows[0]['restoration'] for x in rows),'Baseline drift')
    result = {}
    for key in FIELDS:
        a,b,c,d = (x[key] for x in rows[:4])
        result[key] = {k:round(v,6) for k,v in dict(A=mean([a,d]),B=mean([b,c]),
                      delta=mean([b-a,c-d]),pair1=b-a,pair2=c-d).items()}
    for row in rows:
        require(row['world']==rows[0]['world'], 'World fingerprint drift')
        check_content(rows[0]['live'],row['live'])
    identical = all(rows[0]['live']['kid_matches']==row['live']['kid_matches'] for row in rows)
    return dict(abba=result,gap60=round(result['menu_s']['B']-60,6),
                save='Save120 / Dragonsreach',same_world_indoor=True,kid_identical_across_runs=identical)


def compare(root):
    rows = [read_run(root/('opt2a'+tag),tag) for tag in ORDER]
    names={'inventory','quests','mcm','skyui','player','difficulty'}
    require(all(set(row['world'])==names for row in rows), 'Incomplete world fingerprints')
    require(all(row['vfs']['attached_nodes'][1]==rows[0]['vfs']['attached_nodes'][1] for row in rows),
            'Initial child VFS node count differs')
    normalized = []
    for tag in ORDER:
        counts = distribution(log(root/('opt2a'+tag)/'B1',KID))
        normalized.append({k:v for k,v in counts.items() if not k[0].startswith('HighHeel [')})
    require(all(x==normalized[0] for x in normalized), 'KID drift outside HighHeel')
    return dict(combo=COMBO, runs=rows, **summary(rows))


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root',type=Path,default=Path('.local'))
    parser.add_argument('--output',type=Path,default=EVIDENCE/'comparison.json')
    parser.add_argument('--replay',action='store_true')
    parser.add_argument('--run',choices=ORDER)
    args=parser.parse_args()
    if args.run:
        row=read_run(args.root/('opt2a'+args.run),args.run,capture=not args.replay)
        print(args.run,row['menu_s'],row['load_s'],row['vfs']['version'])
        raise SystemExit
    report=compare(args.root)
    data=(json.dumps(report,indent=2,sort_keys=True)+'\n').encode()
    if args.replay:
        require(args.output.read_bytes()==data,'Comparison replay differs')
        print('PASS byte-identical Beta 2 indoor ABBA')
    else:
        with args.output.open('xb') as out:
            out.write(data)
    print(json.dumps(report['abba']))
