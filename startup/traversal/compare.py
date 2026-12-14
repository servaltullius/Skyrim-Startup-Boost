"""Validate a fresh source-root trial against the corresponding unmodified directory scan."""
from pathlib import Path
import re
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from startup.traversal.analyze import check,read,load,check_one,save_json,extract,brief
from combo.boost import check_runs
from combo.full import verify_restore

FIELDS='rebuilds unknown truncated queries matches unrelated unsupported candidates valid inactive epoch'.split()


def index(text,pid,tid):
    rows=re.findall(r'\bSTARTUPROOT1 ([^\r\n]+)',text)
    check(len(rows)==1,'missing or duplicate index counters')
    p,t,*values=map(int,rows[0].split())
    check((p,t)==(pid,tid),'index PID/TID mismatch')
    r=dict(zip(FIELDS,values,strict=True))
    check(min(values)>=0 and r['candidates']>=r['valid'],'index counter range')
    check(r['queries']==r['unknown']+r['unsupported']+r['matches']+r['unrelated'],'index counter consistency')
    return r


def diff(a,b):
    keys=('directories','entries','returns','overflows','failures','namesHash','metadataHash')
    return {g:{k:[a[g][k],b[g][k]] for k in keys if a[g][k]!=b[g][k]} for g in a}


def report(t,mode=18):
    runs=[]
    a=load(ROOT/'verification/traversal/counter.json')['runs'][0]['observations']
    for d in sorted(t.glob('B[1-9]')):
        b=extract(d,mode)
        m=load(d/'arrival.json')
        thread=int(re.search(r'\bDIR1\t\d+\t(\d+)',read(d/'SkyrimLoadTrace.log'))[1])
        r=index(read(d/'usvfs.log'),m['pid'],thread)
        print('source index',r)
        brief(b)
        changes=diff(a['folders'],b['folders'])
        print('differences',changes)
        row=check_one(t,d.name,'fast')
        print(d.name,row['seconds']['mo_to_ready'])
        runs.append(dict(details=row,observations=b,index=r,differences=changes))
    check(runs,'no trials')
    check_runs([x['details'] for x in runs],load(ROOT/'verification/pixels/comparison.json')['runs'][3])
    return dict(runs=runs)


if __name__=='__main__':
    t=ROOT/'.local/rootsTrial'
    o=report(t)
    if (t/'verified.json').exists():
        o['restoration']=verify_restore(t)
    save_json(ROOT/'verification/roots/counter.json',o)
