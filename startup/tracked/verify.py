"""Read the per-process path decisions without retaining the user's file names."""
from pathlib import Path
from statistics import mean
import re
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'startup'))
from combo.compare import load,read,check
from combo.disk_report import report
from ties.verify import analyze
from records.verify import fields,store
from wait.verify import inspect as verify_wait

NAMES=('phase api total conflict deleted unmapped source_reject directory ascii '
       'utf8 negative other_target eligible checked difference used').split()


def decisions(text,pid,mode):
    final=re.findall(r'\bSTARTUPTRACKEND1 '+str(pid)+r' (\d+) (\d+)',text)
    check(mode in (0,1,2) and final==[(str(mode),'0')],'failed or missing client')
    lines=re.findall(r'\bSTARTUPTRACK1 '+str(pid)+' '+str(mode)+r' ([0-9 ]+)',text)
    check(len(lines)==12,'missing phase records')
    data=[dict(zip(NAMES,map(int,line.split()),strict=True)) for line in lines]
    check([(g['phase'],g['api']) for g in data]==[(s,a) for s in (1,2,3) for a in range(4)],'wrong order')
    for g in data:
        check(g['difference']==0 and g['negative']==0,'unmatched')
        check(g['eligible']+g['conflict']<=g['deleted']<=g['total'],'invalid denominator')
        check(g['ascii']+g['utf8']==g['eligible'],'path type coverage')
        if mode==2:
            check(g['checked']<=g['eligible'] and (not g['eligible'] or g['checked']>0),'missing probes')
        else:
            check(g['checked']==(g['eligible'] if mode==1 else 0),'partial audit')
        check(g['used']==(g['eligible'] if mode==2 else 0),'mode not respected')
        check(mode!=0 or g['eligible']==0,'control changed')
    totals={key:sum(x[key] for x in data) for key in NAMES[2:]}
    check(totals['total']>0 and totals['deleted']>0,'no activity')
    check(not mode or totals['eligible']>0,'inactive experiment')
    return dict(mode=mode,fast=int(mode==2),totals=totals,groups=data)


def activity(path):
    pid=load(path/'session.json')['game_pid']
    rec=fields(read(path/'SkyrimStartupPaths.log'),'PathsEnd1')
    check(rec['pid']==pid and rec['ok']==1,'client error')
    return decisions(read(path/'usvfs.log'),pid,rec['mode'])


def inspect(path,row):
    verify_wait(path,row)
    check(row['wait']['fast']==1,'different wait condition')
    row['tracked']=activity(path)
    print(path.name,row['tracked']['totals'])


def verify(t,out):
    tags=[p.name for p in sorted(t.glob('B?')) if (p/'result.json').exists()]
    check(len(tags)>=1,'no recorded run')
    analyze(t,out,tags,'tracked',inspect,('SkyrimStartupWait.dll','SkyrimStartupPaths.dll'))
    runs=load(out/'comparison.json')['runs']
    check([r['tracked']['mode'] for r in runs]==[1]+[i%2*2 for i in range(len(tags)-1)],'wrong run order')
    store(out/'drives.json',report(t))
    if len(runs)<3:return
    summary={}
    for key in ('mo_to_ready','mo_to_game','game_to_input','input_to_menu','dispatch_elapsed','dispatch_cpu','main_thread_cpu'):
        a,b=([r['seconds'][key] for r in runs[1:] if r['tracked']['fast']==pick] for pick in (0,1))
        summary[key]=dict(base=a,routed=b,mean_change=round(mean(b)-mean(a),6))
    store(out/'effect.json',summary)
    print(summary['mo_to_ready'])


if __name__=='__main__':
    if len(sys.argv)==2:
        print(activity(Path(sys.argv[1]))['totals'])
    else:
        verify(ROOT/'.local/trackedTrial',ROOT/'verification/tracked')
