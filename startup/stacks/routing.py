"""Compare actual sample CPU numbers with load of sibling processors."""
from bisect import bisect_right
from statistics import mean
from collections import Counter, defaultdict
import gzip,json,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'startup'))
from stacks.early import validate_launch,time
from combo.compare import load,read,check
from records.verify import fields,store


def routing(file, trace, pid, rows, cores):
    check(all(0<b-a<=2 and len(loads)==len(cores) for a,b,loads in rows),'bad intervals')
    check(ordered(rows),'records out of order')
    starts=[a for a,_,_ in rows]
    group=defaultdict(list)
    for i,x in enumerate(cores):group[x].append(i)
    counts=defaultdict(Counter)
    nearby=defaultdict(list)
    with gzip.open(file,'rt',encoding='utf-8') as f:
        head=json.loads(next(f))
        check(head['pid']==pid,'identity')
        start=time(head['start'])
        for line in f:
            sample,tid,cpu,_=line.split('\t')
            when=start+int(sample)/1e6
            label=next((k for k,owner,lo,hi in trace if int(tid)==owner and lo<=when<hi),None)
            if not label:continue
            c=int(cpu)
            check(0<=c<len(cores),'CPU index')
            counts[label][c]+=1
            index=bisect_right(starts,when)-1
            if index<0 or when>=rows[index][1]:continue
            busy=rows[index][2]
            brothers=[busy[j] for j in group[cores[c]] if j!=c]
            if brothers:nearby[label].append(mean(brothers))
    out={}
    for k,_,lo,hi in trace:
        count=counts[k]
        num=sum(count.values())
        b=nearby[k]
        out[k]=dict(seconds=round(hi-lo,6),samples=num,cpus=count.most_common(),
                    siblings=len(b),sibling_load=round(mean(b),3) if b else None,
                    high_sibling_percent=round(sum(x>=75 for x in b)*100/len(b),3) if b else None)
    return out


def ordered(rows):
    return bool(rows) and all(a[1]<=b[0] for a,b in zip(rows,rows[1:]))


def read_run(path):
    meter=load(path/'percpu.json')
    s=validate_launch(path)
    ts=load(path/'result.json')['timestamps']
    g,skse,inp,ready,end=(time(ts[k]) for k in ('game','skse_fcl','input','data','menu'))
    main=fields(read(path/'SkyrimStartupWait.log'),'InitWait1')['tid']
    loader=load(path/'arrival.json')['tid']
    return routing(path/'game.tsv.gz',[('early',main,g,skse),('init',main,skse,inp),
                   ('load',loader,inp,ready),('menu',loader,ready,end)],
                   s['game_pid'],meter['samples'],meter['cores'])


if __name__=='__main__':
    for folder in sys.argv[1:]:
        path=Path(folder)
        data=read_run(path)
        store(path/'routing.json',data)
        for k,v in data.items():print(k,v['cpus'][:3],v['sibling_load'],v['high_sibling_percent'])
