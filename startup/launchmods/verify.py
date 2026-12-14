"""Check inputs, order, worker evidence, Root Builder inventory and restoration."""
from pathlib import Path
import sys,argparse
ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT/'startup'),str(ROOT/'startup/trace'),str(ROOT)]
from receipt.verify import (check,analyze,prior,load,read,store,report,same_errors,segment,STAGES,
    diff,compatibility,digest,STEADY,record,receipt,ordered,parse_log,identities)
from launchmods.render import builder,RBF,INPUT
ORDER=(0,0,0,1,1,0,0,1)
MODES=(1,2,2,2,2,2,2,2)


def order_info(d,j):
    launcher=load(d/'session.json')['mo_pid']
    a=load(d.parent/'state'/f'activity-{launcher}.json')
    mode='check' if j<2 else ('try' if ORDER[j] else 'direct')
    check(a['mode']==mode and a['reuse']==bool(j>=2 and ORDER[j]) and 'fallback' not in a,'unavailable input')
    if mode=='direct':
        check(not a['compared'] and not a['checks'] and not a['reuse'],'control used shared data')
    else:
        check(a['n']>=a['enabled']>=a['count']>0 and a.get('exit_match')==True,'active order changed')
        check(a['delay']<3 and a['source']>0,'missing producer')
        if j<2:
            check(a.get('match')==True and not a['checks'] and a['compared']==a['n'],'root or activity disagreement')
        else:check(not a['compared']and 0<a['checks']<=a['n'],'no new live answers')
        pid0=load(d.parent/'B1/session.json')['mo_pid']
        base=load(d.parent/'state'/f'activity-{pid0}.json')
        check(all(base[k]==a[k]for k in ('n','enabled','count','profile','names','roots')),'activity changed')
    return dict(**a,fast=ORDER[j])


def single(d,rec=None):
    i=int(d.name[1:])-1
    old=parse_log(read(d.parent/'prior.log'))
    check(old==parse_log(read(ROOT/'.local/cellProofTrial/B8/Modex.log')),'previous receipt')
    proof=receipt(d,rec or record(d),i,modes=MODES,seeded=True)
    check(all(proof['certificate'][k]==old[k]for k in ('scope','sequence','map','samples')),'record proof')
    return dict(**ordered(d,order=STEADY),proof=proof,liveorder=order_info(d,i))


def inspect(d,r):
    prior.inspect(d,r,full_after_audit=True,local=True)
    r.update(single(d,r['records']))


def effect(rows):
    check([r['liveorder']['fast'] for r in rows]==list(ORDER[2:]),'incomplete pairs')
    def group(fn):
        return diff(*[[round(fn(r),6) for r in rows if r['liveorder']['fast']==m]for m in (0,1)])
    out={k:group(lambda r:r['seconds'][k])for k in ('mo_to_ready','dispatch_elapsed','mapping','mo_before_root','root_build','mappings_to_game')}
    for phase in STAGES:
        out['time_'+phase]=group(lambda r:r['timeline'][phase])
    out['both']=group(lambda r:r['seconds']['root_build']+r['seconds']['mapping'])
    out['game']=group(lambda r:r['seconds']['mo_to_ready']-r['seconds']['mo_to_game'])
    return out


def verify(t,out):
    out.mkdir(exist_ok=True,parents=True)
    tags=['B'+str(i+1)for i in range(8)]
    modules=['SkyrimStartupWait.dll','SkyrimStartupBulk.dll','SkyrimStartupPlacement.dll','ActiveStartup.dll']
    analyze(t,out,tags,'liveorder',inspect,modules,expected_modes=ORDER)
    doc=load(out/'comparison.json')
    identities(doc)
    check(load(t/'metadata/meta.json')==load(t/'metadata/meta-after.json'),'metadata')
    rows=doc['runs']
    check([r['mapper']['mode']for r in rows]==['CACHE','CACHE']+['LOAD']*6,'cache')
    check(len({r['shared']['stamp']for r in rows})==len({r['proof']['bound_bytes']for r in rows})==1,'corpus')
    doc.update(compatibility=compatibility(t,rows),pg_errors=same_errors(t,tags),
               preparation=tags[:2],comparison=tags[2:])
    doc.pop('warm')
    check(rows[-1]['save']['frames']>200 and rows[-1]['navigation']['indices']==[0,1,0] and
          all('save' in rows[-1][k]for k in ('pages','strings')),'save')
    for r,e in zip(rows,load(out/'dispatch.json'),strict=True):r['timeline']=segment(r,e)
    for r in rows[1:]:
        check(r['training']['metrics']['used']==rows[0]['training']['metrics']['checked'],'predictions')
        check(r['metadata']['metadata']==rows[0]['metadata']['metadata'],'metadata readback')
    rb=load(t/'participant-before.json')
    check(len(rb)==2 and rb==load(t/'participant-after.json'),'participant not restored')
    cfg=load(t/'mapper.json')
    check(RBF.name==rb[0]['name'] and rb[0]['sha256'].lower()==INPUT==cfg['original'],'source pin')
    for row in rb:check(digest(t/'participant'/row['name'])==row['sha256'],'preserved source')
    check(digest(t/'participant.py').lower()==cfg['participant'] and
          builder((t/'participant'/RBF.name).read_bytes())==(t/'participant.py').read_bytes(),'participant')
    doc['participant']=dict(source=cfg['original'],build=cfg['participant'],restored=rb)
    delta=effect(rows[2:])
    store(out/'effect.json',delta)
    store(out/'drives.json',report(t))
    store(out/'comparison.json',doc)
    for k,v in delta.items():print(k,v['baseline_mean'],v['optimized_mean'],v['pairs'])


if __name__=='__main__':
    cli=argparse.ArgumentParser()
    cli.add_argument('trial',type=Path)
    cli.add_argument('--out',type=Path)
    args=cli.parse_args()
    if args.out:verify(args.trial,args.out)
    else:
        d=args.trial
        prior.catalog(d.parent,d.name,prior.CACHE)
        prior.activity(d,full_after_audit=True,local=True)
        print(single(d)['liveorder'])
