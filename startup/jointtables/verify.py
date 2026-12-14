"""Validate the three independent reuse changes with the unmodified directory entry path."""
from pathlib import Path
import argparse, sys
ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT/'startup'),str(ROOT/'startup/trace'),str(ROOT)]
from buffers.verify import (data,stats,ORDER,PIN,analyze,check,compatibility,
                            diff,load,prior,report,routes,same_errors,store)
from sharedstrings.verify import details,MODULE
from stacks.early import validate_launch
from stacks.elapsed import segment,STAGES


def collect(d):
    common=details(d)
    catalog=routes(d)
    check(all(common[k]==catalog[k] for k in ('branch','pages')),'different page checks')
    p=data(d,with_entries=False)
    j=int(d.name[1:])-1
    check(p['fast']==common['strings']['fast']==ORDER[j] and
          (j<2 or p['fast']==catalog['shared']['fast']),'mixed state')
    check((d/'cpu.diagsession').exists()==(j<2),'trace mixed into comparison')
    if j<2:
        validate_launch(d)
    return dict(**common,shared=catalog['shared'],scene_counts=catalog['scene_counts'],buffers=p)


def inspect(d,r):
    prior.inspect(d,r,full_after_audit=True,local=True)
    r.update(collect(d))


def identities(doc):
    def previous(name):return load(ROOT/('verification/'+name+'/comparison.json'))
    base=previous('formPages')
    dirs=previous('shareddirs')
    buf=previous('buffers')
    tables=previous('sharedstrings')
    expected={**base['plugins'],'PGLite.dll':buf['plugins']['PGLite.dll'],
              MODULE+'.dll':tables['plugins'][MODULE+'.dll']}
    check(doc['plugins']==expected and doc['plugins']['EngineFixes.dll']==PIN and
          doc['vfs']==dirs['vfs'] and doc['vfs']!=buf['vfs'],'wrong tested binaries')


def verify(t,out):
    out.mkdir(parents=True,exist_ok=True)
    tags=['B'+str(i+1) for i in range(len(ORDER))]
    modules=['SkyrimStartupWait.dll','SkyrimStartupBulk.dll','SkyrimStartupPlacement.dll','ActiveStartup.dll']
    analyze(t,out,tags,'buffers',inspect,modules,expected_modes=ORDER)
    doc=load(out/'comparison.json')
    identities(doc)
    check(load(t/'metadata/meta.json')==load(t/'metadata/meta-after.json'),'metadata')
    rows=doc['runs']
    check([r['mapper']['mode'] for r in rows]==['CACHE','CACHE']+['LOAD']*6,'cache states')
    check(len({r['shared']['stamp'] for r in rows})==1,'inventory changed')
    doc.update(compatibility=compatibility(t,rows),pg_errors=same_errors(t,tags),
               preparation=tags[:2],comparison=tags[2:])
    doc.pop('warm')
    check(rows[-1]['save']['frames']>200 and rows[-1]['navigation']['indices']==[0,1,0] and
          all('save' in rows[-1][k] for k in ('pages','strings')),'interactive')
    for r,event in zip(rows,load(out/'dispatch.json'),strict=True):
        r['timeline']=segment(r,event)
    for r in rows[1:]:
        check(r['training']['metrics']['used']==rows[0]['training']['metrics']['checked'],'predictions')
        check(r['metadata']['metadata']==rows[0]['metadata']['metadata'],'readback')
    s=stats(rows[2:])
    def group(fn):
        return diff(*[[round(fn(r),6) for r in rows[2:] if r['buffers']['fast']==m] for m in (0,1)])
    for stage in STAGES:
        s['time_'+stage]=group(lambda r:r['timeline'][stage])
    s['map_seconds']=group(lambda r:r['shared']['seconds'])
    s['pool_mib']=group(lambda r:r['strings']['mib'])
    store(out/'effect.json',s)
    store(out/'drives.json',report(t))
    store(out/'comparison.json',doc)
    for k,v in s.items():print(k,v['baseline_mean'],v['optimized_mean'],v['pairs'])


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('folder',type=Path)
    parser.add_argument('--out',type=Path)
    a=parser.parse_args()
    if a.out:
        verify(a.folder,a.out)
    else:
        d=a.folder
        prior.catalog(d.parent,d.name,prior.CACHE)
        prior.activity(d,full_after_audit=True,local=True)
        c=collect(d)
        print(c['scene_counts'],c['shared']['mode'],c['strings']['mode'],c['strings']['verified'],
              c['buffers']['fast'],c['buffers']['time_ms'])
