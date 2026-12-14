"""Measure time bounded, module-local, same-size reuse after a counted dry run."""
import argparse
import hashlib
from pathlib import Path
import re
from statistics import mean,median
import sys
ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT/'startup'),str(ROOT/'startup/trace'),str(ROOT)]
from combo.compare import load,read,check
from combo.disk_report import report
from records.verify import store
from ties.verify import analyze
from combo import verify_unified as prior

MODES=[1,0,0,2,2,0,0,2]
FAST=[int(m==2) for m in MODES]
FIELDS='pid tid mode active requests eligible offered caught possible reused checked rejected unsized peak drained released us'.split()


def parse(text,pid,tid,mode,label):
    lines=re.findall(r'(?m)^.*?\bStartupReuse1 '+re.escape(label)+r' ([\d ]+)\s*$',text)
    check(len(lines)==1,'missing or repeated phase '+label)
    nums=[int(i) for i in lines[0].split()]
    check(len(nums)==len(FIELDS),'bad pool columns')
    s=dict(zip(FIELDS,nums))
    check(pid>0 and s['pid']==pid and s['tid']>0 and (tid is None or tid==s['tid']),'different game or thread')
    check(mode in (0,1,2) and s['mode']==mode and s['active']==int(mode!=0),'unverified pool mode')
    check(0<s['us']<120_000_000 and s['peak']<=512*1024 and not s['rejected'],'capacity or allocation size')
    check(s['requests']>=s['eligible']>=s['possible'] and
          s['offered']>=s['caught']==s['possible']+s['drained'],'lost pointers')
    if not mode:
        check(not any(nums[4:-1]),'unexpected activity')
    else:
        check(s['possible']>0 and s['peak']>0 and min(s['caught'],1024)<=s['checked']<=s['caught'],'incomplete pool')
        if mode==1:
            check(not s['released'] and not s['reused'] and s['checked']==s['caught'],'reuse in dry run')
        else:
            check(s['possible']==s['reused'] and s['drained']==s['released'],'leftover allocations')
    return s


def activity(d):
    j=int(d.name[1:])-1
    check(0<=j<len(MODES) and d.name=='B'+str(j+1),'trial tag')
    x=load(d/'arrival.json')
    check(x['pid']==load(d/'session.json')['game_pid'],'PID')
    mode=MODES[j]
    text=read(d/'PGLite.log')
    check(text.count('StartupReuse1 ')==2,'phase count')
    primary=parse(text,x['pid'],x['tid'],mode,'pgData')
    face=parse(text,x['pid'],None,mode,'pgFace')
    check(face['tid']!=primary['tid'],'face registration thread')
    return dict(fast=FAST[j],data=primary,face=face)


def inspect(d,r,*,local=False):
    prior.inspect(d,r,full_after_audit=True,local=local)
    a=r['pool']=activity(d)
    r['seconds'].update(pool_data=a['data']['us']/1e6,pool_face=a['face']['us']/1e6,
          pool_total=(a['data']['us']+a['face']['us'])/1e6)


def effects(rows):
    check([r['pool']['fast'] for r in rows]==FAST[2:],'incomplete pairs')
    result={}
    for k in ('mo_to_ready','mo_to_game','game_to_input','input_to_data','data_to_menu','dispatch_elapsed',
              'dispatch_cpu','pg_plan','pg_total','pool_data','pool_face','pool_total','pg_main_wait'):
        a,b=([round(r['seconds'][k],6) for r in rows if r['pool']['fast']==flag] for flag in (0,1))
        result[k]=dict(base=a,reuse=b,pairs=[round(y-x,6) for x,y in zip(a,b)],
            base_mean=round(mean(a),6),reuse_mean=round(mean(b),6),
            base_median=median(a),reuse_median=median(b),mean_change=round(mean(b)-mean(a),6))
    return result


def verify(t,out,*,local=False):
    tags=[f'B{j+1}' for j in range(len(MODES))]
    out.mkdir(exist_ok=True,parents=True)
    modules=['SkyrimStartupWait.dll','SkyrimStartupBulk.dll','SkyrimStartupPlacement.dll','ActiveStartup.dll']
    analyze(t,out,tags,'pool',lambda d,r:inspect(d,r,local=local),modules,expected_modes=FAST)
    obj=load(out/'comparison.json')
    runs=obj['runs']
    obj.pop('warm')
    obj.update(preparation=tags[:2])
    for name,filename,folder in (('mapper','StartupCatalog.py',t),('meta','StartupMetadata.py',t/'metadata')):
        record=load(folder/(name+'.json'))
        check(record['script']==hashlib.sha256((t/'held'/filename).read_bytes()).hexdigest(),'plugin digest')
        obj[name]=record
    check(obj['meta']==load(t/'metadata/meta-after.json'),'physical metadata')
    check('PGLite.dll' in obj['plugins'] and 'SkyrimLoadTrace.dll' in obj['plugins'],'overlay')
    check(runs[-1]['save']['frames']>200 and runs[-1]['navigation']['indices']==[0,1,0],'save and selection')
    for r in runs[1:]:
        check(r['training']['metrics']['used']==runs[0]['training']['metrics']['checked'],'different prediction count')
        check(r['metadata']['metadata']==runs[0]['metadata']['metadata'],'metadata')
    change=effects(runs[2:])
    store(out/'comparison.json',obj)
    store(out/'drives.json',report(t))
    store(out/'effect.json',change)
    for key in ('mo_to_ready','data_to_menu','pool_data','pool_face','pool_total'):
        print(key,change[key])


def main(local=False):
    p=argparse.ArgumentParser()
    p.add_argument('path',type=Path)
    p.add_argument('--out',type=Path)
    args=p.parse_args()
    if args.out:verify(args.path,args.out,local=local)
    else:
        d=args.path
        prior.catalog(d.parent,d.name,prior.CACHE)
        other=prior.activity(d,full_after_audit=True,local=local)
        if local:print(other['links'])
        print(activity(d))


if __name__=='__main__':main()
