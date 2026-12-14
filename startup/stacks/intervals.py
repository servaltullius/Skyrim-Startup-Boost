"""Bound gaps between successive included CPU samples on the launch path.
The sampling gap is neither a scheduler wait interval nor a recoverable delay.
"""
from collections import Counter
from bisect import bisect_right
from pathlib import Path
import argparse,sys
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'startup'))
from stacks.critical import frames,clock,group,load,check
from stacks.early import validate_launch
from combo.full import delivery
from records.verify import store


def breakdown(stream,begin,end,main,loader,first_input,listeners,threshold=.05):
    check(0<threshold and 0<main!=loader>0,'invalid options')
    check(begin<first_input<listeners[0][0]<listeners[-1][0]<=end,'startup bounds')
    check(all(a[0]<b[0] for a,b in zip(listeners,listeners[1:])), 'non-monotonic observed events')
    primary=[]
    workers=[]
    for t,tid,stack in stream:
        if not (begin<=t<end and stack):raise ValueError('sample out of range')
        if tid in (main,loader):
            primary.append((t,tid,group(stack)))
        else:
            workers.append((t,tid,group(stack)))
    first=min(t for t,tid,g in primary if tid==loader and t>=first_input)
    check(first<listeners[0][0],'loader did not run')
    cuts=[x[0] for x in listeners]
    workers.sort()
    stamps=[x[0] for x in workers]
    def section(t):
        if t<first_input:return 'init'
        if t<first:return 'setup'
        if t<cuts[0]:return 'loader'
        return 'callbacks' if t<cuts[-1] else 'end'
    def block(t):
        i=bisect_right(cuts,t)-1
        return listeners[i][1] if 0<=i<len(listeners)-1 else None
    visible=sorted((t,tid,name) for t,tid,name in primary if tid==(main if t<first else loader))
    result=[]
    for left,right in zip(visible,visible[1:]):
        a,ta,l=left
        b,tb,r=right
        if ta!=tb or b-a<threshold:continue
        i=bisect_right(stamps,a)
        high=bisect_right(stamps,b)
        subset=[(t,tid,g) for t,tid,g in workers[i:high] if t<b]
        count=Counter(n for _,_,n in subset)
        result.append(dict(begin_s=round(a-begin,6),ms=round((b-a)*1000,3),
                           stage=section((a+b)/2),observed=block((a+b)/2),
                           before=l,after=r,other=len(subset),threads=len({tid for _,tid,_ in subset}),
                           groups=dict(count.most_common(6))))
    return dict(threshold_ms=threshold*1000,selected=len(visible),other=len(workers),
                gaps=sorted(result,key=lambda r:-r['ms']))


def calculate(run,crit):
    pre=validate_launch(run)
    pid=pre['game_pid']
    check(pid==crit['pid'] and load(run/'arrival.json')['tid']==crit['loader'],'wrong game')
    stamps=load(run/'result.json')['timestamps']
    a,b,c=[clock(stamps[k]) for k in ('game','input','menu')]
    info=delivery(run)
    dispatch=info['rows']
    points=[]
    for row in dispatch:
        # A burst of SKSE messages can land in one file read. Avoid
        # assigning a shared observation to one of those recipients.
        t=row['utc_ns']/1e9
        if points and points[-1][0]==t:points[-1]=(t,'same_read')
        else:points.append((t,row['plugin']))
    stop=points[0][0]+info['elapsed']
    if points[-1][0]==stop:points.pop()
    points.append((stop,None))
    doc=breakdown(frames(run,'game',pid,a,c),a,c,crit['main'],crit['loader'],b,points)
    total=sum(r['samples'] for name,r in crit['sections'].items() if name!='launcher')
    check(doc['selected']==total,'inconsistent handoff')
    return doc


if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('--run',nargs=3,action='append',required=True)
    p.add_argument('--out',type=Path,required=True)
    a=p.parse_args()
    docs={}
    for name,folder,summary in a.run:
        check(name not in docs,'same label')
        result=calculate(Path(folder),load(Path(summary)))
        docs[name]=result
        for r in result['gaps'][:7]:
            print(name,r['begin_s'],r['ms'],r['stage'],r['observed'],r['other'],list(r['groups'].items())[:2])
    a.out.parent.mkdir(parents=True,exist_ok=True)
    store(a.out,docs)
