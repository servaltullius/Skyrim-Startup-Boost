"""Failure accounting only. Never promote a set containing inactive helpers."""
import argparse
from pathlib import Path
if __package__:
    from . import verify as run
else:
    import verify as run
from combo.full import verify_restore,delivery
from combo.boost import combined_run,check_runs
from records.verify import dual,record,compare_record
from resolve.verify import counters
from shaders.review import reference_for
from ties.verify import ties

check,load,read=run.check,run.load,run.read
extra=('SkyrimStartupWait.dll','SkyrimStartupBulk.dll','SkyrimStartupPlacement.dll','ActiveStartup.dll')


def inactive(d):
    event=load(d/'arrival.json')
    r=combined_run(d.parent,d.name,modules=('SkyrimStartupForms.dll','SkyrimStartupPixels.dll',*extra))
    f=read(d/'SkyrimStartupForms.log')
    lines=f.splitlines()
    check(len(lines)==3 and 'SkyrimStartupForms v0-1-1-0' in lines[0] and
          'StartupForms idle: no compatible SKSE storage. Retaining original lookups.' in lines[1] and
          'StartupForms idle: mode, module identity or call conflict' in lines[2],'unrecognized failure')
    r['resolver']=counters(f,event['pid'],event['tid'],'off')
    r['pixels']=run.prior.images(read(d/'SkyrimStartupPixels.log'),event['pid'],event['tid'],'fast',False)
    r['ties']=ties(d)
    r['records']=record(d)
    run.prior.mapper(d,r,run.prior.CACHE)
    r['metadata']=run.prior.metadata(d,1,d.parent/'metadata')
    r['storage']=run.prior.buffers(d,2)
    r['early']=run.prior.early(d)
    r['patterns']=run.prior.patterns(d,2)
    r['training']=run.prior.settings(d,2)
    check(all(r[k]['fast']==1 for k in ('metadata','storage','early','patterns','training')),'other failure')
    r['pool']=run.activity(d)
    a=r['pool']
    r['seconds'].update(pool_data=a['data']['us']/1e6,pool_face=a['face']['us']/1e6,
        pool_total=(a['data']['us']+a['face']['us'])/1e6,
        pg_plan=r['patterns']['plan']/1e3,pg_total=r['patterns']['total']/1e3)
    return r


def summarize(t,out):
    rows=[]
    failed=[]
    ref=load(run.ROOT/'verification/prescan/comparison.json')['runs'][1]
    for i in range(1,9):
        tag='B'+str(i)
        d=t/tag
        if 'StartupForms idle:' in read(d/'SkyrimStartupForms.log'):
            r=inactive(d)
            failed.append(tag)
        else:
            r=dual(t,tag,extra)
            r['ties']=ties(d)
            r['records']=record(d)
            run.inspect(d,r)
        compare_record(ref['records'],r['records'])
        r['listeners_ms']={v['plugin']:round(v['observed_ms'],3) for v in delivery(d)['rows']}
        rows.append(r)
    check(failed,'use the regular validator for successful runs')
    check(rows[-1]['save']['frames']>200 and rows[-1]['navigation']['indices']==[0,1,0],'gameplay check')
    check_runs(rows,reference_for(t,rows,load(run.ROOT/'verification/pixels/comparison.json')['runs'][3]))
    check(load(t/'metadata/meta.json')==load(t/'metadata/meta-after.json'),'metadata changes')
    obj=dict(status='non_comparable',inactive_forms=failed,all_runs=rows,
             effects_including_fallback=run.effects(rows[2:]),restoration=verify_restore(t))
    out.mkdir(exist_ok=True,parents=True)
    run.store(out/'interrupted.json',obj)
    for r in rows:
        print(r['label'],r['seconds']['mo_to_ready'],r['seconds']['pool_data'],r['listeners_ms']['SkyPatcher.dll'])
    print('Different behavior in',failed,'not a valid controlled speedup')


if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('path',type=Path)
    p.add_argument('--out',type=Path,required=True)
    a=p.parse_args()
    summarize(a.path,a.out)
