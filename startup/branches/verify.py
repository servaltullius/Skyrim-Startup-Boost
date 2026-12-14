"""Verify every observed physical absence before testing sampled reuse in MO2."""
import argparse
from pathlib import Path
import re
import sys
ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT/'startup'),str(ROOT/'startup/trace'),str(ROOT)]
from combo.compare import read,load,check
from combo.disk_report import report
from combo import verify_unified as prior
from overlap.verify import other_components
from ties.verify import analyze
from records.verify import store
from compiler.verify import compatibility,diff

ORDER=(1,2,0,2,2,0,0,2)
FIELDS=('pid mode armed examined odd relative game data queries absent changes failed pending '
        'checked different used wrongCwd unknownStatus').split()


def values(text,pid,mode):
    records=re.findall(r'(?m)\bSTARTUPBRANCH1 ([^\r\n]+)',text)
    check(len(records)==1,'branch report count')
    row=list(map(int,records[0].split()))
    check(len(row)==len(FIELDS) and min(row)>=0,'report fields')
    v=dict(zip(FIELDS,row))
    check(v['pid']==pid and v['mode']==mode and mode in (0,1,2),'PID or mode')
    if not mode:
        check(not any(row[2:]),'active in baseline')
    else:
        check(v['armed']==1 and not v['failed'] and not v['pending'] and not v['different'],
              'guard failure, missing results or disagreement')
        eligible=v['game']+v['data']
        check(v['examined']>=v['odd']+v['wrongCwd']+eligible and eligible>=v['relative'] and
              0<v['absent']<=v['queries']<=v['examined'] and
              v['checked']+v['used']==eligible and v['checked']>0,'invalid coverage')
        check((mode==1 and v['used']==0) or (mode==2 and v['used']>0),'unexpected use')
    return dict(**v,fast=int(mode==2))


def branch(d):
    idx=int(d.name[1:])-1
    check(0<=idx<len(ORDER),'run order')
    return values(read(d/'usvfs.log'),load(d/'session.json')['game_pid'],ORDER[idx])


def inspect(d,r):
    prior.inspect(d,r,full_after_audit=True,local=True)
    r['pool']=other_components(d)
    r['branch']=branch(d)


def stats(rows):
    check(len(rows)==6 and [r['branch']['mode'] for r in rows]==list(ORDER[2:]),'comparison order')
    def group(fn):
        return diff(*[[round(fn(r),6) for r in rows if r['branch']['mode']==m] for m in (0,2)])
    out={k:group(lambda r:r['seconds'][k]) for k in
          ('mo_to_ready','mo_to_game','game_to_input','input_to_data','data_to_menu')}
    out['game_to_ready']=group(lambda r:r['seconds']['mo_to_ready']-r['seconds']['mo_to_game'])
    out['data_intervals']=group(lambda r:r['seconds']['input_to_data']+r['seconds']['data_to_menu'])
    for k in ('dispatch_cpu','dispatch_elapsed'):
        if all(k in r['seconds'] for r in rows):out[k]=group(lambda r:r['seconds'][k])
    for k in ('skee64.dll','PGLite.dll','OpenAnimationReplacer.dll','po3_KeywordItemDistributor.dll'):
        if all(k in r['listeners_ms'] for r in rows):
            out[k]=group(lambda r:r['listeners_ms'][k]/1000)
    return out


def same_errors(t,tags):
    from collections import Counter
    def collect(p):
        return Counter(line.split('] ',3)[-1] for line in read(p/'PGLite.log').splitlines()
                       if '[error]' in line)
    old=ROOT/'.local/referenceCompiledTrial'
    a=collect(old/'A1')
    check(a==collect(old/'A2'),'PGLite reference changed')
    for tag in tags:
        check(collect(t/tag)==a,'different PGLite errors '+tag)
    return dict(stock=['A1','A2'],errors=a.total(),matched=tags)


def verify(t,out):
    tags=[p.name for p in sorted(t.glob('B?')) if (p/'result.json').is_file()]
    check(len(tags) in (1,8) and tags==['B'+str(i+1) for i in range(len(tags))],'runs')
    modules=['SkyrimStartupWait.dll','SkyrimStartupBulk.dll','SkyrimStartupPlacement.dll','ActiveStartup.dll']
    out.mkdir(exist_ok=True,parents=True)
    analyze(t,out,tags,'branch',inspect,modules,expected_modes=[int(n==2) for n in ORDER[:len(tags)]])
    doc=load(out/'comparison.json')
    old=load(ROOT/'verification/referenceCompiled/comparison.json')
    check(old['plugins']==doc['plugins'] and set(old['vfs'])==set(doc['vfs']) and
          {k for k in old['vfs'] if old['vfs'][k]!=doc['vfs'][k]}=={'usvfs_x64.dll'},'changed module')
    check(load(t/'metadata/meta.json')==load(t/'metadata/meta-after.json'),'metadata')
    runs=doc['runs']
    check([r['mapper']['mode'] for r in runs]==(['CACHE','CACHE']+['LOAD']*6)[:len(tags)],'cache states')
    doc['compatibility']=compatibility(t,runs)
    doc['pg_errors']=same_errors(t,tags)
    doc.pop('warm')
    doc['preparation']=tags[:2]
    doc['comparison']=tags[2:]
    if len(tags)==8:
        check(runs[-1]['save']['frames']>200 and runs[-1]['navigation']['indices']==[0,1,0],'input')
        for r in runs[1:]:
            check(r['training']['metrics']['used']==runs[0]['training']['metrics']['checked'],'predictions')
            check(r['metadata']['metadata']==runs[0]['metadata']['metadata'],'mod metadata')
        s=stats(runs[2:])
        store(out/'effect.json',s)
        for k,v in s.items():print(k,v['baseline_mean'],v['optimized_mean'],v['pairs'])
    store(out/'drives.json',report(t))
    store(out/'comparison.json',doc)


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('folder',type=Path)
    parser.add_argument('--out',type=Path)
    a=parser.parse_args()
    if a.out:verify(a.folder,a.out)
    else:
        d=a.folder
        prior.catalog(d.parent,d.name,prior.CACHE)
        prior.activity(d,full_after_audit=True,local=True)
        other_components(d)
        print(branch(d))
