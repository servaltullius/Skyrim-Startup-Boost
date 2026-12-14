"""Validate emitted shapes, count pass and real startup milestones."""
import argparse
from pathlib import Path
from statistics import mean
import sys
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'startup'))
from combo.compare import load,read,check
from combo.disk_report import report
from records.verify import store,fields
from schedule.verify_early import inspect as common
from ties.verify import analyze

NAME='SkyrimStartupOutlines'
MODES=[2,1,3,3,1,1,3]
# Calls on other threads go straight to the native reader. Count these separately
# and require an identical count on the measured control and subsequent runs.
KEYS=['calls','started','other','layoutMiss','packed','order']
DETAILS=['candidates','edges','lines','curves','paths','bytes','records','passed']


def validate(x,mode,pid,main,reference=None):
    check(mode in (1,2,3) and x['mode']==mode and x['pid']==pid and x['main']==main,'identity')
    check(x['armed']==1 and x['other']>=0 and not any(x[k] for k in ('error','different','reentry')),'unexpected glyph')
    check(x['calls']>=x['started']==x['packed']+x['layoutMiss'] and x['packed']>0 and x['ns']>0,'output')
    check(x['packed']>=x['passed']==x['candidates']==x['used']+x['checked'],'missing shapes')
    check(x['lines']+x['curves']==x['edges'] and x['validation']+x['collapsed']==x['records'],'outline totals')
    if mode==1:
        check(not any(x[k] for k in DETAILS+['checked','collapsed','validation']),'baseline changed')
    else:
        check(0<x['checked']<=x['passed']<=x['paths']<=x['edges']<x['records'] and x['bytes']>0,'missing comparison')
        check((x['used']>0)==(x['collapsed']>0)==(mode==3) and x['collapsed']<=x['edges']-x['paths'],
              'invalid path total')
    if reference:
        for k in KEYS+(DETAILS if mode>1 else []):
            check(x[k]==reference[k],'emitted data or count changed '+k)
    return dict(x,fast=int(mode==3))


def row(path):
    return fields(read(path/(NAME+'.log')),'Outline1')


def activity(path,mode):
    s=load(path/'session.json')
    main=fields(read(path/'SkyrimStartupPlacement.log'),'Schedule1')
    x=row(path)
    setup=fields(read(path/(NAME+'.log')),'OutlineSetup1')
    check(all(setup[k]==x[k] for k in ('pid','mode','armed','error')),'setup')
    return validate(x,mode,s['game_pid'],main['main'],row(path.parent/'B1') if path.name!='B1' else None)


def inspect(path,r):
    common(path,r)
    check(r['early']['fast']==1,'placement')
    x=activity(path,MODES[int(path.name[1:])-1])
    r['outlines']=x
    t=r['seconds']
    t['font_handler']=x['ns']/1e9
    t['input_before_worker']=t['input_to_menu']-r['placement']['worker']['life']/1e6


def verify(t,out):
    tags=[p.name for p in sorted(t.glob('B?')) if (p/'result.json').is_file()]
    check(len(tags) in (5,7) and tags==[f'B{i+1}' for i in range(len(tags))],'incomplete trials')
    out.mkdir(exist_ok=True,parents=True)
    analyze(t,out,tags,'outlines',inspect,('SkyrimStartupWait.dll','SkyrimStartupBulk.dll',
        'SkyrimStartupPlacement.dll','ActiveStartup.dll',NAME+'.dll'),expected_modes=[int(x==3) for x in MODES[:len(tags)]])
    rows=load(out/'comparison.json')['runs'][1:]
    store(out/'drives.json',report(t))
    effects={}
    for k in ('mo_to_ready','mo_to_game','game_to_input','input_to_data','input_to_menu',
              'input_before_worker','font_handler','data_to_menu'):
        a,b=([round(r['seconds'][k],6) for r in rows if r['outlines']['fast']==f] for f in (0,1))
        effects[k]=dict(base=a,grouped=b,mean_change=round(mean(b)-mean(a),6))
    store(out/'effect.json',effects)
    print(effects['mo_to_ready'],effects['font_handler'],effects['input_before_worker'])


if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('path',type=Path)
    p.add_argument('mode',nargs='?',type=int)
    p.add_argument('--out',type=Path)
    args=p.parse_args()
    if args.out:verify(args.path,args.out)
    else:print(activity(args.path,args.mode))
