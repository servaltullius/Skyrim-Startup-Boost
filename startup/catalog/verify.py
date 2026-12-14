"""Report coverage and exact live comparisons, preserving bitwise mismatches."""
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

NAMES='phase layout requests found accepted checked different entries used cached changed live_us copy_us'.split()
SUMMARY='done failed records lists prepared names missing skipped collect_us build_us changed_mods events error unusable'.split()


def parse(body,pid,mode):
    prefix=' '+str(pid)+' '+str(mode)+' '
    rows=re.findall(r'\bSTARTUPCAT1'+prefix+r'([0-9 ]+)',body)
    end=re.findall(r'\bSTARTUPCATEND1'+prefix+r'([0-9 ]+)',body)
    check(len(rows)==12 and len(end)==1,'catalog report')
    data=[dict(zip(NAMES,map(int,x.split()),strict=True)) for x in rows]
    summary=dict(zip(SUMMARY,map(int,end[0].split()),strict=True))
    check([(g['phase'],g['layout']) for g in data]==[(p,c) for p in (1,2,3) for c in range(4)],'ordering')
    for item in data:
        d=item
        check(d['requests']>=d['found']>=d['accepted']+d['changed'],'overshoot')
        check(d['accepted']==d['checked']+d['used'] and d['different']<=d['checked'],'invalid denominator')
        check(d['entries']>=d['accepted'] and d['entries']>=d['cached']>=d['used'],'invalid entries')
        if mode!=2:check(d['used']==d['cached']==0,'served in audit')
        if mode==0:check(d['found']==0,'unexpected activity')
    total={k:sum(r[k] for r in data) for k in NAMES[2:]}
    check(total['requests']>0,'empty run')
    if mode==2:
        check(not summary['failed'] and summary['done'] and not summary['unusable'],'invalid run')
        check(total['different']==0 and total['checked']>0 and total['used']>0,'unverified hits')
    return dict(mode=mode,fast=int(mode==2),summary=summary,groups=data,totals=total)


def activity(path):
    pid=load(path/'session.json')['game_pid']
    rec=fields(read(path/'SkyrimStartupBulk.log'),'BulkEnd1')
    check(rec['pid']==pid and rec['ok']==1,'client error')
    return parse(read(path/'usvfs.log'),pid,rec['mode'])


def inspect(path,row):
    verify_wait(path,row)
    check(row['wait']['fast']==1,'different wait condition')
    row['catalog']=activity(path)
    print(path.name,row['catalog']['totals'])


def verify(t,out):
    out.mkdir(exist_ok=True,parents=True)
    tags=[p.name for p in sorted(t.glob('B?')) if (p/'result.json').exists()]
    check(len(tags)>=1,'no recorded run')
    analyze(t,out,tags,'catalog',inspect,('SkyrimStartupWait.dll','SkyrimStartupBulk.dll'))
    runs=load(out/'comparison.json')['runs']
    check([r['catalog']['mode'] for r in runs]==[1]+[i%2*2 for i in range(len(tags)-1)],'wrong run order')
    store(out/'drives.json',report(t))
    if len(runs)<3:return
    summary={}
    for key in ('mo_to_ready','mo_to_game','game_to_input','input_to_menu','dispatch_elapsed','dispatch_cpu','main_thread_cpu'):
        a,b=([r['seconds'][key] for r in runs[1:] if r['catalog']['fast']==pick] for pick in (0,1))
        summary[key]=dict(base=a,catalog=b,mean_change=round(mean(b)-mean(a),6))
    store(out/'effect.json',summary)
    print(summary['mo_to_ready'])


if __name__=='__main__':
    if len(sys.argv)==2:
        r=activity(Path(sys.argv[1]))
        print(r['summary'])
        print(r['totals'])
        for g in r['groups']:
            if g['requests']:print(*g.values())
    elif len(sys.argv)==3:
        verify(ROOT/'.local'/sys.argv[1],ROOT/'verification'/sys.argv[2])
    else:verify(ROOT/'.local/catalogTrial',ROOT/'verification/catalog')
