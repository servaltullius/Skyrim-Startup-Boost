"""Partition verified primary CPU samples by actual call ancestry, never by nearest RVA."""
import argparse,sys
from pathlib import Path
from collections import Counter,defaultdict
from bisect import bisect_right
ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT/'startup'),str(ROOT)]
from stacks.critical import frames,clock,group,load,check,store,delivery
from stacks.native_coverage import decode,LIB_SHA
from stacks.report import Functions,checksum,GAME_SHA,GAME

# Function entries are identified with a unique, exact Address Library match.
# The priority list goes from the most specific child to the largest parent.
FAMILIES=(13690,13763,13760,19507,19283,18882,20455,13753,13932,13744,13743,36553)
PROFILES=('referenceLatest','referenceCompiled','referenceBranches','referencePages')


def table(symbols,functions):
    rev=defaultdict(list)
    for key,offset in symbols.items():
        if offset in functions:rev[offset].append(key)
    return {addr:ids[0] for addr,ids in rev.items() if len(ids)==1}


def assign(keys,order):
    return next((str(x) for x in order if x in keys),'other')


def data(rows,order):
    sample_count=0
    branches=defaultdict(Counter)
    spans={}
    inclusive=Counter()
    labels=Counter()
    for t,keys,top in rows:
        k=assign(keys,order)
        branches[k][top]+=1
        labels[top]+=1
        sample_count+=1
        inclusive.update(set(keys).intersection(order))
        if k not in spans:spans[k]=[t,t]
        else:spans[k]=[min(spans[k][0],t),max(spans[k][1],t)]
    check(sample_count>0 and sum(q.total() for q in branches.values())==sample_count,'coverage')
    return dict(samples=sample_count,all_modules=dict(labels.most_common()),inclusive=dict(inclusive.most_common()),
                families={k:dict(samples=v.total(),modules=dict(v.most_common()),
                                 span=round(spans[k][1]-spans[k][0],4))
                          for k,v in sorted(branches.items(),key=lambda p:-p[1].total())})


def one(f,ids,project,tag):
    path=ROOT/'.local'/(project+'Trial')/tag
    result=load(path/'result.json')
    sess=load(path/'session.json')
    hdr=load(ROOT/'verification'/project/(tag+'-critical.json'))
    events=delivery(path)['rows']
    main,loader=hdr['main'],hdr['loader']
    check(hdr['pid']==sess['game_pid'] and loader==load(path/'arrival.json')['tid'] and loader!=main,'session')
    ts=result['timestamps']
    start,inp,menu=(clock(ts[q]) for q in ('game','input','menu'))
    dispatch=events[0]['utc_ns']/1e9
    check(start<inp<dispatch<menu,'phase order')
    workers=defaultdict(list)
    primary=[]
    for t,tid,stack in frames(path,'game',hdr['pid'],start,dispatch):
        if tid==main:continue
        if tid!=loader:
            if any(m==GAME and 0x651800<=at<0x6518b1 and ids.get(f.resolve(at))==36798 for m,at in stack):
                workers[tid].append(t)
            continue
        check(inp<=t,'loader before input')
        hits=set(ids.get(f.resolve(at)) for m,at in stack if m==GAME)
        primary.append((t-start,hits,group(stack)))
    check(len(workers)==1,'unidentified startup worker')
    tid,samps=next(iter(workers.items()))
    times=dict(samples=len(samps),thread=tid,first_input=round(samps[0]-inp,5),
               last_input=round(samps[-1]-inp,5),span=round(samps[-1]-samps[0],5),
               leading_to_loader=round(primary[0][0]+start-samps[-1],5))
    x=data(primary,FAMILIES)
    check(x['samples']==hdr['sections']['data']['samples'],'scope')
    check(all(x['all_modules'][k]==n for k,n in hdr['sections']['data']['groups']),'module classification')
    return dict(pid=hdr['pid'],worker=times,loader=loader,
                before_first_event=round(dispatch-(primary[0][0]+start),5),data=x)


def main():
    p=argparse.ArgumentParser()
    p.add_argument('game',type=Path)
    p.add_argument('library',type=Path)
    p.add_argument('output',type=Path)
    a=p.parse_args()
    check(checksum(a.game)==GAME_SHA and checksum(a.library)==LIB_SHA,'build')
    f=Functions(a.game)
    symbols=decode(a.library.read_bytes())
    ids=table(symbols,f.ranges)
    check(set(FAMILIES).union({36798})<=set(ids.values()) and f.ranges[symbols[36798]]==0x6518b1,
          'unverified entry')
    results={}
    for name in PROFILES:
        for tag in ('B6','B7'):
            if not (ROOT/'verification'/name/(tag+'-critical.json')).is_file():
                print('missing independent critical report',name,tag)
                continue
            key=name+'-'+tag
            r=one(f,ids,name,tag)
            results[key]=r
            print(key,r['worker']['samples'],r['worker']['span'],r['data']['samples'],
                  [(s,v['samples']) for s,v in list(r['data']['families'].items())[:4]])
    check(len(results)>=2 and 'referencePages-B6' in results and 'referencePages-B7' in results,'reference')
    a.output.parent.mkdir(exist_ok=True,parents=True)
    store(a.output,dict(image=GAME_SHA,library=LIB_SHA,order=FAMILIES,rows=results))


if __name__=='__main__':main()
