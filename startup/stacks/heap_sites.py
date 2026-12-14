"""Identify committed owners of heap samples in verified local PDBs; no live tracing."""
from collections import Counter,defaultdict
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'startup'))
from stacks.common_ops import frames,clock,delivery,load,check,store,Resolver,classify,validate_launch
from stacks.critical_sources import measured_sources,symbols
from stacks.plugin_symbols import readable,identity


def site(names):
    return next((x for x in names if x and x!='unresolved' and not
                 x.startswith(('std::','operator ','_',chr(96)+'eh'))),'unresolved')


def summarize(records,db):
    counts=Counter()
    phases=Counter()
    growth=Counter()
    for phase,offsets in records:
        check(offsets,'empty caller chain')
        labels=[db[r][0] for r in offsets]
        key=site(labels)
        counts[key]+=1
        phases[phase]+=1
        if any(x.startswith('std::vector<') and 'reallocate' in x for x in labels):
            growth[key]+=1
    return dict(samples=counts.total(),stages=dict(phases),sites=dict(counts.most_common(20)),
                vector_growth_samples=growth.total(),growth_sites=dict(growth.most_common(10)))


def collect(trial,folder,tag,resolver,images,reference):
    path=trial/tag
    session=validate_launch(path)
    header=load(folder/(tag+'-critical.json'))
    times=load(path/'result.json')['timestamps']
    start,inp,menu=[clock(times[k]) for k in ('game','input','menu')]
    dispatch=delivery(path)['rows'][0]['utc_ns']/1e9
    pid=session['game_pid']
    loader=load(path/'arrival.json')['tid']
    main=header['main']
    check(pid==header['pid'] and loader==header['loader'] and main!=loader,'wrong trace')
    first=next(t for t,tid,_ in frames(path,'game',pid,inp,dispatch) if tid==loader)
    check(start<inp<=first<dispatch<menu,'bad markers')
    out=defaultdict(list)
    by_module=Counter()
    for t,tid,stack in frames(path,'game',pid,start,menu):
        if tid!=(main if t<first else loader):continue
        group,name=classify(stack,resolver.match)
        if group!='heap':continue
        by_module[name]+=1
        if name not in images:continue
        phase='early' if t<inp else 'handoff' if t<first else 'data' if t<dispatch else 'listeners'
        out[name].append((phase,tuple(x for m,x in stack if m==name)))
    check(by_module.total()==reference['samples'],'different total')
    check(all(by_module[m]==n for m,n in reference['callers'].items()),'different attribution')
    return out


def analyze(trial,folder,prior):
    base=load(trial/'before.json')
    images=measured_sources(trial,{**base['plugins'],**{k:v['sha'] for k,v in base['B'].items()}})
    manifest={m:identity(p.resolve()) for m,p in images.items()}
    resolver=Resolver()
    samples={tag:collect(trial,folder,tag,resolver,images,prior['runs']['97-'+tag]['game']['heap'])
             for tag in ('B6','B7')}
    check(all(prior['system'][k]==v for k,v in resolver.manifest.items()),'new runtime')
    results={run:{} for run in samples}
    for name,image in sorted(images.items()):
        offsets={i for s in samples.values() for _,a in s[name] for i in a}
        db=symbols(image,offsets,formatter=readable)
        for run,r in samples.items():
            results[run][name]=summarize(r[name],db)
    return dict(verified=manifest,runs=results)


if __name__=='__main__':
    info=analyze(ROOT/'.local/referencePagesTrial',ROOT/'verification/referencePages',
                 load(ROOT/'verification/commonOps/counts.json'))
    for name in info['verified']:
        for tag,d in info['runs'].items():
            r=d[name]
            print(name,tag,r['samples'],r['vector_growth_samples'],list(r['sites'].items())[:2])
    store(ROOT/'verification/heapSites/samples.json',info)
