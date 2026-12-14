"""Compare CPU placement in three initialization phases with the per-thread baseline."""
import argparse
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT/'startup'),str(ROOT/'startup/trace'),str(ROOT)]
from formpages.verify import proof, PIN, prior, check, load, read, other_components, values
from branches.verify import analyze, compatibility, same_errors, store, report, diff
from schedule.verify_sets import validate, fields, placement, early

ORDER=(0,0,0,1,1,0,0,1)
BUILDS={'ActiveStartup.dll':'C89A77D0464D32269059564FD97C3070107440DF0EFA05F0EBDB3A8C1D78E906',
        'SkyrimStartupPlacement.dll':'B62E95EEBCCBE57387CE5E2F7E1CEB02B85CCD856158A72FA4396A5F997897CD'}


def check_first(info,current,on):
    check(current['fast']==1 or not on,'early placement disabled')
    if current['fast']:
        return validate(info,{**current,'first':current['choice']},True,on)
    check(info['pid']==current['pid'] and info['choice']==64 and info['restored']==1 and
          not any(v for k,v in info.items() if k not in ('pid','choice','restored')),'unexpected early mask')
    return info


def activity(d):
    j=int(d.name[1:])-1
    check(0<=j<len(ORDER) and d.name=='B'+str(j+1),'unexpected label')
    on=ORDER[j]
    p=placement(d)
    e=early(d)
    check(e['fast']==int(j>0) and p['fast']==1,'thread placement')
    msg=read(d/'SkyrimStartupPlacement.log')
    a=check_first(fields(read(d/'ActiveStartup.log'),'EarlySet1'),e,on)
    b=validate(fields(msg,'StartupSet1'),p['main'],True,on)
    c=validate(fields(msg,'LoaderSet1'),p['main'],False,on)
    check(a['pid']==b['pid']==c['pid'] and b['cores']==c['cores'] and
          (not j or b['cores']==a['cores']),'phase consistency')
    result=dict(fast=on,early=a,graphics=b,loader=c,placement=p)
    return result


def other(d):
    j=d.name=='B1'
    pages=proof(d,order=(1,)+(2,)*7)
    v=values(read(d/'usvfs.log'),pages['data']['pid'],1 if j else 2)
    return dict(branch=v,pages=pages,sets=activity(d),pool=other_components(d))


def inspect(d,r):
    prior.inspect(d,r,full_after_audit=True,local=True)
    r.update(other(d))
    p=r['sets']['placement']
    w=p['worker']
    r['seconds'].update(early_wall=r['early']['us']/1e6,primary_wall=p['main']['us']/1e6,
        loader_life=w['life']/1e6,loader_cpu=(w['kernel']+w['user'])/1e6,
        loader_user=w['user']/1e6,loader_kernel=w['kernel']/1e6)
    r['relative_idle']={}
    for k in ('early','graphics','loader'):
        v=r['sets'][k]
        if v['peer']:r['relative_idle'][k]=v['sibling']*v['room']/v['peer']


def stats(rows):
    check([r['sets']['fast'] for r in rows]==list(ORDER[2:]),'wrong pairs')
    def group(fn):
        return diff(*[[round(fn(r),6) for r in rows if r['sets']['fast']==m] for m in (0,1)])
    out={k:group(lambda r:r['seconds'][k]) for k in
         ('mo_to_ready','mo_to_game','game_to_input','input_to_data','data_to_menu',
          'early_wall','primary_wall','loader_life','loader_cpu','dispatch_cpu','dispatch_elapsed')}
    out['game_to_ready']=group(lambda r:r['seconds']['mo_to_ready']-r['seconds']['mo_to_game'])
    out['after_input']=group(lambda r:r['seconds']['input_to_data']+r['seconds']['data_to_menu'])
    for k in ('early','graphics','loader'):
        out[k+'_idle_ratio']=group(lambda r:r['relative_idle'][k])
    return out


def verify(t,out):
    tags=['B'+str(i+1) for i in range(len(ORDER))]
    out.mkdir(parents=True,exist_ok=True)
    modules=['SkyrimStartupWait.dll','SkyrimStartupBulk.dll',*BUILDS]
    analyze(t,out,tags,'sets',inspect,modules,expected_modes=ORDER)
    doc=load(out/'comparison.json')
    original=load(ROOT/'verification/formPages/comparison.json')
    check(doc['plugins']=={**original['plugins'],**BUILDS} and doc['plugins']['EngineFixes.dll']==PIN
          and doc['vfs']==original['vfs'],'unexpected module')
    check(load(t/'metadata/meta.json')==load(t/'metadata/meta-after.json'),'metadata')
    rows=doc['runs']
    check([r['mapper']['mode'] for r in rows]==['CACHE','CACHE']+['LOAD']*6,'cache states')
    doc['compatibility']=compatibility(t,rows)
    doc['pg_errors']=same_errors(t,tags)
    doc.pop('warm')
    doc['preparation']=tags[:2]
    doc['comparison']=tags[2:]
    check(rows[-1]['save']['frames']>200 and rows[-1]['navigation']['indices']==[0,1,0]
          and 'save' in rows[-1]['pages'],'interactive')
    for r in rows[1:]:
        check(r['training']['metrics']['used']==rows[0]['training']['metrics']['checked'],'predictions')
        check(r['metadata']['metadata']==rows[0]['metadata']['metadata'],'metadata count')
    effects=stats(rows[2:])
    store(out/'effect.json',effects)
    for k,v in effects.items():print(k,v['baseline_mean'],v['optimized_mean'],v['pairs'])
    store(out/'drives.json',report(t))
    store(out/'comparison.json',doc)


if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('folder',type=Path)
    p.add_argument('--out',type=Path)
    args=p.parse_args()
    d=args.folder
    if args.out:verify(d,args.out)
    else:
        prior.catalog(d.parent,d.name,prior.CACHE)
        prior.activity(d,full_after_audit=True,local=True)
        part=other(d)['sets']
        print(part['fast'],[(k,part[k]['assigned'],part[k]['restored']) for k in ('early','graphics','loader')])
