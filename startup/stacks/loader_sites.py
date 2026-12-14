"""Use exact sampled return positions to separate the work below startup functions.

Counts are inclusive within one group. Never add independent parents together.
No executable code is stored in the report.
"""
from pathlib import Path
from collections import Counter,defaultdict
import sys,argparse
ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT/'startup'),str(ROOT/'startup/trace'),str(ROOT)]
from stacks.families import table,decode,LIB_SHA,Functions,checksum,GAME_SHA,GAME
from stacks.critical import frames,clock,load,group,check,store,delivery

CORE=ROOT/'verification/catalogOnly'
WORK=ROOT/'verification/ghidraConnection'


def verify_reference(f,ids,sites,reference,base):
    check(sites['image']==reference['reference'] and
          reference['installed'].upper()==GAME_SHA and reference['reference']!=reference['installed'],
          'analysis identity')
    check(set(sites['groups'])==set(sites['entries'])=={str(x['id']) for x in reference['checks'] if x['match']},
          'missing entries')
    lookup={}
    for key,limits in sites['entries'].items():
        lo,hi=[int(k,16)-base for k in limits]
        check(ids.get(lo)==int(key) and f.ranges.get(lo)==hi,'runtime layout')
        seen={}
        for site,dest in sites['groups'][key].items():
            addr=int(site)
            check(lo<addr<hi and addr not in seen,'invalid or duplicate site')
            seen[addr]='indirect' if dest is None else str(ids[dest]) if dest in ids else 'other'
        lookup[int(key)]=seen
    return lookup


class Parent:
    def __init__(self,sites):
        self.sites=sites
        self.owners=defaultdict(Counter)
        self.child=defaultdict(Counter)
        self.callees=defaultdict(Counter)
        self.callers=Counter()
        self.per_site=defaultdict(Counter)
        self.identified=0
        self.exact=0

    def add(self,position,inner,owner,leaf):
        dest=self.sites.get(position)
        if dest is None:
            dest='own' if inner is None else 'unmatched'
        else:
            self.exact+=1
            self.per_site[dest][position]+=1
            if dest.isdecimal():
                self.identified+=1
            self.callees[dest][inner or 'unknown']+=1
        self.callers[dest]+=1
        self.owners[dest][owner]+=1
        self.child[dest][leaf or 'unknown']+=1

    def export(self,expected):
        check(self.callers.total()==expected and self.identified<=self.exact<=expected,'sample total')
        out=[]
        for k,n in self.callers.most_common():
            check(self.owners[k].total()==self.child[k].total()==n,'branch total')
            out.append(dict(target=k,samples=n,owners=self.owners[k].most_common(9),
                             leaves=self.child[k].most_common(8),sites=list(sorted(self.per_site[k].values(),reverse=True)),
                             next=self.callees[k].most_common(18 if k=='indirect' else 5)))
        return dict(samples=expected,matched=self.exact,named=self.identified,groups=out)


def assign(stack,resolve,keys,regions,owner):
    # A recursive call can show a parent twice. Assign the sample to the innermost occurrence.
    seen=set()
    below=None
    leaf=None
    for index,(mod,rva) in enumerate(stack):
        if mod!=GAME:
            below=mod
            continue
        key=keys.get(resolve(rva))
        if index==0:leaf=key
        if key in regions and key not in seen:
            regions[key].add(rva,below,owner,leaf)
            seen.add(key)
        below=key or 'unnamed'


def profile(folder,report,meta,func,keys,sites):
    info=load(folder/'session.json')
    tag=folder.name
    check(meta['pid']==report['pid']==info['game_pid'] and report['tag']==tag,'mixed results')
    timing=load(folder/'result.json')['timestamps']
    start,inp,end=(clock(timing[k]) for k in ('game','input','menu'))
    loader=meta['loader']
    check(loader==load(folder/'arrival.json')['tid']!=meta['main'],'thread mismatch')
    begin=delivery(folder)['rows'][0]['utc_ns']/1e9
    first=next(t for t,tid,s in frames(folder,'game',meta['pid'],inp,begin) if tid==loader)
    check(start<inp<first<begin<end,'phase boundaries')
    result={}
    sections={}
    for phase in ('pre','transition','data','dispatch'):
        selected=report['phases'][phase]['selected']
        sections[phase]={int(k):Parent(sites[int(k)]) for k in selected}
    totals=Counter()
    for t,tid,s in frames(folder,'game',meta['pid'],start,end):
        if tid!=(meta['main'] if t<first else loader):continue
        phase='pre' if t<inp else 'transition' if t<first else 'data' if t<begin else 'dispatch'
        totals[phase]+=1
        assign(s,func.resolve,keys,sections[phase],group(s))
    for phase,groups in sections.items():
        ref=report['phases'][phase]
        check(totals[phase]==ref['samples'],'out of scope samples')
        result[phase]={k:v.export(ref['selected'][str(k)]['samples']) for k,v in groups.items()}
    return dict(tag=tag,parts=result,totals=totals)


def inspect(game,library):
    check(checksum(game)==GAME_SHA and checksum(library)==LIB_SHA,'build')
    f=Functions(game)
    keys=table(decode(library.read_bytes()),f.ranges)
    sites=load(ROOT/'build/Ghidra1170/reference-sites.json')
    verified=verify_reference(f,keys,sites,load(WORK/'connection.json'),f.pe.OPTIONAL_HEADER.ImageBase)
    rows=[]
    for report in load(CORE/'critical.json')['sessions']:
        tag=report['tag']
        rows.append(profile(ROOT/'.local/catalogPartsTrial'/tag,report,load(CORE/(tag+'-critical.json')),
                            f,keys,verified))
    check([r['tag']for r in rows]==['B6','B7'],'profile selection')
    store(WORK/'sites.json',dict(site_count=sum(map(len,verified.values())),runs=rows))
    for row in rows:
        v=row['parts']['data'][13763]
        print(row['tag'],v['samples'],v['matched'],[(x['target'],x['samples'])for x in v['groups'][:7]])


if __name__=='__main__':
    p=argparse.ArgumentParser()
    for k in ('game','library'):p.add_argument(k,type=Path)
    inspect(**vars(p.parse_args()))
