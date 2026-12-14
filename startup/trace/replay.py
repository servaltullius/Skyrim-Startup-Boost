"""Reconstruct startup intervals using only the previous run's saved logs."""
import argparse
import json
from pathlib import Path

from report import ROOT, run, nanos
from pulses import concentration
from metrics import MS, parse, require
from early import samples
from profile_start import read
from datetime import datetime, timedelta


def inside(points, begin, end, tid):
    """Never attribute a sample crossing an endpoint to the measured call."""
    rows = [v for v in points if begin <= v['time'] <= end]
    require(len(rows)>=2 and all(tid in v['threads'] for v in rows), 'Insufficient interior samples')
    a,b=rows[0],rows[-1]
    seconds=(b['time']-a['time']).total_seconds()
    cpu=b['threads'][tid]-a['threads'][tid]
    require(seconds>0 and 0<=cpu<=seconds+.05 and b['reads']>=a['reads'] and b['size']>=a['size'],
            'Inconsistent interior counters')
    return dict(samples=len(rows), elapsed_s=seconds, cpu_s=round(cpu,6), cpu_pct=round(cpu/seconds*100,2),
                discarded_left_s=(a['time']-begin).total_seconds(),
                discarded_right_s=(end-b['time']).total_seconds(),
                process_reads=b['reads']-a['reads'], process_bytes=b['size']-a['size'])


def replay(folder):
    record,_ = run(folder)
    start = datetime.fromisoformat(record['begin'])
    raw, rows = parse(read(folder/'SkyrimLoadTrace.log'))
    offset = raw['epoch_ns']-nanos(start)
    def at(ns):
        return start+timedelta(microseconds=(offset+ns)/1000)
    first = at(min(e.first for e in rows))
    longest = max((e for e in rows if e.tag=='WRLD' and e.method=='InitItemImpl'),key=lambda e:e.peak)
    require(longest.calls==1 and longest.last-longest.first==longest.peak, 'Need a single timed call')
    points = samples(folder.parent/'process.csv', json.loads(read(folder/'session.json')))
    ids = [f'{wid:08X}' for tid,wid,a,b in raw['world_rows']
           if tid==longest.tid and longest.first<=a<=b<=longest.last]
    require(len(ids)<=1,'Ambiguous world identity')
    before = [p for p in points if start<=p['time']<=first]
    require(len(before)>=3,'Missing samples before first record')
    baseline,final=before[0],before[-1]
    close = next(p for p in before if
                 10*(p['size']-baseline['size'])>=9*(final['size']-baseline['size']))
    tail = dict(seconds=round((first-close['time']).total_seconds(),5),
                process_reads=final['reads']-close['reads'],
                process_bytes=final['size']-close['size'],
                last_sample_lead_s=(first-final['time']).total_seconds())
    if str(longest.tid) in close['threads'] and str(longest.tid) in final['threads']:
        tail['worker'] = inside(points,close['time'],first,str(longest.tid))
    return dict(label=folder.name,begin=start.isoformat(),first=first.isoformat(),
                pre_s=(first-start).total_seconds(),burst=concentration(points,start,first),
                after_90pct_bytes=tail,
                longest_world=dict(form_id=ids[0] if ids else None, duration_ms=longest.peak/MS,
                                   begin=at(longest.first).isoformat(),end=at(longest.last).isoformat(),
                                   interior=inside(points,at(longest.first),at(longest.last),str(longest.tid))))


if __name__=='__main__':
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('folders',type=Path,nargs='+')
    cli.add_argument('--out',type=Path,default=ROOT/'verification/io/previous.json')
    args=cli.parse_args()
    data=[replay(path) for path in args.folders]
    require(len({r['begin'] for r in data})==len(data),'Repeated run')
    args.out.parent.mkdir(parents=True,exist_ok=True)
    args.out.write_text(json.dumps(data,indent=2)+'\n',encoding='utf-8')
