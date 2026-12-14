"""Verify physical absence only after live MO2 routing."""
import argparse
from pathlib import Path
from functools import partial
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
FIELDS='pid mode armed probed absent changes failed examined eligible used relative checked different pending foreign'.split()


def result(text,pid,mode,*,raw=False):
    tag='STARTUPRAW1' if raw else 'STARTUPROOT1'
    lines=re.findall(r'(?m)^.*?\b'+tag+r' ([\d ]+)\s*$',text)
    check(len(lines)==1,'root metric count')
    nums=[int(x) for x in lines[0].split()]
    check(len(nums)==len(FIELDS),'root fields')
    v=dict(zip(FIELDS,nums))
    check(mode in (0,1,2) and v['pid']==pid and v['mode']==mode,'mode or process')
    check(not any(v[k] for k in ('different','pending','failed')),'status difference or incomplete proof')
    check(v['eligible']==v['checked']+v['used'],'unverified counters')
    check(v['relative']<=v['eligible'] and v['eligible']+v['foreign']<=v['examined'] and
          v['absent']<=v['probed']<=v['examined'],'impossible total')
    generations=min(v['changes']+1,33) if raw else 1
    check(v['changes']<=(33 if raw else 1) and v['probed']<=64*generations,'invalid generations')
    if raw and mode==2:
        check(v['checked']>=8 and v['eligible']<=128*v['checked'],'insufficient validation')
    if mode:
        check(v['armed']==1 and v['checked'] and v['absent'],'no candidates')
        check((v['used']>0)==(mode==2),'used during verification or no hits')
    else:
        check(not any(nums[2:]),'activity while disabled')
    return dict(v,fast=int(mode==2))


def activity(d,mode,*,raw=False):
    return result(read(d/'usvfs.log'),load(d/'session.json')['game_pid'],mode,raw=raw)


def inspect(d,r,*,raw=False):
    common(d,r)
    check(r['early']['fast']==1,'placement')
    r['raw' if raw else 'roots']=activity(d,MODES[int(d.name[1:])-1],raw=raw)


def audit_only(t,out,*,raw=False):
    check([p.name for p in t.glob('B?') if (p/'result.json').is_file()]==['B1'],'unexpected runs')
    out.mkdir(exist_ok=True,parents=True)
    analyze(t,out,['B1'],'raw' if raw else 'roots',partial(inspect,raw=raw),('SkyrimStartupWait.dll','SkyrimStartupBulk.dll',
            'SkyrimStartupPlacement.dll','ActiveStartup.dll'),expected_modes=[0])
    print(activity(t/'B1',1,raw=raw))


def verify(t,out,*,raw=False):
    key='raw' if raw else 'roots'
    tags=[p.name for p in sorted(t.glob('B?')) if (p/'result.json').is_file()]
    check(len(tags) in (5,7) and tags==[f'B{i+1}' for i in range(len(tags))],'incomplete trials')
    out.mkdir(exist_ok=True,parents=True)
    analyze(t,out,tags,key,partial(inspect,raw=raw),('SkyrimStartupWait.dll','SkyrimStartupBulk.dll',
            'SkyrimStartupPlacement.dll','ActiveStartup.dll'),expected_modes=[int(k==2) for k in MODES[:len(tags)]])
    rows=load(out/'comparison.json')['runs'][1:]
    store(out/'drives.json',report(t))
    effects={}
    for k in ('mo_to_ready','mo_to_game','game_to_input','postpost_to_input',
              'input_to_data','data_to_menu','dispatch_cpu','dispatch_elapsed'):
        a,b=([round(r['seconds'][k],6) for r in rows if r[key]['fast']==f] for f in (0,1))
        effects[k]=dict(base=a,reuse=b,mean_change=round(mean(b)-mean(a),6))
    store(out/'effect.json',effects)
    print(effects['mo_to_ready'],effects['postpost_to_input'],effects['dispatch_cpu'])


def main(*,raw=False):
    p=argparse.ArgumentParser()
    p.add_argument('path',type=Path)
    p.add_argument('mode',nargs='?',type=int)
    p.add_argument('--out',type=Path)
    args=p.parse_args()
    if args.out and args.mode==1:audit_only(args.path,args.out,raw=raw)
    elif args.out:verify(args.path,args.out,raw=raw)
    else:print(activity(args.path,args.mode,raw=raw))


if __name__=='__main__':main()
