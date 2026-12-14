"""Verify copy removal against a full conversion pass and paired record digests."""
from pathlib import Path
import argparse,sys,re
ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT/'startup'),str(ROOT/'startup/trace'),str(ROOT)]
from shareddirs.verify import (routes,check,load,read,prior,other_components,analyze,
                               PIN,diff,compatibility,same_errors,store,report)

ORDER=(0,1,0,1,1,0,0,1)
SHARED=(0,0,1,1,1,1,1,1)
E='pid mode texts ascii converted checked different moved bytes fallback'.split()
G='pid fast audit inserts growth old extra moves reserved'.split()
P='pid fast audit short spill records slots links members values digest families variants'.split()


def row(text,name,cols):
    hits=re.findall(r'(?m)\b'+name+r' ([^\r\n]+)',text)
    check(len(hits)==1,'missing or duplicate '+name)
    numbers=list(map(int,hits[0].split()))
    check(len(numbers)==len(cols) and min(numbers)>=0,'field drift '+name)
    return dict(zip(cols,numbers))


def entries(raw,pid,mode):
    x=row(raw,'STARTUPENTRY1',E)
    check(x['pid']==pid and x['mode']==mode and not x['different'],'wrong VFS mode or conversion')
    check(x['ascii']+x['converted']+x['fallback']==x['texts'],'missing decisions')
    if not mode:
        check(not any(x[k] for k in E[2:]),'unexpected optimized entry')
    elif mode==1:
        check(x['texts']>0 and x['bytes']>0 and x['checked']>x['texts'] and not x['moved'],'unverified transfer')
    else:
        check(mode==2 and x['texts']>0 and x['moved']>0 and x['bytes'] and not x['checked'],'inactive transfer')
    return x


def groups(text,pid,fast,audit):
    x=row(text,'StartupGroup1',G)
    p=row(text,'StartupGroup2',P)
    check(all((d['pid'],d['fast'],d['audit'])==(pid,fast,audit) for d in (x,p)),'wrong group mode or pid')
    check(x['inserts']>=x['growth']>0 and x['reserved']<=48*1024*1024,'capacity budget')
    if fast:
        check(0<x['moves']<=x['inserts'] and 0<x['extra']<=x['reserved'] and p['short']>0,'inactive')
    else:
        check(not any([x['moves'],x['extra'],x['reserved'],p['short'],p['spill']]),'baseline changed')
    if audit:
        check(x['inserts']==p['records']<=p['slots'] and 0<p['links']<=p['records'] and
              p['members']>=p['families']>0 and p['values'] and p['digest'],'missing check')
    else:
        check(not any(p[k] for k in P[5:9]) and
              (p['values'],p['digest'])==(14695981039346656037,0x6a09e667f3bcc909),'audit still running')
    found=re.findall(r'Found (\d+) record model uses of (\d+) meshes',text)
    families=re.findall(r'Planned (\d+) mesh families with (\d+) variant paths',text)
    check(len(families)==len(found)==1 and int(found[0][0])==x['inserts'] and
          tuple(map(int,families[0]))==(p['families'],p['variants']),'counts')
    elapsed=re.findall(r'Data-load work done in (\d+) ms: offline output (\d+) ms, uses (\d+) ms, plan (\d+) ms, streams (\d+) ms, records (\d+) ms',text)
    check(len(elapsed)==1,'time breakdown')
    return dict(append=x,plan=p,meshes=int(found[0][1]),
        time_ms=dict(zip(('all','offline','uses','plan','streams','records'),map(int,elapsed[0]))))


def data(d,*,with_entries=True):
    j=int(d.name[1:])-1
    check(d.name=='B'+str(j+1) and 0<=j<len(ORDER),'unexpected run')
    fast=ORDER[j]
    pid=load(d/'session.json')['game_pid']
    raw=read(d/'usvfs.log')
    if with_entries:
        e=entries(raw,pid,1 if j==0 else fast*2)
    else:
        check('STARTUPENTRY1' not in raw,'unexpected VFS entry build')
        e=None
    p=groups(read(d/'PGLite.log'),pid,fast,int(j<2))
    if j:
        original=d.parent/'B1'
        ref=groups(read(original/'PGLite.log'),load(original/'session.json')['game_pid'],0,1)
        check(p['meshes']==ref['meshes'] and p['append']['inserts']==ref['append']['inserts'] and
              all(p['plan'][k]==ref['plan'][k] for k in ('families','variants')),'record counts changed')
        if j==1:
            check(all(p['plan'][k]==ref['plan'][k] for k in ('records','links','members','values','digest')),
                  'record, model, texture, order or family changed')
    return dict(fast=fast,entries=e,**p)


