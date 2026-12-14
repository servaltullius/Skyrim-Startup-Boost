"""Check unique/duplicate counts and aggregate elapsed times from the private probe."""
from pathlib import Path
from collections import defaultdict
import re,sys
root=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(root/'startup'))
from traffic.verify import scoped
from ties.verify import analyze
from records.verify import store
from combo.compare import load,read,check


def parse(text,pid,tid):
    start=re.findall(r'\] CEN1 (\d+) (\d+) (\d+) (\d+) (\d+)',text)
    check(len(start)==1,'missing census')
    process,observed,capacity,elapsed,final=map(int,start[0])
    check(pid==process and 0<observed<=capacity,'wrong session or incomplete')
    marks=re.findall(r'\] CENPHASE (\d+) (\d+) (\d+)',text)
    main=int(marks[0][1])
    check([int(a) for a,*_ in marks]==[0,1,2,3] and int(marks[-1][1])==tid,'phase mismatch')
    check(all(int(t)==main for _,t,_ in marks[:3]),'main mismatch')
    rows=defaultdict(lambda: [0]*6)
    seen=set()
    count=0
    for line in text.split('] CEN1 ',1)[1].splitlines()[1:]:
        fields=line.split()
        if fields[0]=='ENDCEN1':
            check(len(seen)==int(fields[1]) and observed==count,'missing bins')
            break
        check(fields[0]=='C' and len(fields)==13,'unsupported log')
        k=tuple(fields[1:6])
        check(k not in seen,'duplicate')
        seen.add(k)
        p,t=map(int,k[:2])
        n,ns,high,unique,duplicate,repeat,missing=map(int,fields[6:])
        check(0<=p<=3 and t>0 and n>0 and 0<=high<=ns and high<4294967295 and n==unique+duplicate+missing and 0<=repeat<=ns,'record mismatch')
        role='main' if t==main else 'load' if t==tid else 'other'
        key=(role,*k[2:])
        r=rows[key]
        for i,v in enumerate((n,ns,unique,duplicate,repeat,missing)): r[i]+=v
        count+=n
    else: raise ValueError("no trailer")
    info=dict(calls=count,elapsed_s=round(elapsed/1e9,5),report_ms=round(final/1e6,3),groups=[])
    for (role,api,folder,ext),(n,ns,unique,dup,repeat,missing) in sorted(rows.items(),key=lambda t:-t[1][1]):
        info['groups'].append(dict(role=role,api=api,folder=folder,ext=ext,n=n,ms=round(ns/1e6,4),
            unique=unique,dup=dup,repeat_ms=round(repeat/1e6,4),missing=missing))
    return info


def summarize(d,out,num=5):
    meta=load(d/'arrival.json')
    info=parse(read(d/'SkyrimStartupCensus.log'),meta['pid'],meta['tid'])
    print(d.name,info['calls'],info['report_ms'])
    store(out/(d.name+'.json'),info)
    for role in ('main','load','other'):
        flat=[g for g in info['groups'] if g['role']==role]
        print(role,round(sum(x['ms'] for x in flat)),round(sum(x['repeat_ms'] for x in flat)))
        for g in flat[:num]:
            print(g['api'],g['folder'],g['ext'],g['n'],round(g['ms']),g['dup'],round(g['repeat_ms']))
    return dict(count=info['calls'],elapsed=info['elapsed_s'],report=info['report_ms'])


def run():
    out=root/'verification/census'
    def inspect(d,row):
        scoped(d,row)
        row['census']=summarize(d,out)
    analyze(root/'.local/censusTrial',out,('B1','B2'),'queries',inspect,('SkyrimStartupCensus.dll',))


if __name__=='__main__':
    run()
