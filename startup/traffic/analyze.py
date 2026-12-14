"""Audit exact outermost MO2 API timings, keeping stack samples separate."""
from pathlib import Path
from collections import defaultdict,Counter
import json
import re
import sys

root=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(root/'startup'))
from combo.compare import load,read,check
from records.verify import store


def parse(text,expected):
    start=re.findall(r'\] FLOW1 (\d+) (\d+) (\d+) (\d+) (\d+) (\d+)',text)
    check(len(start)==1,'missing flow summary')
    pid,count,capacity,sampled,ns,cost=map(int,start[0])
    check(pid==expected and 0<count<=capacity and sampled==(count+46)//64,'flow loss')
    marks=re.findall(r'\] FLOWPHASE (\d+) (\d+) (\d+)',text)
    check([int(a) for a,*_ in marks]==list(range(4)),'no phase')
    main=int(marks[0][1])
    check(all(int(tid)==main for _,tid,_ in marks[:3]),'UI id changed')
    loader=int(marks[-1][1])
    epochs=[int(a[2]) for a in marks]+[ns]
    check(epochs==sorted(epochs) and epochs[0]==0 and ns>0,'clock')
    seen=[set(),set()]
    counted=[0,0]
    totals=defaultdict(Counter)
    operation=defaultdict(Counter)
    who=defaultdict(Counter)
    by_time=defaultdict(Counter)
    raw=defaultdict(Counter)
    paths=defaultdict(Counter)
    calls=defaultdict(Counter)
    summed=defaultdict(Counter)
    body=text.split('] FLOW1 ',1)[1].splitlines()[1:]
    for line in body:
        x=line.split()
        if x and x[0]=='ENDFLOW1':
            check([len(v) for v in seen]==list(map(int,x[1:])),'bad bins')
            break
        check(x and x[0] in ('F','S'),'invalid flow line')
        sampled_row=int(x[0]=='S')
        phase,thread=map(int,x[1:3])
        n,t,high=map(int,x[-3:])
        check(0<=phase<=3 and thread>0 and n>0 and high<=t and high<4294967295,'invalid bucket')
        key=tuple(x[1:-3])
        check(key not in seen[sampled_row],'duplicate bucket')
        seen[sampled_row].add(key)
        counted[sampled_row]+=n
        role='main' if thread==main else 'load' if thread==loader else 'other'
        if sampled_row:
            api,mod,rva=x[3:6]
            caller=f'{mod} {int(rva):x}'
            who[role][mod]+=t
            paths[role][api+' '+caller]+=t
            calls[role][api+' '+caller]+=n
        else:
            api=x[4]
            epoch=int(x[3])
            totals[role][phase]+=t
            operation[role][api]+=t
            by_time[(role,epoch)][api]+=t
            raw[role][api]+=n
            summed[thread][phase]+=t
    else:
        raise ValueError('truncated summary')
    check(counted==[count,sampled],'mismatched record counts')
    for thread,values in summed.items():
        check(sum(values.values())<=ns+10000000,'nested calls counted twice')
    def seconds(c):return {k:round(v/1e9,6) for k,v in c.most_common()}
    out=dict(pid=pid,main=main,loader=loader,operations=count,sampled=sampled,elapsed=round(ns/1e9,6),
             final_aggregation_ms=round(cost/1e6,2),boundary_s=[round(t/1e9,6) for t in epochs],roles={})
    for role in totals:
        stages={ep:seconds(by_time[role,ep]) for ep in sorted(e for r,e in by_time if r==role)}
        tops={k:dict(n=calls[role][k],sampled_ms=round(v/1e6,4)) for k,v in paths[role].most_common(50)}
        out['roles'][role]=dict(phase_s=seconds(totals[role]),api_s=seconds(operation[role]),
                               count=raw[role],total_s=round(sum(operation[role].values())/1e9,5),
                               by_half_second=stages,sampled=sampled_for(who[role]),sites=tops)
    return out


def sampled_for(counter):
    return {k:round(v/1e6,4) for k,v in counter.most_common(50)}


def report(d,output=None):
    meta=load(d/'session.json')
    doc=parse(read(d/'SkyrimStartupTraffic.log'),meta['game_pid'])
    check(doc['loader']==load(d/'arrival.json')['tid'],'wrong loader')
    print(d.name,doc['operations'],doc['sampled'],doc['final_aggregation_ms'],doc['boundary_s'])
    for role,v in doc['roles'].items():
        print(role,v['total_s'],list(v['api_s'].items())[:7],v['phase_s'])
        print(list(v['sites'].items())[:5])
    if output:store(output,doc)
    return doc


if __name__=='__main__':
    for tag in sys.argv[1:] or ('B1','B2'):
        report(root/'.local/flowTrial'/tag,root/'verification/traffic'/(tag+'.json'))
