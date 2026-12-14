"""Compare the live directory feed against full original traversal."""
from pathlib import Path
from statistics import mean
import sys,re
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'startup'))
from combo.compare import load,read,check
from combo.disk_report import report
from ties.verify import analyze
from records.verify import fields,store
from catalog.verify_integrated import inspect as integrated


def activity(path):
    log=read(path/'OpenAnimationReplacer.log')
    pid=load(path/'session.json')['game_pid']
    status=[fields(log,f'OARS{i}',False) for i in (1,2,3)]
    roots=re.findall(r'\] OARD1 (\d+) (\d+) (\d+) (\d+) (\d+) (\d+)',log)
    check(len(roots)==1 and 'OARDfallback' not in log,'root scan unavailable')
    dirs,files,count,duration,wait,order=map(int,roots[0])
    row=dict(dirs=dirs,files=files,roots=count,order=order,scan_ms=duration,wait_ms=wait)
    if status==[None]*3:return dict(fast=0,early=0,**row)
    check(all(s and s['pid']==pid for s in status),'partial worker')
    a,b,c=status
    check(a['result']==b['result']==0 and a['nodes']>0,'incomplete guard or capture')
    check(b['dirs']==b['sent']+b['invalid']+b['partial'] and b['entries']>0,'incomplete feed')
    check(c['audit']==int(path.name=='B1') and c['ok'] and
          (c['dirs'],c['files'],c['roots'],c['ms'])==(dirs,files,count,duration),'changed traversal')
    return dict(fast=1-c['audit'],early=1,summary=b,delivery=c,**row)


def inspect(path,row):
    integrated(path,row)
    g=activity(path)
    check(g['early']==(path.name in ('B1','B3','B4','B7')),'unexpected stage')
    check(row['catalog']['mode']==(1 if path.name=='B1' else 2),'wrong baseline')
    row['stream']=g
    print(path.name,g)


def verify(t,out):
    out.mkdir(exist_ok=True,parents=True)
    tags=[p.name for p in sorted(t.glob('B?')) if (p/'result.json').exists()]
    check(len(tags)>=1 and len(tags)%2,'unpaired')
    analyze(t,out,tags,'stream',inspect,('SkyrimStartupWait.dll','SkyrimStartupBulk.dll'))
    runs=load(out/'comparison.json')['runs']
    check(len({(r['stream']['order'],r['stream']['roots'],r['stream']['dirs'],r['stream']['files']) for r in runs})==1,'different roots')
    store(out/'drives.json',report(t))
    if len(runs)<3:return
    for r in runs:
        sec=r['seconds']
        sec['start_to_postpost']=sec['game_to_skse_fcl']+sec['skse_fcl_to_postpost']
        sec['postpost_to_ready']=sec['mo_to_ready']-sec['mo_to_game']-sec['start_to_postpost']
    summary={}
    for k in ('mo_to_ready','mo_to_menu','mo_to_game','game_to_input','start_to_postpost',
              'postpost_to_d3d','d3d_to_input','postpost_to_input','postpost_to_data',
              'postpost_to_ready','input_to_menu','input_to_data','data_to_menu','dispatch_cpu','replacer_creation'):
        a,b=([round(r['seconds'][k],6) for r in runs[1:] if r['stream']['fast']==pick] for pick in (0,1))
        summary[k]=dict(base=a,stream=b,mean_change=round(mean(b)-mean(a),6))
    store(out/'effect.json',summary)
    print(summary['mo_to_ready'])


if __name__=='__main__':
    if len(sys.argv)==2:print(activity(Path(sys.argv[1])))
    elif len(sys.argv)==3:verify(ROOT/'.local'/sys.argv[1],ROOT/'verification'/sys.argv[2])
    else:verify(ROOT/'.local/streamTrial',ROOT/'verification/stream')
