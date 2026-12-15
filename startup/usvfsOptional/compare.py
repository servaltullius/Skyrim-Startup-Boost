"""Reproduce the optional ABBA and the separate indoor pair from private run directories."""
import argparse
from datetime import datetime
import json
from pathlib import Path
import re
from statistics import mean

from startup.engine.combat import OUTDOOR, INDOOR
from startup.engine.compare_combat import timeline
from startup.oar.capture_oarfcl import replay
from startup.suite.compare_phase3 import phases
from startup.suite.compare_trials import load, require
from startup.usvfsOptional.identity import BASE, VERSION, STOCK, sha

EVIDENCE = Path(__file__).resolve().parents[2]/'verification/usvfsOptional'
ORDER = ('A1','B1','B2','A2','Ai','Bi')
FIELDS = ('mo_to_game','game_to_input','input_to_data','data_to_ready','menu_s','load_s')
COMBO = {'ActiveStartupSuite.dll':'457A8541F8E32636519C67D0EF9157959182EF31B2EC7B4BE1EDEB81DE30DAB5',
         'ActiveStartupSuite.ini':'36311CB77C7707D7829CC538798CF8FAD4C1BB8C0CF814CDA57A843DAD1451CA'}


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


def restored(folder, final_name='final.json'):
    final = load(folder/final_name)
    before = load(folder/'invariants-before.json')
    after = folder/'invariants-after.json'
    require(before == load(after) and final['snapshot_sha256'] == sha(after.read_bytes())
            and final['snapshot_unchanged'] and final['ini']['exact'] and not final['new_crashes']
            and not final['save_drift'] and final['deployment_absent']
            and not load(folder/'lock-after.json')['locked'], 'Incomplete restoration')
    require(before['saves']['count']==final['saves_count']==355 and
            sum(x['files'] for x in before['screenshots'].values())==288,'Save or screenshot count')
    require(load(folder/'stock.json') == load(folder/'restore.json') and
            {k:v['sha256'] for k,v in load(folder/'restore.json').items()} == STOCK, 'Four-file restore drift')
    caches = {k:v['before']['sha256'] for k,v in final['caches'].items()
              if v['before'] == v.get('restored', v['trial_end'])}
    require(len(caches)==2,'Cache drift')
    return dict(snapshot=final['snapshot_sha256'],caches=caches,saves=355,screenshots=288,
                exact_ini=True, locked=False, restored_four=True)


def validate_install(folder):
    ids = load(EVIDENCE/'identity.json')
    require({k:v['sha256'] for k,v in load(folder/'install.json').items()} ==
            {k:v['candidate']['sha256'] for k,v in ids.items()},'Untested candidate')


def read_run(folder, tag):
    p = folder/'B1'
    is_b = tag.startswith('B')
    deploy = load(p/'deployment.json')
    require(deploy['stock_usvfs'] is (not is_b) and deploy['stock_rootbuilder'] and deploy['payload']==COMBO,
            'Wrong arm or ComboTrial payload')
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
    live = replay(p,engine=True)
    require(live['mode']=='control' and len(live['logs'])==7 and live['kid_rows']==5786,
            'Engine options or archived log drift')
    world = load(p/'world.json')
    require(world['save']==(INDOOR if tag.endswith('i') else OUTDOOR) and world['journal_open']
            and world['journal_close'] and not world['messages'] and world['settle_s']==35, 'World readiness')
    events = timeline(load(p/'combat.json'),world)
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
                world=world['fingerprints'],logs=live['logs'],vfs=vfs,restoration=checks)


def summary(rows):
    require(tuple(row['tag'] for row in rows)==ORDER,'Expected ABBA then indoor AB')
    require(all(datetime.fromisoformat(a['end'])<datetime.fromisoformat(b['start']) for a,b in zip(rows,rows[1:])),
            'Runs overlap')
    require(all(x['restoration']==rows[0]['restoration'] for x in rows),'Baseline drift')
    result = {}
    for key in FIELDS:
        a,b,c,d = (x[key] for x in rows[:4])
        result[key] = {k:round(v,6) for k,v in dict(A=mean([a,d]),B=mean([b,c]),
                      delta=mean([b-a,c-d]),pair1=b-a,pair2=c-d).items()}
    return dict(abba=result, gap60=round(result['menu_s']['B']-60,6),gap20=round(result['menu_s']['B']-20,6),
                same_world_outdoor=all(x['world']==rows[0]['world'] for x in rows[:4]),
                same_world_indoor=rows[4]['world']==rows[5]['world'])


def compare(root):
    rows = [read_run(root/('opt2b'+tag),tag) for tag in ORDER]
    names={'inventory','quests','mcm','skyui','player','difficulty'}
    require(all(set(row['world'])==names for row in rows), 'Incomplete world fingerprints')
    require(all(row['vfs']['attached_nodes'][1]==rows[0]['vfs']['attached_nodes'][1] for row in rows),
            'Initial child VFS node count differs')
    return dict(combo=COMBO, runs=rows, **summary(rows))


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root',type=Path,default=Path('.local'))
    parser.add_argument('--output',type=Path,default=EVIDENCE/'comparison.json')
    parser.add_argument('--replay',action='store_true')
    args=parser.parse_args()
    report=compare(args.root)
    data=(json.dumps(report,indent=2,sort_keys=True)+'\n').encode()
    if args.replay:
        require(args.output.read_bytes()==data,'Comparison replay differs')
        print('PASS byte-identical ABBA + indoor replay')
    else:
        with args.output.open('xb') as out:
            out.write(data)
    print(json.dumps(report['abba']))
