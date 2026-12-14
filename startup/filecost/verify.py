"""Attribute successes, misses and unrelated calls without retaining file names."""
import sys
from collections import defaultdict
from pathlib import Path
import re
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'startup'))
from combo.compare import check,load,read
from catalog.verify_integrated import inspect as integrated
from schedule.verify_placement import activity as placement
from ties.verify import analyze
from records.verify import store

STATUS=('unclassified','success','missing','other')
TESTED={'Open','Create','DirOpen','DirCreate','Info','Attributes','FullAttributes',
        'WinAttributes','FindFirst'}


def parse(text,pid,tid):
    hits=re.findall(r'\] CEN1 (\d+) (\d+) (\d+) (\d+) (\d+)',text)
    check(len(hits)==1,'missing session')
    process,observed,capacity,elapsed,final=map(int,hits[0])
    check(pid==process and 0<observed<=capacity and elapsed>0,'incorrect or incomplete capture')
    phases=[tuple(map(int,t)) for t in re.findall(r'\] CENPHASE (\d+) (\d+) (\d+)',text)]
    check([p for p,t,ns in phases]==list(range(4)) and phases[3][1]==tid,'phase coverage')
    main=phases[0][1]
    stamps=[ns for p,t,ns in phases]+[elapsed]
    check(0<main!=tid and all(t==main for p,t,ns in phases[:3]) and stamps[0]==0 and
          all(a<b for a,b in zip(stamps,stamps[1:])),'phase boundaries')
    groups=defaultdict(lambda:[0]*5)
    series=defaultdict(lambda:[0,0])
    seen=set()
    count=0
    for line in text.split('] CEN1 ',1)[1].splitlines()[1:]:
        f=line.split()
        check(f,'blank row')
        if f[0]=='ENDCEN1':
            check(len(f)==2 and int(f[1])==len(seen) and count==observed,'missing rows')
            break
        check(len(f)==15 and f[0]=='F','layout')
        key=tuple(f[1:8])
        check(key not in seen,'duplicate row')
        seen.add(key)
        second,outcome,phase,thread=map(int,key[:4])
        api,folder,ext=key[4:]
        check(0<=outcome<len(STATUS) and (api in TESTED)==bool(outcome),'unclassified result')
        check(0<=phase<=3 and thread>0 and 0<=second<=elapsed//10**9,'bad time or thread')
        n,ns,high,distinct,dup,repeat,unknown=map(int,f[8:])
        check(n>0 and n==distinct+dup+unknown and min(distinct,dup,unknown)>=0 and
              0<=repeat<=ns and 0<=high<=ns<=high*n and high<4294967295,'bad totals')
        if folder=='Outside':check(n==unknown,'external identity retained')
        count+=n
        role='main' if thread==main else 'load' if thread==tid else 'other'
        index=(role,api,folder,ext,STATUS[outcome])
        a=groups[index]
        for i,value in enumerate((n,ns,dup,repeat)):a[i]+=value
        a[-1]=max(a[-1],high)
        if role!='other':
            line=series[(role,second,api,STATUS[outcome])]
            line[0]+=n
            line[1]+=ns
    else:raise ValueError('missing trailer')
    by_group=[dict(role=r,api=a,folder=f,ext=e,result=o,n=n,ms=round(ns/1e6,4),
                   within_bin_dups=d,dup_ms=round(rep/1e6,4),max_ms=round(hi/1e6,4))
              for (r,a,f,e,o),(n,ns,d,rep,hi) in sorted(groups.items(),key=lambda x:-x[1][1])]
    timeline=[dict(role=r,second=s,api=a,result=o,n=n,ms=round(ns/1e6,4))
              for (r,s,a,o),(n,ns) in sorted(series.items())]
    return dict(calls=count,elapsed_s=round(elapsed/1e9,5),report_ms=round(final/1e6,3),
                phases_s=[round(k/1e9,5) for k in stamps],groups=by_group,timeline=timeline)

def activity(path):
    c=load(path/'arrival.json')
    return parse(read(path/'ActiveFileCost.log'),c['pid'],c['tid'])


def summarize(trace):
    summary={}
    for role in ('main','load','other'):
        groups=[x for x in trace['groups'] if x['role']==role]
        check(groups,'missing thread role')
        summary[role]={}
        for label in ('all',*STATUS):
            rows=[x for x in groups if label=='all' or x['result']==label]
            summary[role][label]=dict(n=sum(x['n'] for x in rows),ms=round(sum(x['ms'] for x in rows),3))
    return summary


def decompression(log):
    marker='=== FastDecompress Stats (45.0s, mode=OPTIMIZED) ==='
    check('FastDecompressSkyrim v1.4.2 mode=OPTIMIZED lazyZlibInit=on' in log and log.count(marker)==1,
          'decompressor mode or reference time')
    section=log.split(marker)[1].split('=== FastDecompress Stats')[0]
    results={}
    for label in ('form (libdeflate)','stream (zlib-ng)','stock zlib','LZ4 (BSA)'):
        m=re.findall(re.escape(label)+r':\s+(\d+) calls\s+(\d+\.\d+) MB out\s+(\d+\.\d+) ms call time',section)
        check(len(m)==1,'counters')
        n,size,us=m[0]
        results[label]=dict(calls=int(n),reported_mb=float(size),ms=float(us))
    info=re.search(r'one-shot: (\d+) attempts, (\d+) completed, (\d+) streaming fallbacks, (\d+) repeat end calls',section)
    check(info,'missing completion counters')
    calls,completed,again,repeated=map(int,info.groups())
    check(calls==completed+again and repeated==0 and completed==results['form (libdeflate)']['calls'],'partial coverage')
    return dict(snapshot_s=45,groups=results,attempts=calls,fallback=again)


def inspect(path,row):
    integrated(path,row)
    check(row['catalog']['mode']==(1 if path.name=='B1' else 2),'mode')
    row['placement']=placement(path)
    check(row['placement']['fast']==1,'placement disabled')
    data=activity(path)
    row['profile']=summarize(data)
    row['decompression']=decompression(read(path/'FastDecompressSkyrim.log'))
    store(ROOT/'verification/filecost'/(path.name+'.json'),data)
    print(path.name,data['calls'],data['report_ms'],row['profile']['main'],row['profile']['load'])


def verify():
    t=ROOT/'.local/filecostTrial'
    out=ROOT/'verification/filecost'
    out.mkdir(exist_ok=True,parents=True)
    tags=[p.name for p in sorted(t.glob('B?')) if (p/'result.json').exists()]
    check(tags==['B1','B2','B3'],'not complete')
    analyze(t,out,tags,'catalog',inspect,('SkyrimStartupWait.dll','SkyrimStartupBulk.dll',
                                         'SkyrimStartupPlacement.dll','ActiveFileCost.dll'))


if __name__=='__main__':
    if len(sys.argv)==2:print(summarize(activity(Path(sys.argv[1]))))
    else:verify()
