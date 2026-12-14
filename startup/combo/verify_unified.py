"""Compare scoped metadata reads and path buffers on top of a validated catalog."""
import argparse
import hashlib
from pathlib import Path
from statistics import mean,median
import sys
ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT/'startup'),str(ROOT/'startup/trace'),str(ROOT)]
from combo.compare import load,read,check
from combo.disk_report import report
from records.verify import store
from ties.verify import analyze
from walkcache.verify_mapper import inspect as mapper,audit as catalog
from schedule.verify_early import activity as early
from patterns.verify import trial as patterns
from verify_ini import activity as settings
from meta.verify import activity as metadata
from scratchio.verify import activity as buffers
from pixels.verify import inspect as images
from resolve.verify import counters as forms

CACHE=['CACHE']*2+['LOAD']*6
FAST=[0,0,0,1,1,0,0,1]


def verify_client(text,module,pid,local,prepared=False):
    check(not prepared or local,'invalid client combination')
    version='0-1-3-0' if prepared else '0-1-2-0' if local else '0-1-1-0'
    check(module+' v'+version in text,'unexpected optional plugin build')
    if not local:return None
    import re
    found=re.findall(r'(?m)^.*?\bSTARTUPLINK1 (\d+) (true|false) (\d+)\s*$',text)
    check(len(found)==1 and int(found[0][0])==pid,'missing client route')
    _,near,size=found[0]
    count={'SkyrimStartupForms':14,'SkyrimStartupPixels':28}[module]
    check(int(size)==(0 if near=='true' else count),'inconsistent optional allocation')
    result=dict(local=near=='true',bytes=int(size))
    if prepared:
        check(bool(local),'unverified build')
        proof=re.findall(r'(?m)^\[.+?\]\s+\[\s*(\d+)\s*\]\s+\[I\] STARTUPPREP1 (\d+) (\d+) (\d+) (\d+)\s*$',text)
        check(len(proof)==1 and text.count('STARTUPPREP1')==1,'preparation log')
        logger,process,tid,state,route=map(int,proof[0])
        check(logger==tid and tid>0 and process==pid,'preparation identity')
        check((state,route) in {(1,1),(2,2),(3,3),(4,3)} and (route==1)==result['local'],
              'unexpected preparation state')
        check('idle:' not in text and 'preparation unavailable' not in text,'inactive client')
        result.update(tid=tid,phase=state,source=route)
    return result


def storage_fallback(raw,event):
    import re
    lines=[s.strip() for s in raw.splitlines() if s.strip()]
    messages=['[I] SkyrimStartupForms v0-1-2-0',
              '[W] StartupForms idle: no compatible SKSE storage. Retaining original lookups.',
              '[W] StartupForms idle: mode, module identity or call conflict']
    prefix=r'\[\d{2}:\d{2}:\d{2}\.\d{3}\] \[\s*(\d+)\] '
    check(len(lines)==len(messages),'unexpected fallback events')
    ids=set()
    for line,message in zip(lines,messages):
        match=re.fullmatch(prefix+re.escape(message),line)
        check(match,'unexpected fallback event')
        ids.add(int(match.group(1)))
    check(len(ids)==1 and min(ids)>0,'unexpected fallback thread')
    forms(raw,event['pid'],event['tid'],'off',False)
    return dict(active=False,reason='no_compatible_storage',tid=min(ids))


