"""Segment CPU samples on the verified game startup path without adding concurrent workers.
The launcher section counts its whole process. The game sections select the main
thread until handoff and the data loader afterwards. Results are counts, not timings.
"""
from pathlib import Path
from collections import Counter
from datetime import datetime
from bisect import bisect_right
import argparse
import gzip
import json
import re
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'startup'))
from combo.compare import check,load,read,graphics
from combo.full import delivery
from stacks.early import validate_launch
from records.verify import store

PHASES=('launcher','game_start','plugin_setup','before_d3d','graphics','input_setup','data','listeners')
SYSTEM={'ntdll.dll','kernelbase.dll','kernel32.dll','msvcp140.dll','msvcp140_1.dll',
        'vcruntime140.dll','vcruntime140_1.dll','ucrtbase.dll','msvcrt.dll'}
DISPLAY={'windowscodecs.dll','d3d11.dll','nvwgf2umx.dll','d3dcompiler_47.dll','dwrite.dll',
         'gdiplus.dll','dxgi.dll','d2d1.dll','dxcompiler.dll','d3d12.dll'}


def clock(t):
    return datetime.fromisoformat(t).timestamp()


def group(stack):
    # Mutually exclusive groups describe the innermost matching subsystem.
    for m,_ in stack:
        if m.startswith('usvfs'):return 'VFS'
        if m in DISPLAY or m.startswith('nvwgf'):return 'graphics'
        if m in ('fastdecompressskyrim.dll','zlib1.dll'):return 'decompression'
        if m.startswith(('tbbmalloc','mimalloc')):return 'allocation'
        if m not in SYSTEM:return m
    return stack[0][0]


def vfs(stack):
    return next((a for m,a in stack if m=='usvfs_x64.dll'),None)


def frames(path,stem,pid,begin,end):
    with gzip.open(path/(stem+'.tsv.gz'),'rt',encoding='utf8') as f:
        header=json.loads(next(f))
        check(header['pid']==pid,'wrong process')
        base=clock(header['start'])
        names=[q.lower() for q in header['modules']]
        for line in f:
            us,tid,cpu,trace=line.split('\t')
            stamp=base+int(us)/1e6
            if not begin<=stamp<end:continue
            stack=[(names[int(m)],int(x,16)) for m,x in
                   (pair.split(':',1) for pair in trace.split())]
            if stack:yield stamp,int(tid),stack


class Samples:
    def __init__(self):
        self.total=0
        self.leaf=Counter()
        self.by_group=Counter()
        self.vfs=Counter()
        self.native=Counter()
        self.whole=Counter()

    def add(self,stack):
        self.total+=1
        self.leaf[stack[0][0]]+=1
        self.by_group[group(stack)]+=1
        related=vfs(stack)
        if related is not None:self.vfs[hex(related)]+=1
        if stack[0][0]=='skyrimse.exe':self.native[hex(stack[0][1])]+=1
        self.whole.update({m for m,_ in stack})

    def report(self,deep=False):
        check(sum(self.leaf.values())==sum(self.by_group.values())==self.total,'duplicated sample')
        result=dict(samples=self.total,leaf=self.leaf.most_common(20),groups=self.by_group.most_common(25),
                    inclusive=self.whole.most_common(25),vfs_frames=sum(self.vfs.values()))
        if deep:result.update(vfs=dict(self.vfs),engine=dict(self.native))
        return result


def boundary(times,clockvalue):
    index=bisect_right(times,clockvalue)-1
    return PHASES[index] if 0<=index<len(PHASES) else None


def interval(first,last,events):
    # With SKSE batch reads several callbacks can share a timestamp. Their cost
    # cannot be attributed to one recipient in a statistical trace.
    check(0<=first<last,'callback bounds')
    cuts=[r['utc_ns']/1e9 for r in events]
    check(cuts and first==cuts[0] and sorted(cuts)==cuts and cuts[-1]<=last,'unordered callbacks')
    repeated=Counter(cuts)
    labels=[('shared' if repeated[t]>1 else r['plugin'].lower()) for t,r in zip(cuts,events)]
    return cuts,labels


def summarize(path):
    s=validate_launch(path)
    ts=load(path/'result.json')['timestamps']
    g=graphics(path,ts)
    log=read(path/'SkyrimLoadTrace.log')
    match=re.search(r'(?m)^\[.+?\]\s+\[\s*(\d+)\s*\].+SkyrimLoadTrace',log)
    check(match,'missing game thread')
    main=int(match[1])
    loader=load(path/'arrival.json')['tid']
    check(main!=loader and loader>0,'incorrect loader')
    mo,start,skse,inp,menu=(clock(ts[k]) for k in ['mo','game','skse_fcl','input','menu'])
    post=skse+g['skse_fcl_to_postpost']
    d3d=post+g['postpost_to_d3d']
    events=delivery(path)['rows']
    dispatch=events[0]['utc_ns']/1e9
    end=events[-1]['utc_ns']/1e9+events[-1]['observed_ms']/1e3
    calls,labels=interval(dispatch,menu,events)
    check(end<=menu+.04,'unexpected last callback')
    first=next((t for t,tid,_ in frames(path,'game',s['game_pid'],inp,dispatch) if tid==loader),None)
    check(first is not None,'no load thread observed')
    times=[mo,start,skse,post,d3d,inp,first,dispatch,menu]
    check(len(times)==len(PHASES)+1 and all(a<b for a,b in zip(times,times[1:])),'phase order')
    regions={key:Samples() for key in PHASES}
    parallel={key:Samples() for key in PHASES[1:]}
    owners={}
    for t,_,stack in frames(path,'launcher',s['mo_pid'],mo,start):
        regions['launcher'].add(stack)
    for t,tid,stack in frames(path,'game',s['game_pid'],start,menu):
        phase=boundary(times,t)
        if tid!=(main if t<first else loader):
            parallel[phase].add(stack)
            continue
        regions[phase].add(stack)
        if phase=='listeners':
            name=labels[bisect_right(calls,t)-1] if t<end else 'after'
            if name not in owners:owners[name]=Samples()
            owners[name].add(stack)
    check(all(v.total>0 for v in regions.values()),'empty phase')
    check(sum(o.total for o in owners.values())==regions['listeners'].total,'assignment')
    return dict(pid=s['game_pid'],main=main,loader=loader,
                times={k:round(times[i+1]-times[i],5) for i,k in enumerate(PHASES)},
                sections={k:v.report(True) for k,v in regions.items()},
                other={k:v.report() for k,v in parallel.items()},
                dispatch_tail=round(menu-end,5),
                recipients={k:v.report() for k,v in owners.items()})


def main():
    p=argparse.ArgumentParser()
    p.add_argument('path',type=Path)
    p.add_argument('--out',type=Path,required=True)
    args=p.parse_args()
    result=summarize(args.path)
    store(args.out,result)
    for k,v in result['sections'].items():
        print(k,result['times'][k],v['samples'],v['vfs_frames'],v['groups'][:3])


if __name__=='__main__':main()
