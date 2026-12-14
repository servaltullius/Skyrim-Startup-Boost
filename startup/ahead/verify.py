"""Verify an early read against the complete ordered result of the original parser."""
from pathlib import Path
from statistics import mean
import sys,re
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'startup'))
from combo.compare import load,read,check
from combo.disk_report import report
from ties.verify import analyze
from records.verify import fields,store
from wait.verify import inspect as verify_wait


def classify(log,mode):
    check(mode in (0,1,2),'unknown mode')
    check('] OARA0 ' not in log,'worker did not complete')
    metrics=fields(log,'OARA1',mode!=0)
    if not mode:
        check(metrics is None,'reference ran early reader')
        return dict(mode=0,fast=0)
    a=metrics
    check(a['audit']==(mode==1) and a['different']==0,'disagreement')
    check(0<a['hits']<=min(a['queries'],a['total']-a['failed']),'coverage')
    check(0<a['checks']<=a['hits'] and a['hits']==a['used']+a['checks'],'partial coverage')
    check(0<a['compared']<=a['records'],'empty verification set')
    check(0<a['hashes']<=100000 and 0<a['bytes']<=4<<30,'hash work')
    if mode==1:
        check(a['used']==0 and a['compared']==a['records'],'audit used speculation')
    else:
        check(a['first']==a['second']==a['flags']==0 and a['nodes']==a['nodes2']>0,'untrusted source')
        check(a['used']>0 and a['checks']==(a['hits']+63)//64,'unexpected reuse')
    return dict(mode=mode,fast=int(mode==2),**metrics)


def inspect(path,row,mode=None):
    verify_wait(path,row)
    check(row['wait']['fast']==1,'wait condition')
    log=read(path/'OpenAnimationReplacer.log')
    if mode is None:mode=1 if path.name=='B1' else (int(path.name[1:])%2)*2
    row['ahead']=classify(log,mode)
    timer=re.findall(r'\] \[I\]\s+Total: (\d+)ms',log)
    check(len(timer)>=3,'incomplete timing')
    row['seconds']['replacer_creation']=int(timer[0])/1000
    print(path.name,row['ahead'])


def verify(trial,out):
    t=ROOT/'.local'/trial
    out=ROOT/'verification'/out
    tags=[p.name for p in sorted(t.glob('B?')) if (p/'result.json').exists()]
    check(len(tags)>=1,'no runs')
    out.mkdir(parents=True,exist_ok=True)
    analyze(t,out,tags,'ahead',inspect,('SkyrimStartupWait.dll',))
    runs=load(out/'comparison.json')['runs']
    store(out/'drives.json',report(t))
    if len(runs)<3:return
    check(len(runs)%2==1,'unpaired')
    warm=runs[1:]
    metrics=['mo_to_ready','mo_to_game','game_to_input','input_to_menu','dispatch_elapsed',
             'dispatch_cpu','main_thread_cpu','replacer_creation','oar_listener','non_oar']
    summary={}
    for r in warm:
        sec=r['seconds']
        sec['oar_listener']=r['listeners_ms']['OpenAnimationReplacer.dll']/1000
        sec['non_oar']=sec['input_to_menu']-sec['oar_listener']
    for k in metrics:
        a,b=([round(r['seconds'][k],6) for r in warm if r['ahead']['fast']==flag] for flag in (0,1))
        summary[k]=dict(base=a,ahead=b,mean_change=round(mean(b)-mean(a),6))
    store(out/'effect.json',summary)
    print(summary['mo_to_ready'])


if __name__=='__main__':
    if len(sys.argv)==3:verify(*sys.argv[1:])
    elif len(sys.argv)==4 and sys.argv[1]=='--run':
        print(classify(read(Path(sys.argv[2])/'OpenAnimationReplacer.log'),int(sys.argv[3])))
    else:raise ValueError('trial output or --run directory mode')
