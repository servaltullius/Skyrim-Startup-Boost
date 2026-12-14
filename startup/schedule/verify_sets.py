"""Check actual temporary Windows process CPU sets and thread affinity separately."""
from pathlib import Path
from statistics import mean
import argparse
import sys
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'startup'))
from combo.compare import load,read,check
from combo.disk_report import report
from ties.verify import analyze
from records.verify import fields,store
from catalog.verify_integrated import inspect as integrated
from schedule.verify_placement import activity as placement
from schedule.verify_early import activity as early


def validate(info,placement,first,on):
    mask,other=info['mask'],info['other']
    choice=placement['first' if first else 'second']
    check(info['pid']==placement['pid'] and choice==info['choice'] and 0<=choice<64,'set identity')
    check(all(v>=0 for v in info.values()) and info['active']==int(on) and
          info['err']==info['expired']==info['left']==0 and info['restored']==1,'restore or activation')
    check(mask.bit_count()==2 and mask & 1<<choice and
          mask|other==placement['before'] and not (mask&other),'separation')
    check(info['room']==other.bit_count()==info['cores']*2-2 and info['cores']>=6 and
          info['assigned']==(info['room'] if on else 0),'incomplete sets')
    check(info['peer']>0,'idle sample')
    return info


def activity(d,mode):
    p=placement(d)
    check(mode in (0,1,2) and p['fast']==1 and early(d)['fast']==1,'thread placement')
    text=read(d/'SkyrimStartupPlacement.log')
    a=validate(fields(text,'StartupSet1'),p['main'],True,mode==2)
    b=validate(fields(text,'LoaderSet1'),p['main'],False,mode>0)
    return dict(mode=mode,fast=int(mode>0),start=a,load=b,placement=p)


def inspect(d,row,mode):
    integrated(d,row)
    check(row['catalog']['mode']==(1 if d.name=='B1' else 2),'unexpected catalogs')
    active=mode if d.name in ('B3','B4','B7') else 0
    x=activity(d,active)
    row['sets']=x
    m,w=x['placement']['main'],x['placement']['worker']
    row['seconds'].update(primary=m['us']/1e6,worker_life=w['life']/1e6,
        worker_cpu=(w['kernel']+w['user'])/1e6,worker_user=w['user']/1e6,
        worker_kernel=w['kernel']/1e6,worker_off_cpu=(w['life']-w['kernel']-w['user'])/1e6)
    row['idle_ratio']={k:x[k]['sibling']*x[k]['room']/x[k]['peer'] for k in ('start','load')}


def verify(t,out,mode):
    tags=[p.name for p in sorted(t.glob('B?')) if (p/'result.json').exists()]
    check(mode in (1,2) and len(tags) in (5,7) and tags==[f'B{i+1}' for i in range(len(tags))],'pair count')
    out.mkdir(exist_ok=True,parents=True)
    analyze(t,out,tags,'sets',lambda d,r:inspect(d,r,mode),
            ('SkyrimStartupWait.dll','SkyrimStartupBulk.dll','SkyrimStartupPlacement.dll','ActiveStartup.dll'),
            expected_modes=[0,0,1,1,0,0,1][:len(tags)])
    rows=load(out/'comparison.json')['runs'][1:]
    store(out/'drives.json',report(t))
    effect={}
    for k in ('mo_to_ready','mo_to_game','game_to_input','postpost_to_input','input_to_data','data_to_menu',
              'input_to_menu','dispatch_elapsed','dispatch_cpu','primary','worker_life','worker_cpu',
              'worker_off_cpu','worker_user','worker_kernel','start','load'):
        field='idle_ratio' if k in ('start','load') else 'seconds'
        a,b=([round(r[field][k],6) for r in rows if r['sets']['fast']==f] for f in (0,1))
        effect[k]=dict(base=a,sets=b,mean_change=round(mean(b)-mean(a),6))
    store(out/'effect.json',effect)
    for k in ('mo_to_ready','worker_life','worker_cpu','load'):print(k,effect[k])


if __name__=='__main__':
    cli=argparse.ArgumentParser()
    cli.add_argument('path',type=Path)
    cli.add_argument('mode',type=int)
    cli.add_argument('--out',type=Path)
    args=cli.parse_args()
    if args.out:verify(args.path,args.out,args.mode)
    else:print(activity(args.path,args.mode))
