"""Check startup-only affinity before dispatch and the later placement independently."""
from pathlib import Path
from statistics import mean
import sys
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'startup'))
from combo.compare import load,read,check
from combo.disk_report import report
from ties.verify import analyze
from records.verify import fields,store
from catalog.verify_integrated import inspect as integrated
from schedule.verify_placement import activity as placement


def validate(x,p):
    check(x['stage']==x['ranked']==1 and not x['err'],'no early release')
    check(x['pid']==p['pid'] and x['tid']==p['main'],'identity')
    check(x['priority']==x['lastpriority'],'priority drift')
    check(x['before']==x['restored']==p['before']==p['restored'] and x['before'].bit_count()>=4,'restore')
    check(0<=x['choice']<64 and (1<<x['choice']) & x['before'],'processor index')
    check(x['fast'] in (0,1) and x['during']==(1<<x['choice'] if x['fast'] else x['before']),'mask')
    for i in ('start','end'):
        check(0<=x[i]<64 and 1<<x[i]&x['during'],'processor out of mask')
    check(x['init']>0 and x['cycles']>0 and 0<x['kernel']+x['user']<=x['us']+150000,'timing')
    return x


def activity(path):
    p=placement(path)
    check(p['fast']==1,'later placement')
    x=fields(read(path/'ActiveStartup.log'),'EarlyPlace1')
    return validate(x,p['main'])


def inspect(path,row):
    integrated(path,row)
    check(row['catalog']['mode']==(1 if path.name=='B1' else 2),'catalog')
    x=activity(path)
    row['placement']=placement(path)
    row['early']=x
    row['seconds'].update(early=x['us']/1e6,early_cost=(x['init']+x['us'])/1e6,
        init_cost=x['init']/1e6,early_kernel=x['kernel']/1e6,early_user=x['user']/1e6,
        early_cpu=(x['kernel']+x['user'])/1e6)


def verify(t,out):
    out.mkdir(exist_ok=True,parents=True)
    tags=[p.name for p in sorted(t.glob('B?')) if (p/'result.json').exists()]
    check(tags and len(tags)%2,'unpaired launches')
    analyze(t,out,tags,'early',inspect,('SkyrimStartupWait.dll','SkyrimStartupBulk.dll','SkyrimStartupPlacement.dll','ActiveStartup.dll'),
            expected_modes=[0,0,1,1,0,0,1][:len(tags)])
    runs=load(out/'comparison.json')['runs']
    store(out/'drives.json',report(t))
    if len(runs)<3:return
    summary={}
    for k in ('mo_to_ready','mo_to_menu','mo_to_game','game_to_input','postpost_to_input',
              'early','early_cpu','early_user','early_kernel','init_cost','early_cost','input_to_menu'):
        a,b=([round(r['seconds'][k],6) for r in runs[1:] if r['early']['fast']==flag] for flag in (0,1))
        summary[k]=dict(base=a,early=b,mean_change=round(mean(b)-mean(a),6))
    store(out/'effect.json',summary)
    print(summary['mo_to_ready'],summary['early_cost'],summary['game_to_input'])


if __name__=='__main__':
    if len(sys.argv)==2:print(activity(Path(sys.argv[1])))
    else:verify(ROOT/'.local/earlyCoreTrial',ROOT/'verification/earlyCore')
