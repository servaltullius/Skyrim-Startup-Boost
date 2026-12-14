"""Bound time between successive startup messages, including stuck or coalesced writes."""
from bisect import bisect_left
from datetime import datetime
from hashlib import sha256
from pathlib import Path
import argparse,json,re
from statistics import mean

def check(ok,msg):
    if not ok:raise ValueError(msg)

def decode(capture,data,session):
    check(session['mo_pid']==capture['launcher'] and session['game_pid']>0,'different session')
    start=round(datetime.fromisoformat(session['game']).timestamp()*1e9)
    raw=data[:capture['size']]
    check(len(raw)==capture['size'] and sha256(raw).hexdigest()==capture['sha256'],'prefix')
    check(abs(capture['drift_ns'])<=10**7,'clock')
    events=capture['events']
    ends=[e[0] for e in events]
    check(events and ends[-1]==len(raw) and ends[0]>0 and ends==sorted(set(ends)),'events')
    check(all(a<=b and a>=capture['origin'] for _,a,b in events) and
          all(a[2]<=b[2] and a[1]<=b[1] for a,b in zip(events,events[1:])),'clock order')
    def bounds(pos):
        i=bisect_left(ends,pos)
        offset=capture['utc']-capture['origin']-start
        _,a,b=events[i]
        check(b+offset>=0,'old log')
        return max(0,a+offset),b+offset
    def interval(name,a,b):
        lower=max(0,b[0]-a[1])
        upper=max(0,b[1]-a[0])
        return {'name':name,'observed_ms':round((b[1]-a[1])/1e6,4),
                'min_ms':round(lower/1e6,4),'max_ms':round(upper/1e6,4),'coalesced':a==b}
    def points(expr):
        return [(m.group(1).decode('utf8','replace').strip() if m.lastindex else '',bounds(m.end()),m.end())
                for m in re.finditer(rb'(?m)^'+expr+rb'\r?\n',raw)]
    def first(expr):
        m=points(expr)
        check(m,'missing SKSE event')
        return m[0]
    begin=first(rb'SKSE64 runtime: initialize .*')
    checks=points(rb'checking plugin ([^\r\n]+)')
    pre=first(rb'preinit complete')
    loads=points(rb'loading plugin "([^\r\n]+)"')
    results=points(rb'plugin (.+?\.(?i:dll)) \([^\r\n]+ loaded correctly \(handle \d+\)')
    post=first(rb'dispatch message \(0\) to plugin listeners')
    post2=first(rb'dispatch message \(1\) to plugin listeners')
    done=first(rb'init complete')
    check(len(results)==len(loads)>0 and len(checks)>=len(loads),'counts')
    times=[('game',('',(0,0),0)),('skse',begin),('scan',checks[0]),('pre',pre),('load',loads[0]),
           ('result',results[0]),('post',post),('post2',post2),('done',done)]
    check(all(a[1][2]<b[1][2] for a,b in zip(times,times[1:])),'order')
    check(done[1][1]<90*10**9,'too late')
    def spans(x,last):
        return [interval(a[0],a[1],b[1]) for a,b in zip(x,x[1:]+[last])]
    mapping={int(i):n.decode('utf8','replace') for n,i in re.findall(
        rb'(?m)^plugin (.+?\.(?i:dll)) \([^\r\n]+ loaded correctly \(handle (\d+)\)\r?\n',raw)}
    check(len(mapping)==len(results),'duplicate handles')
    def listeners(kind,first,last):
        selected=[]
        for handle,bound,idx in points(rb'sending message type '+kind+rb' to plugin (\d+)'):
            if first[2]<idx<last[2]:
                check(int(handle) in mapping,'unknown listener')
                selected.append((mapping[int(handle)],bound,idx))
        return spans(selected,last)
    return dict(label=session['label'],game_pid=session['game_pid'],mo_pid=capture['launcher'],
          cpu_ms=capture['cpu_ns']/1e6,reads=capture['ticks'],blocks=len(events),
          phases=[interval(a+'_'+b,x[1],y[1]) for (a,x),(b,y) in zip(times,times[1:])],
          initialized_ms=done[1][1]/1e6,
          post= listeners(b'0',post,post2),post2=listeners(b'1',post2,done),
          checks=spans(checks,pre),loads=spans(loads,results[0]),modules=[n for n,_,_ in results])


def load(p):return json.loads(p.read_text('utf-8-sig'))


def replay(d):
    return decode(load(d/'init-span.json'),(d/'skse64.log').read_bytes(),load(d/'session.json'))


def aggregate(rows):
    check(rows and len(set(r['game_pid'] for r in rows))==len(rows),'repeated sample')
    check(len(set(r['mo_pid'] for r in rows))==len(rows),'repeated launch')
    check(all(r['modules']==rows[0]['modules'] for r in rows),'different SKSE order')
    out=dict(labels=[r['label'] for r in rows],active=len(rows[0]['modules']),scanned=len(rows[0]['checks']),
             observed_ms=mean(r['initialized_ms'] for r in rows),observer_cpu_ms=[r['cpu_ms'] for r in rows])
    for section in ('checks','loads','phases','post','post2'):
        groups=[r[section] for r in rows]
        check(all([x['name'] for x in g]==[x['name'] for x in groups[0]] for g in groups),'different '+section)
        summary=[]
        for group in zip(*groups):
            v={k:round(mean(x[k] for x in group),4) for k in ['min_ms','max_ms','observed_ms']}
            summary.append(dict(name=group[0]['name'],shared=sum(x['coalesced'] for x in group),**v))
        out[section]=summary if section=='phases' else sorted(summary,key=lambda m:-m['min_ms'])
    return out


if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('base',type=Path)
    p.add_argument('labels',nargs='+')
    p.add_argument('--out',type=Path)
    args=p.parse_args()
    runs=[replay(args.base/l) for l in args.labels]
    v=aggregate(runs)
    print(v['labels'],v['active'],v['scanned'],round(v['observed_ms']),v['observer_cpu_ms'])
    for key in ['phases','loads','post','post2']:
        print(key,' '.join(f"{x['name']}={round(x['observed_ms'],1)}({round(x['min_ms'],1)})" for x in v[key][:8]))
    if args.out:
        args.out.mkdir(parents=True,exist_ok=True)
        for name,body in [('summary',v)]+[(r['label'],r) for r in runs]:
            f=args.out/(name+'.json')
            if f.exists():check(load(f)==body,'refuse changing earlier analysis')
            else:
                with f.open('x',encoding='utf8') as stream:json.dump(body,stream,ensure_ascii=False,indent=1)
