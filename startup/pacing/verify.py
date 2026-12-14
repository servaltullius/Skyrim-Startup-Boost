"""Summarize the rendering thread independently from the elapsed launch and the loader."""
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
from schedule.verify import activity as scheduler


def validate(start,end,schedule):
    check(start['pid']==end['pid']==schedule['pid'] and start['main']==end['main']==schedule['main'],'identity')
    check(end['tid']>0 and end['tid'] not in (schedule['tid'],schedule['main']),'different render thread')
    check(start['armed']==start['timer']==end['armed']==end['timer']==1,'unsupported build')
    check(end['fast']==start['fast'] and end['fast'] in (0,1),'mode')
    check(end['calls']>0 and end['sleeps']==end['calls']*end['fast'] and
          end['failed']==end['other']==0 and end['slow']<=end['sleeps'],'timer error or changed thread')
    check(0<=end['cpu']<=end['wall']+100000 and end['wall']>1000000,'cpu timing')
    return end


def activity(path):
    worker=scheduler(path)
    data=read(path/'SkyrimStartupPacing.log')
    return validate(fields(data,'Pace0'),fields(data,'Pace1'),worker)


def inspect(path,row):
    integrated(path,row)
    worker=scheduler(path)
    r=activity(path)
    check(worker['fast']==0 and r['fast']==(path.name in ('B3','B4','B7')),'experiment order')
    check(row['catalog']['mode']==(1 if path.name=='B1' else 2),'wrong baseline')
    row['pacing']=r
    row['worker']=worker
    row['seconds'].update(render_cpu=r['cpu']/1e6,render_elapsed=r['wall']/1e6,
        worker_life=worker['life']/1e6,worker_cpu=(worker['user']+worker['kernel'])/1e6,
        worker_kernel=worker['kernel']/1e6,worker_user=worker['user']/1e6)


def verify(t,out):
    out.mkdir(exist_ok=True,parents=True)
    tags=[p.name for p in sorted(t.glob('B?')) if (p/'result.json').exists()]
    check(len(tags)>=1 and len(tags)%2,'unpaired launches')
    analyze(t,out,tags,'pacing',inspect,('SkyrimStartupWait.dll','SkyrimStartupBulk.dll',
                                        'SkyrimStartupSchedule.dll','SkyrimStartupPacing.dll'))
    runs=load(out/'comparison.json')['runs']
    store(out/'drives.json',report(t))
    if len(runs)<3:return
    summary={}
    for k in ('mo_to_ready','mo_to_menu','mo_to_game','game_to_input','input_to_menu','input_to_data',
              'data_to_menu','dispatch_cpu','render_cpu','render_elapsed','worker_life','worker_cpu','worker_kernel','worker_user'):
        a,b=([round(r['seconds'][k],6) for r in runs[1:] if r['pacing']['fast']==pick] for pick in (0,1))
        summary[k]=dict(base=a,delayed=b,mean_change=round(mean(b)-mean(a),6))
    store(out/'effect.json',summary)
    print(summary['mo_to_ready'],summary['render_cpu'])


if __name__=='__main__':
    if len(sys.argv)==2:print(activity(Path(sys.argv[1])))
    elif len(sys.argv)==3:verify(ROOT/'.local'/sys.argv[1],ROOT/'verification'/sys.argv[2])
    else:verify(ROOT/'.local/frameTrial',ROOT/'verification/pacing')
