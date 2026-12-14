"""Run the paired lookup experiment with the previous machine-local path snapshot."""
import argparse
import hashlib
import json
from pathlib import Path
from statistics import median
import subprocess

ROOT=Path(__file__).resolve().parents[2]
PROGRAM=ROOT/'.local/lookupBuild/tree_lookup.exe'


def summarize(lines,n):
    observed={}
    expected=n+n//4+n//8
    for line in lines:
        kind,version,total,hits,ms=line.split()
        if int(total)!=expected or not 0<=int(hits)<=expected or float(ms)<0:
            raise ValueError('Bad lookup sample')
        if kind not in {'mutable','const'} or version not in {'reference','views'}:
            raise ValueError('Unexpected test')
        observed.setdefault(kind,{}).setdefault(version,[]).append(
            dict(queries=int(total),hits=int(hits),ms=float(ms)))
    samples=[v for kinds in observed.values() for trials in kinds.values() for v in trials]
    if len(samples)!=16 or len({v['hits'] for v in samples})!=1:
        raise ValueError('Inconsistent hit counts or trial size')
    stats={}
    for kind in ('mutable','const'):
        results=observed[kind]
        if any(len(results[side])!=4 for side in ('reference','views')):
            raise ValueError('Incomplete comparison')
        m={key:median(v['ms'] for v in values) for key,values in results.items()}
        saved = round(100*(1-m['views']/m['reference']),2) if m['reference'] else None
        stats[kind] = dict(median_ms=m, saved_pct=saved)
    return dict(queries=expected,matched=samples[0]['hits'],missing=expected-samples[0]['hits'],
                extra_cases=13,summary=stats,runs=observed)


def replay(manifest):
    with manifest.open('rb') as file:
        digest=hashlib.file_digest(file,'sha256').hexdigest()
    with manifest.open('rb') as file:
        count=sum(1 for _ in file)
    response=subprocess.run([PROGRAM,manifest],capture_output=True,text=True,timeout=240)
    if response.returncode:
        raise RuntimeError(response.stderr[-512:])
    return dict(input_sha256=digest, **summarize(response.stdout.splitlines(),count))


if __name__=='__main__':
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('manifest',type=Path)
    cli.add_argument('output',type=Path)
    args=cli.parse_args()
    result=replay(args.manifest)
    args.output.parent.mkdir(parents=True,exist_ok=True)
    args.output.write_text(json.dumps(result,indent=2)+'\n',encoding='utf8')
    print({k:v for k,v in result.items() if k!='runs'})
