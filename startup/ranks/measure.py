"""Verify a replay against its full local manifest and summarize paired lookup times."""
from pathlib import Path
from statistics import median
from hashlib import file_digest
import argparse
import json
import math
import subprocess

ROOT=Path(__file__).resolve().parents[2]


def check(ok,why):
    if not ok: raise ValueError(why)


def parse(text,entries):
    count=entries+entries//4+entries//8
    check(entries>0,'input')
    lines=text.splitlines()
    check(len(lines)==25,'incomplete')
    stats=lines.pop().split()
    check(len(stats)==7 and stats[0]=='summary','summary')
    checks,wrong,steps,tried,proved,miss=map(int,stats[1:])
    check(checks==count*2+1 and wrong==0 and steps>=tried>=proved>=miss>=0 and
          tried>0 and proved>0,'rank discrepancy')
    answers=set()
    results={}
    for layout in ('ordered','shuffled'):
        timings={k:[] for k in ('original','retained','borrowed_offline_only')}
        for mode in (0,1,2,2,1,0,2,1,0,0,1,2):
            name,i,n,hits,parents,time=lines.pop(0).split()
            check(name==layout and int(i)==mode and int(n)==count and 0<int(hits)<=count
                  and 0<int(parents)<=count,'bad trial')
            answers.add((int(hits),int(parents)))
            elapsed=float(time)
            check(math.isfinite(elapsed) and elapsed>0,'bad time')
            timings[tuple(timings)[mode]].append(elapsed)
        results[layout]=dict(timings_ms=timings,median_ms={k:round(median(v),4) for k,v in timings.items()})
    check(len(answers)==1,'answers changed')
    found,parent=answers.pop()
    return dict(queries=count,found=found,parent_directory=parent,checked=checks,different=wrong,
                components=steps,candidates=tried,verified_positions=proved,verified_absent=miss,
                readers=8,results=results)


def run(manifest,binary,reference,out):
    with manifest.open('rb') as f: identity=file_digest(f,'sha256').hexdigest()
    record=json.loads(reference.read_text(encoding='utf8'))
    check(record['manifest']==identity,'unexpected manifest')
    with manifest.open('rb') as f: entries=sum(1 for _ in f)
    check(entries==sum(record['entries'].values()),'changed size')
    text=subprocess.run([binary,manifest],check=True,text=True,capture_output=True,timeout=120).stdout
    data=parse(text,entries)
    with binary.open('rb') as f: data['program']=file_digest(f,'sha256').hexdigest()
    data['manifest']=identity
    out.write_text(json.dumps(data,indent=2)+'\n',encoding='utf8')
    return data


if __name__=='__main__':
    a=argparse.ArgumentParser()
    a.add_argument('binary',type=Path)
    a.add_argument('manifest',type=Path)
    a.add_argument('output',type=Path)
    p=a.parse_args()
    rec=run(p.manifest,p.binary,ROOT/'verification/mo2/inventory.json',p.output)
    print(rec['checked'],rec['different'],{k:v['median_ms'] for k,v in rec['results'].items()})
