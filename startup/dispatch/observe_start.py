"""Passive follower of SKSE initialization. Only keep byte boundaries, never path contents."""
import argparse
from datetime import datetime
from hashlib import sha256
import json
from pathlib import Path
import re
from time import perf_counter_ns as clock, sleep, time_ns,process_time_ns

DONE=re.compile(rb'(?m)^init complete\r?\n')
LIMIT=2*1024*1024


def follow(log,d,seconds=195):
    dest=d/'init-span.json'
    if dest.exists():raise ValueError('init already captured')
    timeout=clock()+seconds*10**9
    origin=clock()
    utc=time_ns()
    start=None
    cpu=process_time_ns()
    ticks=0
    while clock()<timeout:
        try:
            if start is None:
                seen=json.loads((d/'launch.json').read_text('utf-8-sig'))
                if seen['label']!=d.name or not seen['mo_pid']:raise ValueError('launcher stamp')
                start=int(datetime.fromisoformat(seen['mo']).timestamp()*1e9)
            lower=clock()
            ticks+=1
            if log.stat().st_mtime_ns>start and log.stat().st_size>0:break
        except (PermissionError,FileNotFoundError,json.JSONDecodeError):pass
        sleep(.005 if start else .1)
    else:raise ValueError('no new SKSE log')
    startread=clock()
    buf=bytearray()
    events=[]
    first=origin
    with log.open('rb',buffering=0) as f:
        while clock()<timeout and clock()-startread<60_000_000_000:
            previous=clock()
            block=f.read(131072)
            after=clock()
            ticks+=1
            if block:
                buf.extend(block)
                events.append([len(buf),first,after])
                if len(buf)>LIMIT:raise ValueError('oversize')
                if DONE.search(buf):break
            first=previous
            sleep(.004)
        else:raise ValueError('no end marker')
    if not buf.startswith(b'SKSE64 runtime:'):raise ValueError('unexpected prefix')
    stamp=dict(launcher=seen['mo_pid'],origin=origin,utc=utc,drift_ns=time_ns()-utc-(clock()-origin),
               cpu_ns=process_time_ns()-cpu,ticks=ticks,size=len(buf),sha256=sha256(buf).hexdigest(),
               events=events)
    with dest.open('x',encoding='utf8') as out:json.dump(stamp,out)
    return len(events),stamp['cpu_ns']


if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('logdir',type=Path)
    p.add_argument('folder',type=Path)
    p.add_argument('runs',nargs='+')
    args=p.parse_args()
    for tag in args.runs:
        if not re.fullmatch('[AB][1-9]',tag):raise ValueError('tag')
        print(tag,follow(args.logdir/'skse64.log',args.folder/tag),flush=True)
