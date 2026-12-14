"""Read per-process counters for reusing capacity during path conversion."""
import argparse
from pathlib import Path
import re
from statistics import mean
import sys
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'startup'))
from combo.compare import load,read,check
from combo.disk_report import report
from records.verify import store
from schedule.verify_early import inspect as common
from ties.verify import analyze
MODES=[1,0,2,2,0,0,2]
FIELDS='pid mode claims warm checked different stored fallback relative busy'.split()


def result(text,pid,mode):
    lines=re.findall(r'(?m)^.*?\bSTARTUPSTORE1 ([\d ]+)\s*$',text)
    check(len(lines)==1,'storage metric count')
    nums=[int(x) for x in lines[0].split()]
    check(len(nums)==len(FIELDS),'storage fields')
    v=dict(zip(FIELDS,nums))
    check(mode in (0,1,2) and v['pid']==pid and v['mode']==mode and v['different']==0,
          'path conversion discrepancy or PID')
    check(v['claims']==v['checked']+v['stored'] and not v['busy'],'incomplete counters')
    check(all(v[k]<=v['claims'] for k in ('warm','relative','fallback')),'impossible total')
    if mode:
        check(0<v['warm']<=v['claims'] and v['checked'],'unused slots')
        check((v['stored']>0)==(mode==2),'comparison vs reuse')
    else:
        check(not v['claims'],'opt in')
    return dict(v,fast=int(mode==2))


def activity(d,mode):
    return result(read(d/'usvfs.log'),load(d/'session.json')['game_pid'],mode)


def inspect(d,r):
    common(d,r)
    check(r['early']['fast']==1,'placement')
    r['storage']=activity(d,MODES[int(d.name[1:])-1])


def verify(t,out):
    tags=[p.name for p in sorted(t.glob('B?')) if (p/'result.json').is_file()]
    check(len(tags) in (5,7) and tags==[f'B{i+1}' for i in range(len(tags))],'incomplete trials')
    out.mkdir(exist_ok=True,parents=True)
    analyze(t,out,tags,'storage',inspect,('SkyrimStartupWait.dll','SkyrimStartupBulk.dll',
            'SkyrimStartupPlacement.dll','ActiveStartup.dll'),expected_modes=[int(k==2) for k in MODES[:len(tags)]])
    rows=load(out/'comparison.json')['runs'][1:]
    store(out/'drives.json',report(t))
    effects={}
    for k in ('mo_to_ready','mo_to_game','game_to_input','postpost_to_input',
              'input_to_data','data_to_menu','dispatch_cpu','dispatch_elapsed'):
        a,b=([round(r['seconds'][k],6) for r in rows if r['storage']['fast']==f] for f in (0,1))
        effects[k]=dict(base=a,reuse=b,mean_change=round(mean(b)-mean(a),6))
    store(out/'effect.json',effects)
    print(effects['mo_to_ready'],effects['postpost_to_input'],effects['dispatch_cpu'])


if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('path',type=Path)
    p.add_argument('mode',nargs='?',type=int)
    p.add_argument('--out',type=Path)
    args=p.parse_args()
    if args.out:verify(args.path,args.out)
    else:print(activity(args.path,args.mode))