def activity(d,*,installed=False,full_after_audit=False,local=False,audited=None,forms_idle=False,prepared=False,
             observe_metadata=False):
    check(not (prepared and forms_idle),'invalid fallback mode')
    j=int(d.name[1:])-1
    event=load(d/'arrival.json')
    links={}
    for module,check_log in [('SkyrimStartupForms',forms),('SkyrimStartupPixels',images)]:
        raw=read(d/(module+'.log'))
        if forms_idle and module=='SkyrimStartupForms':
            check(installed and local and audited is not None and (d/'cpu.diagsession').is_file()
                  and not (d/'save.json').is_file(),'expected a diagnostic only')
            links[module]=storage_fallback(raw,event)
            continue
        links[module]=verify_client(raw,module,event['pid'],local,prepared)
        if prepared:
            check((links[module]['tid']==event['tid'])==(check_log==images),'wrong event thread')
        check_log(raw,event['pid'],event['tid'],'fast',(d/'save.json').is_file())
    fast=1 if installed or (full_after_audit and j) else FAST[j]
    enabled=bool(j or installed)
    if observe_metadata:
        check(installed and local and not forms_idle and audited is not None, 'observation scope')
    meta_mode=0 if observe_metadata else int(not j or fast)
    m=metadata(d,meta_mode,d.parent/'metadata')
    b=buffers(d,fast*2 if enabled else 1)
    h=early(d)
    check(audited is None or installed,'unexpected external audit')
    reference=audited
    if installed and reference is None:
        reference=ROOT/'.local'/('compiledLocalTrial' if local else 'verifiedStartupTrial')/'B1'
    p=patterns(d,2 if enabled else 1,reference=reference)
    s=settings(d,2 if enabled else 1)
    check(h['fast']==p['fast']==s['fast']==int(enabled),'baseline changed')
    check(m['fast']==meta_mode and b['fast']==fast,'mixed startup tests')
    result=dict(unified=dict(fast=fast),metadata=m,storage=b,early=h,patterns=p,training=s)
    if local:result['links']=links
    return result


def inspect(d,r,*,installed=False,full_after_audit=False,local=False,audited=None,forms_idle=False,prepared=False,
            cache_order=None,catalog_series=None,observe_metadata=False):
    mapper(d,r,CACHE if cache_order is None else cache_order,first_mode=2 if installed else 1,
           catalog_series=catalog_series)
    x=activity(d,installed=installed,full_after_audit=full_after_audit,local=local,audited=audited,forms_idle=forms_idle,prepared=prepared,
               observe_metadata=observe_metadata)
    r.update(x)
    h,p,s,m=(x[k] for k in ('early','patterns','training','metadata'))
    check(r['ini']['signature']==s['signature'] and r['ini']['skipped']==s['skipped'],'ini report')
    r['seconds'].update(mapping=r['mapper']['check_seconds'],early_init=h['us']/1e6,
                          ini_data=s['data_us']/1e6,ini_profile=s['global_us']/1e6,
                          pg_plan=p['plan']/1e3,pg_total=p['total']/1e3,
                          metadata_duration=m['duration'],metadata_release=m['cleanup'])


def measures(rows):
    check([r['unified']['fast'] for r in rows]==FAST[2:],'incomplete pairs')
    result={}
    for k in ('mo_to_ready','mo_to_menu','mo_to_game','game_to_input','postpost_to_input',
              'input_to_data','data_to_menu','input_to_menu','dispatch_elapsed','dispatch_cpu',
              'mapping','early_init','ini_data','ini_profile','pg_plan','pg_total',
              'metadata_duration','metadata_release','mo_before_root'):
        a,b=([round(r['seconds'][k],6) for r in rows if r['unified']['fast']==flag] for flag in (0,1))
        result[k]=dict(base=a,unified=b,pairs=[round(y-x,6) for x,y in zip(a,b)],
            base_mean=round(mean(a),6),unified_mean=round(mean(b),6),
            base_median=median(a),unified_median=median(b),mean_change=round(mean(b)-mean(a),6))
    return result


def verify(t,out):
    tags=[f'B{j+1}' for j in range(len(FAST))]
    out.mkdir(exist_ok=True,parents=True)
    modules=['SkyrimStartupWait.dll','SkyrimStartupBulk.dll','SkyrimStartupPlacement.dll','ActiveStartup.dll']
    analyze(t,out,tags,'unified',inspect,modules,expected_modes=FAST)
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
    effects=measures(runs[2:])
    store(out/'comparison.json',obj)
    store(out/'drives.json',report(t))
    store(out/'effect.json',effects)
    for key in ('mo_to_ready','mo_to_game','game_to_input','input_to_data','data_to_menu'):
        print(key,effects[key])


if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('path',type=Path)
    p.add_argument('--out',type=Path)
    a=p.parse_args()
    if a.out:verify(a.path,a.out)
    else:
        d=a.path
        print(catalog(d.parent,d.name,CACHE))
        x=activity(d)
        print(x['metadata'],x['storage'])
