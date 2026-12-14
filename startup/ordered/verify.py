"""Check whole-batch equivalence before comparing launcher-to-input timings."""
from pathlib import Path
import argparse,sys
ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT/'startup'),str(ROOT/'startup/trace'),str(ROOT)]
from jointtables.verify import (ORDER,PIN,details,check,prior,analyze,load,store,compatibility,
                                same_errors,segment,STAGES,report,diff)
from buffers.verify import read,row,groups,SHARED,routes
from startup.compiler.rebuild import digest
from shareddirs.verify import scene_files

K='pid fast audit total eligible indexed grams searched candidates checked different used scanned'.split()
P='pid fast audit prepared ordered checked different claimed skipped direct single count us collapsed resorted'.split()
FLAGS=(1,2,2,2,2,2,2,2)
KID='po3_KeywordItemDistributor'
PREVIOUS=ROOT/'verification/catalogReady'
BINS={'PGLite.dll':('pathBatch115b','DBB803483EF593AD18C8B1267B38B3D4F3D248A0BF4A1A70CAFB6D41EBB1253E'),
      KID+'.dll':('keyBatch115b','6AD4122C92D5B859838FC047EB173D43882C474E5C8B4A007996097A4F0CFCAD')}


def counters(keyword,paths,pid,fast,audit):
    k=row(keyword,'OrderK1',K)
    p=row(paths,'OrderP2',P)
    check(pid>0 and all((v['pid'],v['fast'],v['audit'])==(pid,fast,audit) for v in (k,p)),
          'wrong ordering mode')
    check(not k['different'] and not p['different'] and k['total']>0 and p['count']>0,'result changed')
    check(p['prepared']==int(bool(fast or audit)) and p['ordered']==fast,'path fallback')
    check(p['resorted'] in (0,1) and (fast or audit or p['collapsed']==p['resorted']==0),'path normalization')
    check(p['checked']==p['count']*audit and p['claimed']==p['skipped'],'order coverage')
    check(k['total']>=k['searched']>=k['checked'] and k['searched']*fast==k['used'],'query coverage')
    if fast or audit:
        check(k['eligible']==k['indexed']>0 and k['grams']>0 and k['searched']>0,
              'empty keyword index')
        check(k['checked']==(k['searched'] if audit else (k['searched']+63)//64),'unchecked keyword')
    else:
        check(all(k[x]==0 for x in K[4:-1]) and k['scanned']>0,'baseline keywords')
    if fast:
        check(0<p['direct']<=p['count'] and 0<p['single'] and p['claimed']<=p['direct'],'path access')
    else:
        check(not any(p[x] for x in ('direct','single','claimed','skipped')),'path baseline')
    return dict(fast=fast,keyword=k,path=p)


def collect(d, *, order=ORDER,shared_order=SHARED,warmups=2):
    i=int(d.name[1:])-1
    check(0<=i<8 and d.name=='B'+str(i+1) and not (d/'cpu.diagsession').exists(),'tag')
    common=details(d,order=FLAGS)
    dirs=routes(d,order=shared_order,warmups=warmups)
    check(all(common[k]==dirs[k] for k in ('branch','pages')),'different checks')
    check(scene_files(d)==scene_files(ROOT/'.local/catalogReadyTrial/A1'),'scene drift')
    pid=load(d/'session.json')['game_pid']
    pk=read(d/'PGLite.log')
    kw=read(d/(KID+'.log'))
    ag=groups(pk,pid,int(i!=0),int(i<2))
    evidence=counters(kw,pk,pid,order[i],int(i<2))
    check('STARTUPENTRY1' not in read(d/'usvfs.log'),'unrelated VFS change')
    ref=load(ROOT/'verification/jointtables/comparison.json')['runs'][0]['buffers']
    check(ag['meshes']==evidence['path']['count']==ref['meshes'] and
          ag['append']['inserts']==ref['append']['inserts'] and
          all(ag['plan'][k]==ref['plan'][k] for k in ('families','variants')),'plan counts')
    if i<2:
        check(all(ag['plan'][k]==ref['plan'][k] for k in ('records','links','members','values','digest')),
              'record, path, texture or variant order')
    check(common['strings']['mode']==FLAGS[i] and ag['append']['fast']==int(i!=0),'component states')
    return dict(**common,shared=dirs['shared'],scene_counts=dirs['scene_counts'],buffers=ag,ordered=evidence)


def inspect(d,r):
    prior.inspect(d,r,full_after_audit=True,local=True)
    r.update(collect(d))


def identities(doc):
    ref=load(PREVIOUS/'comparison.json')
    expected=dict(ref['plugins'])
    for name,(build,sha) in BINS.items():
        path=ROOT/'.local'/build/'optimized'/name
        check(digest(path)==load(path.parent/'image.json')['sha256']==sha!=expected[name],'local build')
        expected[name]=sha
    check(doc['plugins']==expected and expected['EngineFixes.dll']==PIN and doc['vfs']==ref['vfs'],
          'uncontrolled module change')


def effect(rows):
    check([r['ordered']['fast'] for r in rows]==list(ORDER[2:]),'incomplete pairs')
    def group(fn):
        return diff(*[[round(fn(r),6) for r in rows if r['ordered']['fast']==m] for m in (0,1)])
    out={k:group(lambda r:r['seconds'][k]) for k in
         ('mo_to_ready','mo_to_game','game_to_input','input_to_data','data_to_menu','dispatch_elapsed',
          'dispatch_cpu','mapping','pg_main_wait','pg_total','kid_lookup','kid_distribution')}
    out['game_to_ready']=group(lambda r:r['seconds']['mo_to_ready']-r['seconds']['mo_to_game'])
    for phase in STAGES:
        out['time_'+phase]=group(lambda r:r['timeline'][phase])
    for name in ('uses','plan','streams','offline','records'):
        out['pg_'+name]=group(lambda r:r['buffers']['time_ms'][name]/1000)
    out['pg_order']=group(lambda r:r['ordered']['path']['us']/1e6)
    for mod in ('PGLite.dll',KID+'.dll','OpenAnimationReplacer.dll','FasterCellLookup.dll','SexLabUtil.dll'):
        if all(mod in r['listeners_ms'] for r in rows):
            out[mod]=group(lambda r:r['listeners_ms'][mod]/1000)
    out['changed_listeners']=group(lambda r:sum(r['listeners_ms'][m] for m in BINS)/1000)
    out['work']=group(lambda r:r['seconds']['pg_plan']+r['seconds']['kid_lookup'])
    return out

def verify(t,out):
    out.mkdir(parents=True,exist_ok=True)
    tags=['B'+str(i+1) for i in range(len(ORDER))]
    modules=['SkyrimStartupWait.dll','SkyrimStartupBulk.dll','SkyrimStartupPlacement.dll','ActiveStartup.dll']
    analyze(t,out,tags,'ordered',inspect,modules,expected_modes=ORDER)
    doc=load(out/'comparison.json')
    identities(doc)
    check(load(t/'metadata/meta.json')==load(t/'metadata/meta-after.json'),'metadata')
    rows=doc['runs']
    check([r['mapper']['mode'] for r in rows]==['CACHE','CACHE']+['LOAD']*6,'cache')
    check(len({r['shared']['stamp'] for r in rows})==len({r['ordered']['keyword']['total'] for r in rows})==1,
          'inventory or query totals')
    doc.update(compatibility=compatibility(t,rows),pg_errors=same_errors(t,tags),
               preparation=tags[:2],comparison=tags[2:])
    doc.pop('warm')
    check(rows[-1]['save']['frames']>200 and rows[-1]['navigation']['indices']==[0,1,0] and
          all('save' in rows[-1][k] for k in ('pages','strings')),'interactive')
    for r,e in zip(rows,load(out/'dispatch.json'),strict=True):
        r['timeline']=segment(r,e)
    for r in rows[1:]:
        check(r['training']['metrics']['used']==rows[0]['training']['metrics']['checked'],'predictions')
        check(r['metadata']['metadata']==rows[0]['metadata']['metadata'],'readback')
    s=effect(rows[2:])
    store(out/'effect.json',s)
    store(out/'drives.json',report(t))
    store(out/'comparison.json',doc)
    for k,v in s.items():print(k,v['baseline_mean'],v['optimized_mean'],v['pairs'])


if __name__=='__main__':
    cli=argparse.ArgumentParser()
    cli.add_argument('trial',type=Path)
    cli.add_argument('--out',type=Path)
    args=cli.parse_args()
    if args.out:
        verify(args.trial,args.out)
    else:
        d=args.trial
        prior.catalog(d.parent,d.name,prior.CACHE)
        prior.activity(d,full_after_audit=True,local=True)
        c=collect(d)
        print(c['shared']['mode'],c['buffers']['time_ms'],c['ordered'])
