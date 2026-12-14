"""Trace which callbacks have a long gap after the last related CPU sample.

No waiting time is inferred without a timed experiment. A sample in the
loader is known to be on the measured path. A worker stack is only counted
when it contains the current recipient. Batches and overlapping windows
are excluded from per-recipient attribution.
"""
from pathlib import Path
from collections import Counter,defaultdict
from bisect import bisect_right
from statistics import mean
import sys,argparse
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'startup'))
from stacks.critical import frames,clock,check,load,store,delivery,validate_launch,interval
from stacks.common_ops import Resolver,classify


def scan(events,samples,loader,resolve,minimum=100):
    check(events and minimum>0 and loader>0,'input')
    end=events[-1]['utc_ns']/1e9+events[-1]['observed_ms']/1000
    cuts,labels=interval(events[0]['utc_ns']/1e9,end,events)
    owners=defaultdict(list)
    for e in events:owners[e['utc_ns']].append(e['plugin'])
    result={}
    for j,e in enumerate(events):
        if e['same_read'] or e['min_ms']<minimum:continue
        check(0<=e['min_ms']<=e['observed_ms']<=e['max_ms'] and e['cpu_ms']>=0,'timing')
        wall=e['observed_ms']
        check(j+1==len(cuts) or abs(cuts[j+1]-cuts[j]-wall/1000)<.00002,'time mismatch')
        batch=owners[e['utc_ns']]
        result[j]=dict(plugin=e['plugin'],group=batch,isolated=len(batch)==1,points=[],
                  ms=wall,cpu=e['cpu_ms'],loader=0,workers=0,
                  last_loader=None,last_worker=None,operations=Counter(),ids=set())
    for t,tid,stack in samples:
        if not cuts[0]<=t<end:continue
        j=bisect_right(cuts,t)-1
        if j not in result:continue
        r=result[j]
        v=round((t-cuts[j])*1000,3)
        if tid==loader:
            r['loader']+=1
            r['last_loader']=max(v,r['last_loader'] or 0)
        elif any(m.lower()==r['plugin'].lower() for m,_ in stack):
            r['workers']+=1
            r['last_worker']=max(v,r['last_worker'] or 0)
            r['ids'].add(tid)
            kind,_=classify(stack,resolve)
            r['operations'][kind]+=1
        else:continue
        r['points'].append(v)
    for r in result.values():
        times=sorted(r.pop('points'))
        check(len(times)==r['loader']+r['workers'],'overlap')
        if times:
            boundaries=[0,*times,max(times[-1],round(r['ms'],3))]
            delay,left,right=max((b-a,a,b)for a,b in zip(boundaries,boundaries[1:]))
            r['longest']=dict(ms=round(delay,3),begin=left,end=right)
        else:r['longest']=None
        r['threads']=len(r.pop('ids'))
        check(r['operations'].total()==r['workers'],'unaccounted workers')
        last=max((x for x in (r['last_loader'],r['last_worker']) if x is not None),default=None)
        r['tail']=round(max(0,r['ms']-last),3) if last is not None else None
    return sorted(result.values(),key=lambda r:-r['ms'])


def one(d,ref,res):
    sess=validate_launch(d)
    ev=delivery(d)['rows']
    start=ev[0]['utc_ns']/1e9
    end=ev[-1]['utc_ns']/1e9+ev[-1]['observed_ms']/1000
    a=load(d/'arrival.json')
    check(ref['pid']==sess['game_pid'] and a['tid']==ref['loader']!=ref['main'],'wrong run')
    ts=load(d/'result.json')['timestamps']
    check(clock(ts['input'])<start<end<clock(ts['menu'])+.04,'interval')
    samples=frames(d,'game',ref['pid'],start,end)
    return dict(label=d.name,pid=ref['pid'],elapsed=round(end-start,6),
                callbacks=scan(ev,samples,a['tid'],res.match))


def direct(rows):
    check(rows and all(r['rows'] for r in rows),'no rows')
    vs=[]
    batches=[Counter(e['utc_ns'] for e in r['rows'])for r in rows]
    for seq in zip(*(r['rows'] for r in rows),strict=True):
        check(len({e['plugin'] for e in seq})==1,'different order')
        if any(e['same_read']for e in seq)or min(e['min_ms'] for e in seq)<100:continue
        avg=lambda k:round(mean(e[k] for e in seq),3)
        vs.append(dict(plugin=seq[0]['plugin'],ms=avg('observed_ms'),cpu=avg('cpu_ms'),
                    clear=sum(x[e['utc_ns']]==1 for x,e in zip(batches,seq,strict=True)),
                    shortest=min(e['observed_ms']for e in seq),longest=max(e['observed_ms']for e in seq)))
    return dict(labels=[x['label'] for x in rows],listeners=round(mean(x['elapsed'] for x in rows),6),
                callbacks=sorted(vs,key=lambda r:-r['ms']))


def run(d,ref,normal,out):
    res=Resolver()
    trials=[one(d/b,load(ref/(b+'-critical.json')),res) for b in ('B6','B7')]
    measured=load(normal/'dispatch.json')
    report=load(normal/'comparison.json')
    keys=[k for k in ('comparison','ordinary') if k in report]
    check(len(keys)==1,'missing or conflicting normal group')
    labels=report[keys[0]]
    check(isinstance(labels,list) and labels and all(isinstance(x,str) for x in labels)
          and len(labels)==len(set(labels)) and not set(labels).intersection(report.get('profiled',[])),
          'invalid normal group')
    rows=[q for q in measured if q['label'] in labels]
    check([r['label']for r in rows]==labels,'missing events')
    out.parent.mkdir(exist_ok=True,parents=True)
    store(out,dict(reference=ref.name,diagnostic=trials,normal=normal.name,
                   wall=direct(rows),system=res.manifest))
    for t in trials:
        print(t['label'],[(e['plugin'],e['longest']['ms'],e['workers'])for e in t['callbacks']if
                           e['longest'] and e['longest']['ms']>70])


if __name__=='__main__':
    cli=argparse.ArgumentParser()
    for key in ('trial','profiled','normal','output'):cli.add_argument(key,type=Path)
    args=cli.parse_args()
    run(args.trial,args.profiled,args.normal,args.output)
