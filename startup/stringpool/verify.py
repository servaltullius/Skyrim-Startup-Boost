"""Inspect archived exact lookups together with all existing pool checks."""
from pathlib import Path
from statistics import mean
import argparse
import re
import sys
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'startup'))
from combo.compare import check,read,load
from combo.disk_report import report
from engine.compare import features
from schedule.verify_early import inspect as common
from ties.verify import analyze
from records.verify import store

MODULE='FasterSaveAndStartupLoading'
TRIAL_MODES=[1,0,2,2,0,0,2]


def audit(log,mode):
    pool=features(log)['summaries']['BSStringPoolFast']
    lines=re.findall(r'\[ExactPool\] at kDataLoaded (.*)',log)
    check(len(lines)==1 and mode in (0,1,2),'exact metrics missing')
    x={k:int(v) for k,v in re.findall(r'(\w+)=(\d+)',lines[0])}
    sizes=re.search(r'indexed (\d+)/(\d+) \(([0-9.]+) MiB\)',pool)
    cs=re.search(r'CS (\d+) \(hits (\d+), misses (\d+), fb (\d+)\)',pool)
    ci=re.search(r'CI (\d+) \(hits (\d+), misses (\d+), fb (\d+)\)',pool)
    check(sizes and cs and ci,'pool counts')
    x.update(calls=int(cs[1]),hits=int(cs[2]),misses=int(cs[3]),ci_misses=int(ci[3]),
             ci_indexed=int(sizes[1]),mib=float(sizes[3]),fast=int(mode==2))
    check(x['mode']==mode and x['different']==0 and int(cs[4])==int(ci[4])==0,'pool mismatch')
    check(x['calls']==x['hits']+x['misses'] and x['hits']>0 and x['misses']>0,'incomplete calls')
    check(x['indexed']==int(sizes[2]) and x['ci_indexed']>0,'index drift')
    if mode:
        check(x['calls']+x['misses']<=x['checks']<=2*x['calls'] and
              x['matched']==x['hits']<=x['visited'],'incomplete comparisons')
    else:
        check(x['checks']==x['matched']==x['visited']==0,'disabled path')
    check((x['csBytes']>0)==(x['indexed']>0)==(mode!=2),'extra map')
    return x


def activity(d,mode):
    return audit(read(d/(MODULE+'.log')),mode)


def inspect(d,r):
    common(d,r)
    check(r['early']['fast']==1,'early off')
    r['strings']=activity(d,TRIAL_MODES[int(d.name[1:])-1])
    w=r['placement']['worker']
    r['seconds'].update(life=w['life']/1e6,cpu=(w['user']+w['kernel'])/1e6)


def verify(t,out):
    tags=[d.name for d in sorted(t.glob('B?')) if (d/'result.json').is_file()]
    check(len(tags) in (5,7) and tags==[f'B{j+1}' for j in range(len(tags))],'unpaired launches')
    out.mkdir(exist_ok=True,parents=True)
    analyze(t,out,tags,'strings',inspect,('SkyrimStartupWait.dll','SkyrimStartupBulk.dll',
            'SkyrimStartupPlacement.dll','ActiveStartup.dll'),expected_modes=[int(m==2) for m in TRIAL_MODES[:len(tags)]])
    runs=load(out/'comparison.json')['runs']
    # Hit/miss partition already varies between unmodified launches. Compare individual
    # results within a live lock, keep the cross-launch population ranges as evidence.
    old=[]
    for name in ('placementTrial','earlyCoreTrial','closeBlocksTrial','combinedLoadTrial'):
        for f in sorted((ROOT/'.local'/name).glob('B?/FasterSaveAndStartupLoading.log')):
            s=features(read(f))['summaries']['BSStringPoolFast']
            c=re.search(r'CI \d+ \(hits \d+, misses (\d+), fb 0\), CS (\d+) \(hits (\d+), misses (\d+), fb 0\)',s)
            check(c,'old control')
            old.append(dict(zip(('ci_misses','calls','hits','misses'),map(int,c.groups()))))
    check(old and len({x['calls'] for x in old+[r['strings'] for r in runs]})==1,'exact request population')
    ranges={}
    for k in ('calls','hits','misses','ci_misses'):
        prior=[x[k] for x in old]
        now=[r['strings'][k] for r in runs]
        ranges[k]=dict(reference=[min(prior),max(prior)],trials=now,
            outside=[r['label'] for r in runs if not min(prior)<=r['strings'][k]<=max(prior)])
    store(out/'populations.json',dict(baseline_runs=len(old),counts=ranges))
    store(out/'drives.json',report(t))
    effects={}
    for k in ('mo_to_ready','mo_to_game','game_to_input','input_to_data','data_to_menu','input_to_menu','life','cpu'):
        a,b=([round(r['seconds'][k],6) for r in runs[1:] if r['strings']['fast']==f] for f in (0,1))
        effects[k]=dict(base=a,direct=b,mean_change=round(mean(b)-mean(a),6))
    store(out/'effect.json',effects)
    print(effects['mo_to_ready'],effects['input_to_data'],effects['cpu'])


if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('path',type=Path)
    p.add_argument('mode',type=int,nargs='?')
    p.add_argument('--out',type=Path)
    args=p.parse_args()
    if args.out:verify(args.path,args.out)
    else:print(activity(args.path,args.mode))
