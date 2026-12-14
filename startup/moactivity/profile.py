"""Exclusive launcher samples using public PDBs for locally verified MO2 images."""
from pathlib import Path
from collections import Counter, defaultdict
import argparse

from startup.stacks.plugin_symbols import identity, readable, spans, validate_launch
from stacks.critical import clock, frames, check
from stacks.critical_sources import symbols
from records.verify import store

ROOT=Path(__file__).resolve().parents[2]
IMAGES=('ModOrganizer.exe','uibase.dll')
EMPTY='ModInfoRegular::isEmpty'


def profile(seq,refs):
    counts=Counter(th for _,th,_ in seq)
    check(counts,'no launcher samples')
    thread,n=counts.most_common(1)[0]
    names=Counter()
    family=Counter()
    periods=defaultdict(Counter)
    for t,th,stack in seq:
        if th!=thread:continue
        direct=[refs[dll][rva][0] for dll,rva in stack if dll in refs and rva in refs[dll]]
        tag=next((s for s in direct if s and s not in ('unresolved','??')),'other')
        names[tag]+=1
        if tag!=EMPTY:continue
        py=any(mod.startswith('mobase.') and mod.endswith('.pyd') for mod,_ in stack)
        known=direct[:4]==[EMPTY,'ModList::state','ModList::state','ModListProxy::state']
        if known and py and 'OrganizerCore::fileMapping' in direct:
            label='python_mapping'
        elif known and py and 'OrganizerCore::beforeRun' in direct:
            label='python_before_run'
        else:
            label='other'
        family[label]+=1
        periods[label][int(10*t)]+=1
    check(sum(names.values())==n and names[EMPTY]==sum(family.values()),'exclusive count')
    return dict(samples=len(seq),busiest=n,exclusive_top=dict(names.most_common(16)),
                empty=names[EMPTY],via=dict(family),
                bins_100ms={k:dict(sorted(v.items())) for k,v in periods.items()})


def run(base,symdir,tags):
    images={k.lower():symdir/k for k in IMAGES}
    index={k:identity(p) for k,p in images.items()}
    seq={}
    hits=defaultdict(set)
    for tag in tags:
        path=base/tag
        session=validate_launch(path)
        check(session['mo2']=='2.5.2' and session['label']==tag,'MO2 version or launch')
        pid=session['mo_pid']
        bounds=spans(path,pid,index,process='ModOrganizer.exe')
        check(all(bounds[name]==info['bytes_in_image'] for name,info in index.items()),'wrong image size')
        start=clock(session['mo'])
        seq[tag]=[(tm-start,th,f) for tm,th,f in frames(path,'launcher',pid,start,clock(session['game']))]
        for _,_,f in seq[tag]:
            for mod,off in f:
                if mod in images:
                    check(0<=off<bounds[mod],'out of bounds')
                    hits[mod].add(off)
    refs={key:symbols(images[key],vals,formatter=readable) for key,vals in hits.items()}
    return dict(images=index,image_span_match=True,trace_sha256_recorded=False,
                runs={k:profile(a,refs) for k,a in seq.items()})


if __name__=='__main__':
    cli=argparse.ArgumentParser()
    cli.add_argument('--base',type=Path,default=ROOT/'.local/catalogPartsTrial')
    cli.add_argument('--symbols',type=Path,default=ROOT/'.local/moSymbols135')
    cli.add_argument('--output',type=Path,default=ROOT/'verification/moactivity/timing.json')
    args=cli.parse_args()
    data=run(args.base,args.symbols.resolve(),('B6','B7'))
    store(args.output,data)
    print({k:v['via'] for k,v in data['runs'].items()})
