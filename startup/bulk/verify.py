"""Check real scan byte comparisons and the switched native enumeration trials."""
from pathlib import Path
from statistics import mean
import re,sys
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'startup'))
from combo.compare import load,read,check
from combo.disk_report import report
from ties.verify import analyze
from records.verify import fields,store
from wait.verify import inspect as verify_wait

NAMES='tid phase mode start ns scans sources background accepted compared mismatch rejected entries unavailable index'.split()


def batches(text,pid,mode):
    tail=re.findall(r'\bSTARTUPBULKEND1 '+str(pid)+r' (\d+) (\d+)',text)
    check(len(tail)==1 and int(tail[0][0])==mode,'missing measurement end or wrong mode')
    groups=re.findall(r'\bSTARTUPBULK1 '+str(pid)+r' ([ 0-9]+)',text)
    check(len(groups)==int(tail[0][1]) and len(groups)>0,'lost measurements')
    data=[dict(zip(NAMES,map(int,line.split()),strict=True)) for line in groups]
    check(sorted(x['index'] for x in data)==list(range(len(data))),'duplicate bins')
    check(len(set((x['tid'],x['phase']) for x in data))==len(data),'duplicate tid')
    for x in data:
        check(x['mode']==mode and x['phase'] in (1,2,3),'phase or mode')
        check(0<x['scans']*6<=x['sources'] and x['background']<=x['sources'],'bad totals')
        check(x['mismatch']==0 and x['unavailable']==0,'divergence or pool failure')
        check(x['compared']==(x['accepted'] if mode==1 else 0),'audit coverage')
        check(x['accepted']+x['rejected']==(x['sources'] if mode else 0),'partial batch')
        check(x['entries']>=x['accepted'],'empty source')
    total={key:sum(item[key] for item in data) for key in NAMES[4:-1]}
    if mode:check(total['background']>0 and total['accepted']>0,'inactive pool')
    return dict(mode=mode,fast=int(mode==2),totals=total,groups=data)


def activity(path):
    pid=load(path/'session.json')['game_pid']
    rec=fields(read(path/'SkyrimStartupBulk.log'),'BulkEnd1')
    check(rec['pid']==pid and rec['ok']==1 and rec['mode'] in (0,1,2),'client error')
    result=batches(read(path/'usvfs.log'),pid,rec['mode'])
    tid=load(path/'arrival.json')['tid']
    result['loader']={k:sum(x[k] for x in result['groups'] if x['tid']==tid) for k in NAMES[4:-1]}
    return result


def inspect(path,row):
    verify_wait(path,row)
    check(row['wait']['fast']==1,'wait must be constant')
    row['bulk']=activity(path)
    print(path.name,row['bulk']['totals'])


def verify(t,out):
    tags=[p.name for p in sorted(t.glob('B?')) if (p/'result.json').exists()]
    check(len(tags)>=3,'no comparison')
    analyze(t,out,tags,'bulk',inspect,('SkyrimStartupWait.dll','SkyrimStartupBulk.dll'))
    runs=load(out/'comparison.json')['runs']
    check([r['bulk']['mode'] for r in runs]==[1]+[i%2*2 for i in range(len(tags)-1)],'wrong run order')
    store(out/'drives.json',report(t))
    runs=runs[1:]
    summary={}
    for key in ('mo_to_ready','mo_to_game','game_to_input','input_to_menu','dispatch_elapsed','dispatch_cpu','main_thread_cpu'):
        a,b=([r['seconds'][key] for r in runs if r['bulk']['mode']==i] for i in (0,2))
        summary[key]=dict(base=a,parallel=b,mean_change=round(mean(b)-mean(a),6))
    store(out/'effect.json',summary)
    print(summary['mo_to_ready'])


if __name__=='__main__':
    if len(sys.argv)==2:
        print(activity(Path(sys.argv[1]))['totals'])
    else:
        verify(ROOT/'.local/bulkTrial',ROOT/'verification/bulk')
