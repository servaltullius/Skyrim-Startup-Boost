"""Compare one-use directory inventory snapshots plus the complete existing interactive benchmark."""
import argparse
from pathlib import Path
import sys,re
ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT/'startup'),str(ROOT/'startup/trace'),str(ROOT)]
from formpages.verify import proof, PIN, prior, check, load, read, other_components, values
from branches.verify import analyze, compatibility, same_errors, store, report, diff

from walkcache.verify_mapper import log,observation_dir

ORDER=(0,0,0,1,1,0,0,1)


def shared(d,pid,j,order=ORDER,*,warmups=2):
    file=observation_dir(d.parent,d.name)/('reuse-'+str(pid)+'.json')
    row=load(file)
    mapping=log(d.parent,d.name)[1]
    check(mapping['stamp']==row['stamp'] and 0<row['seconds']<=mapping['seconds']<9,
          'inventory duration or key')
    expected='check' if j<warmups else ('use' if order[j] else 'reference')
    check(row['mode']==expected and row['used']==bool(order[j]) and 'error' not in row,'mode or fallback')
    check(row['files']>0 and row['subfolders']>0,'empty inventory')
    if expected=='reference':
        check(row['code'] is None and row['match'] is None and 'reused' not in row,'reference changed')
    else:
        check(row['code']==0 and 0<row['reused']<=row['enabled'] and
              (row['match'] is True if j<warmups else row['match'] is None),'unverified tree or mismatch')
    return dict(**row,fast=int(row['used']),mapping=mapping['seconds'])


def scene_files(d):
    text=read(d/'SexLabUtil.log')
    lines=re.findall(r'InitializeScenes: Finished parsing file ([^\r\n]+)',text)
    check(lines and not re.search('InitializeScenes: Failed',text),'incomplete scene load')
    return sorted(lines)


def routes(d,*,order=ORDER,warmups=2):
    j=int(d.name[1:])-1
    check(0<=j<len(order) and d.name=='B'+str(j+1),'invalid tag')
    s=load(d/'session.json')
    raw=read(d/'usvfs.log')
    pages=proof(d,order=(1,2,2,2,2,2,2,2))
    branch=values(raw,s['game_pid'],1 if j==0 else 2)
    gate=shared(d,s['mo_pid'],j,order,warmups=warmups)
    names=scene_files(d)
    check(names==scene_files(d.parent/'B1'),'scene files changed')
    slr=sum(x.endswith('.slr') for x in names)
    yaml=sum(x.endswith(('.yaml','.yml')) for x in names)
    check(slr>0 and yaml>0 and slr+yaml==len(names),'missing registry or settings logs')
    return dict(shared=gate,branch=branch,pages=pages,scene_counts=dict(slr=slr,yaml=yaml))


def inspect(d,r):
    prior.inspect(d,r,full_after_audit=True,local=True)
    r['pool']=other_components(d)
    r.update(routes(d))


def stats(rows):
    check([r['shared']['fast'] for r in rows]==list(ORDER[2:]),'wrong pairs')
    def group(fn):
        return diff(*[[round(fn(r),6) for r in rows if r['shared']['fast']==m] for m in (0,1)])
    out={k:group(lambda r:r['seconds'][k]) for k in
         ('mo_to_ready','mo_to_game','game_to_input','input_to_data','data_to_menu',
          'dispatch_cpu','dispatch_elapsed','pg_main_wait','oar_reported_sum')}
    out['game_to_ready']=group(lambda r:r['seconds']['mo_to_ready']-r['seconds']['mo_to_game'])
    out['after_input']=group(lambda r:r['seconds']['input_to_data']+r['seconds']['data_to_menu'])
    for k in ('skee64.dll','PGLite.dll','OpenAnimationReplacer.dll','po3_KeywordItemDistributor.dll',
              'FasterCellLookup.dll','SexLabUtil.dll'):
        if all(k in r['listeners_ms'] for r in rows):out[k]=group(lambda r:r['listeners_ms'][k]/1000)
    for k in ('mapping','seconds'):out['inventory_'+k]=group(lambda r:r['shared'][k])
    return out


def verify(t,out,expected_hash):
    check(re.fullmatch('[0-9A-F]{64}',expected_hash),'binary digest')
    tags=['B'+str(i+1) for i in range(len(ORDER))]
    modules=['SkyrimStartupWait.dll','SkyrimStartupBulk.dll','SkyrimStartupPlacement.dll','ActiveStartup.dll']
    out.mkdir(parents=True,exist_ok=True)
    analyze(t,out,tags,'shared',inspect,modules,expected_modes=ORDER)
    doc=load(out/'comparison.json')
    original=load(ROOT/'verification/formPages/comparison.json')
    check(doc['plugins']==original['plugins'] and doc['plugins']['EngineFixes.dll']==PIN and
          doc['vfs']=={**original['vfs'],'usvfs_x64.dll':expected_hash} and
          expected_hash!=original['vfs']['usvfs_x64.dll'],'wrong modules')
    check(load(t/'metadata/meta.json')==load(t/'metadata/meta-after.json'),'metadata')
    runs=doc['runs']
    check([r['mapper']['mode'] for r in runs]==['CACHE','CACHE']+['LOAD']*6,'cache states')
    check(len({r['shared']['stamp'] for r in runs})==1,'inventory key changed')
    doc['compatibility']=compatibility(t,runs)
    doc['pg_errors']=same_errors(t,tags)
    doc.pop('warm')
    doc['preparation']=tags[:2]
    doc['comparison']=tags[2:]
    check(runs[-1]['save']['frames']>200 and runs[-1]['navigation']['indices']==[0,1,0] and
          'save' in runs[-1]['pages'],'interactive')
    for r in runs[1:]:
        check(r['training']['metrics']['used']==runs[0]['training']['metrics']['checked'],'predictions')
        check(r['metadata']['metadata']==runs[0]['metadata']['metadata'],'readback')
    s=stats(runs[2:])
    store(out/'effect.json',s)
    for k,v in s.items():print(k,v['baseline_mean'],v['optimized_mean'],v['pairs'])
    store(out/'drives.json',report(t))
    store(out/'comparison.json',doc)


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('folder',type=Path)
    parser.add_argument('--out',type=Path)
    parser.add_argument('--sha')
    a=parser.parse_args()
    if a.out:
        if not a.sha:parser.error('missing VFS SHA256')
        verify(a.folder,a.out,a.sha)
    else:
        folder=a.folder
        prior.catalog(folder.parent,folder.name,prior.CACHE)
        prior.activity(folder,full_after_audit=True,local=True)
        other_components(folder)
        print(routes(folder)['shared'])
