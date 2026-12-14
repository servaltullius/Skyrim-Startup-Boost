"""Compare common startup paths using CPU traces and independent elapsed boundaries.

Reads prior measurements only. A callback interval describes simultaneous activity,
not a causal edge to any worker. CPU samples and wall times stay in separate fields.
"""
from bisect import bisect_right
from collections import Counter,defaultdict
from pathlib import Path
import argparse,re,sys

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/'startup'),str(ROOT/'startup/trace')]
from stacks.critical import (clock,delivery,frames,group,check,load,read,store,interval,
                             graphics,validate_launch)
from stacks.early import extract
from stacks.common_ops import Resolver,classify,RUNTIME
from stacks.families import Functions,GAME,GAME_SHA,checksum,table,decode,LIB_SHA

SECTIONS=('launcher','initial','plugins','before_d3d','d3d','input','records','callbacks','tail')
ALLOCATORS=('tbbmalloc','mimalloc','libmimalloc')
VFS='usvfs_x64.dll'


def corroborate(sources):
    """Any available startup logs must identify a single main thread."""
    ids={}
    for name,line in sources.items():
        match=re.search(r'\[\s*(\d+)\s*\]\s+\[I\]',line)
        if match:ids[name]=int(match[1])
    check(len(ids)>=2 and len(set(ids.values()))==1 and min(ids.values())>0,'startup thread disagreement')
    return next(iter(ids.values())),sorted(ids)


def origin(stack):
    """Nearest module outside OS, VFS, engine and heap. Never infer from another thread."""
    for mod,_ in stack:
        if mod in RUNTIME or mod in (VFS,GAME) or mod.startswith(ALLOCATORS):continue
        return mod
    return 'unknown'


def top(counter,n=12):
    return dict(counter.most_common(n))


class Counts:
    def __init__(self):
        self.samples=0
        self.leaf=Counter()
        self.group=Counter()
        self.operations=Counter()
        self.native=Counter()
        self.caller=Counter()
        self.ops=defaultdict(Counter)
        self.modules=Counter()

    def add(self,stack,op,caller,service):
        self.samples+=1
        self.leaf[stack[0][0]]+=1
        self.group[group(stack)]+=1
        self.operations[op]+=1
        self.ops[op][caller]+=1
        self.caller[caller]+=1
        self.modules.update({m for m,_ in stack})
        if service:self.native[service]+=1

    def report(self):
        check(self.samples==self.leaf.total()==self.group.total()==self.operations.total()
              ==self.caller.total(),'double counted')
        return dict(samples=self.samples,leaf=top(self.leaf,22),groups=top(self.group,25),
                    operations=top(self.operations,32),origins=top(self.caller),native=top(self.native,30),
                    inclusive=top(self.modules,18),
                    callsites={k:top(self.ops[k],6) for k in self.operations if self.operations[k]>=20})


def separate(stack,lookup,native):
    op,_=classify(stack,lookup)
    mod=next((m for m,_ in stack if m not in RUNTIME),None)
    if op=='unclassified':
        if not mod:op='runtime'
        elif mod==GAME:op='game'
        elif mod==VFS:op='virtual_file_system'
        elif mod.startswith(ALLOCATORS):op='allocator'
        else:op='module'
    service=None
    if mod==GAME:
        address=next(at for m,at in stack if m==GAME)
        service=native(address)
    return op,origin(stack),service


def windows(rows,menu):
    start=rows[0]['utc_ns']/1e9
    cuts,names=interval(start,menu,rows)
    end=cuts[-1]+rows[-1]['observed_ms']/1000
    check(start<end<=menu+.04,'notification timing')
    return cuts,names,end


class Windows:
    """One interval ends at the next distinct log mark. Retain every batch member."""
    def __init__(self,rows,menu):
        self.cuts,_,self.end=windows(rows,menu)
        self.names=defaultdict(list)
        self.items={}
        for i,(r,stamp) in enumerate(zip(rows,self.cuts,strict=True)):
            self.names[stamp].append(r['plugin'].lower())
            if r['min_ms']<100 or r['same_read']:continue
            finish=self.cuts[i+1] if i+1<len(self.cuts) else self.end
            check(abs((finish-stamp)*1000-r['observed_ms'])<.02 and
                  0<r['min_ms']<=r['observed_ms']<=r['max_ms'],'invalid window')
            self.items[i]=dict(last=r['plugin'].lower(),batch=list(self.names[stamp]),
                ms=round(r['observed_ms'],3),cpu_ms=r['cpu_ms'],loader=Counter(),
                matched=Counter(),workers=Counter(),others=Counter(),operations=Counter())

    def add(self,t,active,stack,op):
        if t<self.cuts[0] or t>=self.end:return
        row=self.items.get(bisect_right(self.cuts,t)-1)
        if not row:return
        g=group(stack)
        if active:
            row['loader'][g]+=1
            row['operations'][op]+=1
        if any(m==row['last'] for m,_ in stack):
            row['matched' if active else 'workers'][g]+=1
        elif not active:
            row['others'][g]+=1

    def report(self):
        answer=[]
        for r in sorted(self.items.values(),key=lambda x:-x['ms']):
            check(r['loader'].total()==r['operations'].total() and
                  r['matched']<=r['loader'],'window overlap')
            row=dict(r)
            for kind in ('loader','workers','others','matched','operations'):
                row[kind]=dict(samples=r[kind].total(),leaders=top(r[kind]))
            answer.append(row)
        return answer