def inspect(d,r):
    prior.inspect(d,r,full_after_audit=True,local=True)
    r['pool']=other_components(d)
    r.update(routes(d,order=SHARED))
    r['buffers']=data(d)


def stats(rows):
    check([r['buffers']['fast'] for r in rows]==list(ORDER[2:]),'incomplete pairs')
    def group(fn):
        return diff(*[[round(fn(r),6) for r in rows if r['buffers']['fast']==m] for m in (0,1)])
    out={k:group(lambda r:r['seconds'][k]) for k in
         ('mo_to_ready','mo_to_game','game_to_input','input_to_data','data_to_menu','dispatch_elapsed',
          'dispatch_cpu','mapping','pg_main_wait','pg_total','oar_reported_sum')}
    out['game_to_ready']=group(lambda r:r['seconds']['mo_to_ready']-r['seconds']['mo_to_game'])
    out['after_input']=group(lambda r:r['seconds']['input_to_data']+r['seconds']['data_to_menu'])
    for name in ('uses','plan','streams','offline','records'):
        out['pg_'+name]=group(lambda r:r['buffers']['time_ms'][name]/1000)
    for k in ('PGLite.dll','OpenAnimationReplacer.dll','po3_KeywordItemDistributor.dll',
              'FasterCellLookup.dll','SexLabUtil.dll'):
        if all(k in r['listeners_ms'] for r in rows):out[k]=group(lambda r:r['listeners_ms'][k]/1000)
    return out


def verify(t,out,vfs,pg):
    check(all(re.fullmatch('[0-9A-F]{64}',x) for x in (vfs,pg)),'digest')
    tags=['B'+str(i+1) for i in range(len(ORDER))]
    modules=['SkyrimStartupWait.dll','SkyrimStartupBulk.dll','SkyrimStartupPlacement.dll','ActiveStartup.dll']
    out.mkdir(parents=True,exist_ok=True)
    analyze(t,out,tags,'buffers',inspect,modules,expected_modes=ORDER)
    doc=load(out/'comparison.json')
    original=load(ROOT/'verification/shareddirs/comparison.json')
    check(doc['plugins']=={**original['plugins'],'PGLite.dll':pg} and doc['plugins']['EngineFixes.dll']==PIN
        and doc['vfs']=={**original['vfs'],'usvfs_x64.dll':vfs} and pg!=original['plugins']['PGLite.dll']
        and vfs!=original['vfs']['usvfs_x64.dll'],'wrong modules')
    check(load(t/'metadata/meta.json')==load(t/'metadata/meta-after.json'),'metadata')
    rows=doc['runs']
    check([r['mapper']['mode'] for r in rows]==['CACHE','CACHE']+['LOAD']*6,'cache states')
    check(len({r['shared']['stamp'] for r in rows})==1,'inventory key changed')
    doc['compatibility']=compatibility(t,rows)
    doc['pg_errors']=same_errors(t,tags)
    doc.pop('warm')
    doc.update(preparation=tags[:2],comparison=tags[2:])
    check(rows[-1]['save']['frames']>200 and rows[-1]['navigation']['indices']==[0,1,0] and
          'save' in rows[-1]['pages'],'interactive')
    for r in rows[1:]:
        check(r['training']['metrics']['used']==rows[0]['training']['metrics']['checked'],'predictions')
        check(r['metadata']['metadata']==rows[0]['metadata']['metadata'],'readback')
    s=stats(rows[2:])
    store(out/'effect.json',s)
    for k,v in s.items():print(k,v['baseline_mean'],v['optimized_mean'],v['pairs'])
    store(out/'drives.json',report(t))
    store(out/'comparison.json',doc)


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('folder',type=Path)
    parser.add_argument('--out',type=Path)
    parser.add_argument('--sha')
    parser.add_argument('--pg')
    a=parser.parse_args()
    if a.out:
        if not a.sha or not a.pg:parser.error('missing module hash')
        verify(a.folder,a.out,a.sha,a.pg)
    else:
        d=a.folder
        prior.catalog(d.parent,d.name,prior.CACHE)
        prior.activity(d,full_after_audit=True,local=True)
        other_components(d)
        r=routes(d,order=SHARED)
        x=data(d)
        print(r['scene_counts'],r['shared']['mode'],x['entries'],x['append'],x['plan'],x['time_ms'])
