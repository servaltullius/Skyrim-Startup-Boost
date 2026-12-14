"""Separate callback CPU from elapsed intervals, then check other workers in two CPU traces."""
import sys
import re
import gzip
import json
from bisect import bisect_right
from collections import Counter
from datetime import datetime
from pathlib import Path
from statistics import mean,median

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'startup'))
from combo.compare import check,read,load
from combo.full import delivery
from stacks.early import validate_launch
from records.verify import store


def summarize(events,labels):
    rows=[r for r in events if r['label'] in labels]
    check(len(rows)==len(labels) and {r['label'] for r in rows}==set(labels) and rows,'missing comparison')
    index=[e['plugin'].casefold() for e in rows[0]['rows']]
    check(len(set(index))==len(index) and index,'repeated module')
    totals=[]
    for run in rows:
        entries=run['rows']
        check([e['plugin'].casefold() for e in entries]==index,'listener order')
        check(all(e['cpu_ms']>=0 and e['observed_ms']>=0 for e in entries),'negative time')
        totals.append(dict(label=run['label'],elapsed=run['elapsed'],cpu=run['cpu_s'],
                           gap=round(run['elapsed']-run['cpu_s'],6)))
    per=[]
    for group in zip(*(r['rows'] for r in rows),strict=True):
        # Individual CPU counters are quantized. Preserve negative differences and do not
        # add individually rounded/clamped gaps to estimate total wait.
        wall=[e['observed_ms'] for e in group]
        cpu=[e['cpu_ms'] for e in group]
        per.append(dict(module=group[0]['plugin'],elapsed_ms=round(median(wall),3),
                        cpu_ms=round(median(cpu),3),
                        residual_ms=round(median([x-y for x,y in zip(wall,cpu)]),3)))
    return dict(runs=totals,means={k:round(mean(r[k] for r in totals),6)
                                  for k in ('elapsed','cpu','gap')},callbacks=per)


def samples(path,targets):
    s=validate_launch(path)
    main=int(re.search(r'(?m)^\[.+?\]\s+\[\s*(\d+)\s*\].+SkyrimLoadTrace',read(path/'SkyrimLoadTrace.log'))[1])
    loader=load(path/'arrival.json')['tid']
    check(main!=loader,'worker')
    items=delivery(path)['rows']
    starts=[e['utc_ns'] for e in items]
    check(all(x<=y for x,y in zip(starts,starts[1:])),'unsorted timestamps')
    end=starts[-1]+round(items[-1]['observed_ms']*1e6)
    intervals={e['plugin'].casefold():i for i,e in enumerate(items)}
    check(len(intervals)==len(items),'multiple callbacks')
    buckets={k:dict(threads=Counter(),head=Counter(),other=0,loader=0)
             for k in (m.casefold() for m in targets)}
    check(set(buckets).issubset(intervals),'callbacks not present in trace')
    with gzip.open(path/'game.tsv.gz','rt',encoding='utf8') as f:
        h=json.loads(next(f))
        check(h['pid']==s['game_pid'] and h['process'].lower()=='skyrimse.exe','trace identity')
        origin=round(datetime.fromisoformat(h['start']).timestamp()*1e9)
        mods=[x.casefold() for x in h['modules']]
        count=0
        for line in f:
            count+=1
            us,tid,cpu,stack=line.split('\t')
            ts=origin+int(us)*1000
            if not starts[0]<=ts<end or int(tid)==main:continue
            i=bisect_right(starts,ts)-1
            key=items[i]['plugin'].casefold()
            if key not in buckets:continue
            g=buckets[key]
            if int(tid)==loader:
                g['loader']+=1
                continue
            g['other']+=1
            names=[mods[int(frame.split(':')[0])] for frame in stack.split()]
            if key in names:
                g['threads'][tid]+=1
                g['head'][names[0]]+=1
        # Unresolved stacks are deliberately omitted by extract.write_trace.
        check(0<count<=h['samples'],'invalid stack count')
        print(path.name,'unresolved',h['samples']-count,'of',h['samples'])
    return {k:dict(loader_samples=g['loader'],others=g['other'],same_module=sum(g['threads'].values()),
                   observed_threads=len(g['threads']),most_common_heads=g['head'].most_common(4))
            for k,g in buckets.items()}


def report():
    baseline=ROOT/'verification/placement'
    labels=[r['label'] for r in load(baseline/'comparison.json')['runs'] if r['placement']['fast']==1]
    summary=summarize(load(baseline/'dispatch.json'),labels)
    top=sorted(summary['callbacks'],key=lambda t:-t['residual_ms'])[:6]
    summary['cpu_studies']={tag:samples(ROOT/'.local/startupCpuTrial'/tag,[k['module'] for k in top])
                            for tag in ('B3','B4')}
    target=ROOT/'verification/workload'
    target.mkdir(exist_ok=True)
    store(target/'gaps.json',summary)
    print(summary['means'])
    for rec in top:
        print(rec,[(g['same_module'],g['observed_threads']) for t in summary['cpu_studies'].values()
                   for m,g in t.items() if m==rec['module'].casefold()])


if __name__=='__main__':
    report()
