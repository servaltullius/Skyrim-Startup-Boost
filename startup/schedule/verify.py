"""Check actual worker, scheduling state, CPU and end-to-end elapsed times."""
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


def validate(a,r,main,pid,loader):
    check(loader!=main and r['main']==main and a['main']==main and r['tid']==loader and
          a['pid']==r['pid']==pid,'worker identity')
    check(a['fast']==r['fast'] and r['fast'] in (0,1),'mode')
    check(a['ranked']==a['armed']==r['rank']==r['armed']==1,'unsupported worker')
    check(r['error']==0 and r['started']==r['done']==r['timing']==1,'incomplete run')
    check(r['before']==15 and r['after']==15+r['fast'],'priority mismatch')
    check(min(r['prior'],r['choice'])>=0 and max(r['prior'],r['choice'])<64 and
          r['preferred']==r['choice' if r['fast'] else 'prior'],'preferred core')
    check(0<r['user']+r['kernel']<=r['life']+150000 and r['life']<=r['wall']+150000 and r['cycles']>0,'cpu timing')
    return r


def activity(path):
    data=read(path/'SkyrimStartupSchedule.log')
    main=fields(read(path/'SkyrimStartupWait.log'),'InitWait1')['tid']
    return validate(fields(data,'Schedule0'),fields(data,'Schedule1'),main,
                    load(path/'session.json')['game_pid'],load(path/'arrival.json')['tid'])


def inspect(path,row):
    integrated(path,row)
    r=activity(path)
    check(r['fast']==(path.name in ('B3','B4','B7')),'unexpected stage')
    check(row['catalog']['mode']==(1 if path.name=='B1' else 2),'wrong baseline')
    row['scheduler']=r
    row['seconds'].update(worker_life=r['life']/1e6,worker_cpu=(r['user']+r['kernel'])/1e6,
        worker_kernel=r['kernel']/1e6,worker_user=r['user']/1e6,
        worker_off_cpu=(r['life']-r['user']-r['kernel'])/1e6)


def verify(t,out):
    out.mkdir(exist_ok=True,parents=True)
    tags=[p.name for p in sorted(t.glob('B?')) if (p/'result.json').exists()]
    check(len(tags)>=1 and len(tags)%2,'unpaired launches')
    analyze(t,out,tags,'scheduler',inspect,('SkyrimStartupWait.dll','SkyrimStartupBulk.dll','SkyrimStartupSchedule.dll'))
    runs=load(out/'comparison.json')['runs']
    store(out/'drives.json',report(t))
    if len(runs)<3:return
    summary={}
    for k in ('mo_to_ready','mo_to_menu','mo_to_game','game_to_input','input_to_menu','input_to_data',
              'data_to_menu','dispatch_cpu','worker_life','worker_cpu','worker_off_cpu','worker_kernel','worker_user'):
        a,b=([round(r['seconds'][k],6) for r in runs[1:] if r['scheduler']['fast']==pick] for pick in (0,1))
        summary[k]=dict(base=a,scheduled=b,mean_change=round(mean(b)-mean(a),6))
    store(out/'effect.json',summary)
    print(summary['mo_to_ready'],summary['worker_life'])


if __name__=='__main__':
    if len(sys.argv)==2:print(activity(Path(sys.argv[1])))
    elif len(sys.argv)==3:verify(ROOT/'.local'/sys.argv[1],ROOT/'verification'/sys.argv[2])
    else:verify(ROOT/'.local/scheduleTrial',ROOT/'verification/schedule')
