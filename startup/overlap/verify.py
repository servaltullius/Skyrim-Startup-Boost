"""Require the intended parallel or serial route and validate both independent lists."""
from pathlib import Path
import argparse
import hashlib
from statistics import mean, median
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT/'startup'),str(ROOT/'startup/trace'),str(ROOT)]
from combo.compare import load,read,check
from combo.disk_report import report
from combo import verify_unified as prior
from ties.verify import analyze
from records.verify import store
from recycle.verify import parse
from walkcache.verify_mapper import log
from startup.overlap.render import script
from startup.walkcache.build_addon import script_settings

ORDER=('compared','compared','serial','used','used','serial','serial','used')
FAST=[int(s=='used') for s in ORDER]


def examine(x,state):
    check(x['state']==state,'route not active: '+str(x))
    if state=='compared':
        check(x['matched'] is True,'agreement')
    if state in ('compared','used'):
        check(0<=x['age_seconds']<8 and 0<=x['read_seconds']<8 and
              0<=x['wait_seconds']<8 and 0<=x['start_seconds']<8,'time')
    if state=='used':check('serial_seconds' not in x,'extra scan')
    else:check(0<x['serial_seconds']<8,'serial')
    return dict(**x,fast=int(state=='used'))


def other_components(d,*,installed=False):
    t=load(d/'arrival.json')
    pid=load(d/'session.json')['game_pid']
    check(pid==t['pid'] and pid>0,'game PID')
    raw=read(d/'PGLite.log')
    check(raw.count('StartupReuse1 ')==2,'pool phases')
    mode=1 if d.name=='B1' and not installed else 2
    data=parse(raw,pid,t['tid'],mode,'pgData')
    face=parse(raw,pid,None,mode,'pgFace')
    check(data['tid']!=face['tid'],'thread identity')
    return dict(data=data,face=face)


def read_overlap(d):
    runs=log(d.parent,d.name)
    check(runs[1]['event']=='mapping','no mapping')
    return examine(runs[1]['inventory_check'],ORDER[int(d.name[1:])-1])


def inspect(d,r):
    prior.inspect(d,r,full_after_audit=True,local=True)
    r['pool']=other_components(d)
    r['overlap']=read_overlap(d)


def stats(rows):
    check([x['overlap']['fast'] for x in rows]==FAST[2:],'pairs')
    result={}
    for name in ('mapping','mo_before_root','root_build','mappings_to_game','mo_to_game',
                 'game_to_input','input_to_data','data_to_menu','mo_to_ready','dispatch_elapsed','dispatch_cpu'):
        a,b=([round(r['seconds'][name],6) for r in rows if r['overlap']['fast']==v] for v in (0,1))
        result[name]=dict(serial=a,overlap=b,pairs=[round(y-x,6) for x,y in zip(a,b)],
            serial_mean=round(mean(a),6),overlap_mean=round(mean(b),6),serial_median=median(a),
            overlap_median=median(b),mean_change=round(mean(b)-mean(a),6))
    return result


def verify(t,out):
    tags=['B'+str(i+1) for i in range(len(ORDER))]
    out.mkdir(exist_ok=True,parents=True)
    modules=['SkyrimStartupWait.dll','SkyrimStartupBulk.dll','SkyrimStartupPlacement.dll','ActiveStartup.dll']
    analyze(t,out,tags,'overlap',inspect,modules,expected_modes=FAST)
    obj=load(out/'comparison.json')
    runs=obj['runs']
    obj.pop('warm')
    obj['preparation']=tags[:2]
    for name,filename,folder in (('mapper','StartupCatalog.py',t),('meta','StartupMetadata.py',t/'metadata')):
        record=load(folder/(name+'.json'))
        raw=(t/'held'/filename).read_bytes()
        check(record['script']==hashlib.sha256(raw).hexdigest(),'retired script')
        if name=='mapper':
            check(script(script_settings(raw))==raw,'mapper reproducibility')
        obj[name]=record
    check(obj['meta']==load(t/'metadata/meta-after.json'),'meta files')
    before=load(ROOT/'verification/reuseLocal/comparison.json')
    check(obj['plugins']==before['plugins'] and obj['vfs']==before['vfs'],'plugin or vfs changed')
    check(runs[-1]['save']['frames']>200 and runs[-1]['navigation']['indices']==[0,1,0],'input')
    for r in runs[1:]:
        check(r['training']['metrics']['used']==runs[0]['training']['metrics']['checked'],'predictions')
        check(r['metadata']['metadata']==runs[0]['metadata']['metadata'],'mod metadata')
    diff=stats(runs[2:])
    store(out/'comparison.json',obj)
    store(out/'drives.json',report(t))
    store(out/'effect.json',diff)
    for k in ('mapping','mo_to_game','mo_to_ready'):print(k,diff[k])


if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('path',type=Path)
    p.add_argument('--out',type=Path)
    args=p.parse_args()
    if args.out:verify(args.path,args.out)
    else:
        d=args.path
        prior.catalog(d.parent,d.name,prior.CACHE)
        print(prior.activity(d,full_after_audit=True,local=True)['links'])
        print('data us',other_components(d)['data']['us'])
        print(read_overlap(d))