def analyze(path,game,library):
    session=validate_launch(path)
    pid=session['game_pid']
    ts=load(path/'result.json')['timestamps']
    main,proof=corroborate({name:read(path/name).splitlines()[0] for name in
        ('SkyrimLoadTrace.log','OpenAnimationReplacer.log','zzzz_TypeMode.log','CRDW.log')
        if (path/name).exists()})
    a=load(path/'arrival.json')
    loader=a['tid']
    check(a['pid']==pid and loader>0 and main!=loader,'unexpected loader')
    event=delivery(path)
    rows=event['rows']
    mo,start,skse,inp,menu=(clock(ts[k]) for k in ('mo','game','skse_fcl','input','menu'))
    cuts,names,end=windows(rows,menu)
    batches=Windows(rows,menu)
    first=next(t for t,tid,_ in frames(path,'game',pid,inp,cuts[0]) if tid==loader)
    g=graphics(path,ts)
    post=skse+g['skse_fcl_to_postpost']
    d3d=post+g['postpost_to_d3d']
    times=[mo,start,skse,post,d3d,inp,first,cuts[0],min(end,menu),menu]
    check(all(x<y for x,y in zip(times[:-2],times[1:-1])) and times[-2]<=times[-1],'startup boundaries')
    check(checksum(game)==GAME_SHA and checksum(library)==LIB_SHA,'different native inputs')
    fn=Functions(game)
    ids=table(decode(library.read_bytes()),fn.ranges)
    def native(addr):
        base=fn.resolve(addr)
        if base is None:return 'unresolved'
        return str(ids[base]) if base in ids else 'rva:'+hex(base)
    resolver=Resolver()
    primary=defaultdict(Counts)
    concurrent=defaultdict(Counts)
    owners=defaultdict(Counts)
    background=defaultdict(Counts)
    ops=defaultdict(Counter)
    calls=defaultdict(Counter)
    sections=defaultdict(Counter)
    tids=defaultdict(Counter)
    for _,tid,stack in frames(path,'launcher',session['mo_pid'],mo,start):
        primary['launcher'].add(stack,*separate(stack,resolver.match,native))
        tids['launcher'][tid]+=1
    for t,tid,stack in frames(path,'game',pid,start,menu):
        section=SECTIONS[bisect_right(times,t)-1]
        active=tid==(main if t<first else loader)
        phase=primary if active else concurrent
        op,caller,service=separate(stack,resolver.match,native)
        phase[section].add(stack,op,caller,service)
        tids[section][tid]+=1
        if active and service:sections[service][section]+=1
        if section!='callbacks':continue
        batches.add(t,active,stack,op)
        label=names[bisect_right(cuts,t)-1]
        (owners if active else background)[label].add(stack,op,caller,service)
        if active:
            ops[op][label]+=1
            if service:calls[service][label]+=1
    for table_,groups in ((primary,owners),(concurrent,background)):
        check(sum(c.samples for c in groups.values())==table_['callbacks'].samples,'row coverage')
    check(all(primary[q].samples for q in SECTIONS[:-1]),'missing section')
    check(not any(v['mtime']>mo for v in resolver.manifest.values()),'runtime changed')
    def report(d):
        return {k:v.report() for k,v in sorted(d.items(),key=lambda p:-p[1].samples)}
    def multiple(d):
        return {k:dict(samples=v.total(),leaders=top(v,12),beyond_first=v.total()-max(v.values()))
                for k,v in sorted(d.items(),key=lambda p:-p[1].total()) if v.total()>=12}
    return dict(tag=path.name,pid=pid,main=main,loader=loader,corroboration=proof,
        wall={k:round(times[i+1]-times[i],6) for i,k in enumerate(SECTIONS)},
        callbacks=dict(seconds=event['elapsed'],thread_cpu=event['cpu_s'],
                       largest=sorted(rows,key=lambda r:-r['observed_ms'])[:30]),
        intervals=batches.report(),primary=report(primary),concurrent=report(concurrent),recipients=report(owners),
        same_window_other_threads=report(background),operations=multiple(ops),
        native_callbacks=multiple(calls),native=multiple(sections),
        busiest={k:top(v,10) for k,v in tids.items()},runtime=resolver.manifest)


def main():
    p=argparse.ArgumentParser()
    p.add_argument('folder',type=Path)
    p.add_argument('game',type=Path)
    p.add_argument('library',type=Path)
    p.add_argument('out',type=Path)
    args=p.parse_args()
    path=args.folder
    if not (path/'game.tsv.gz').exists():extract(path)
    result=analyze(path,args.game,args.library)
    store(args.out,result)
    print(path.name,result['wall'])
    print('primary',result['primary']['callbacks']['operations'])
    print('concurrent',result['concurrent']['callbacks']['operations'])


if __name__=='__main__':main()
