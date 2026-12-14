"""Validate the VFS choice plus the complete existing interactive benchmark."""
import argparse
from pathlib import Path
import sys,re
ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT/'startup'),str(ROOT/'startup/trace'),str(ROOT)]
from formpages.verify import proof, PIN, prior, check, load, read, other_components, values
from branches.verify import analyze, compatibility, same_errors, store, report, diff

ORDER=(1,1,0,1,1,0,0,1)
SPIN=64
FIELDS='pid requested fast spin reads writes leaves depth peak'.split()


def counts(text,pid,expected):
    lines=re.findall(r'(?m)\bSTARTUPCONTEXT1 ([^\r\n]+)',text)
    check(len(lines)==1,'missing or ambiguous VFS context')
    row=list(map(int,lines[0].split()))
    check(len(row)==len(FIELDS) and min(row)>=0,'invalid context format')
    r=dict(zip(FIELDS,row))
    check(pid>0 and r['pid']==pid and r['requested']==r['fast']==expected and expected in (0,1)
          and r['spin']==SPIN,'incorrect activation')
    if expected:
        check(r['reads']>0 and r['writes']>0 and r['peak']>=max(1,r['depth']) and
              r['leaves']+r['depth']==r['reads']+r['writes'],'inconsistent nesting')
    else:
        check(not any(row[4:]),'changed reference')
    return r


def routes(d):
    j=int(d.name[1:])-1
    check(0<=j<len(ORDER) and d.name=='B'+str(j+1),'invalid tag')
    s=load(d/'session.json')
    raw=read(d/'usvfs.log')
    pages=proof(d,order=(1,2,2,2,2,2,2,2))
    branch=values(raw,s['game_pid'],1 if j==0 else 2)
    gate=counts(raw,s['game_pid'],ORDER[j])
    return dict(context=gate,branch=branch,pages=pages)


def inspect(d,r):
    prior.inspect(d,r,full_after_audit=True,local=True)
    r['pool']=other_components(d)
    r.update(routes(d))


def stats(rows):
    check([r['context']['fast'] for r in rows]==list(ORDER[2:]),'wrong pairs')
    def group(fn):
        return diff(*[[round(fn(r),6) for r in rows if r['context']['fast']==m] for m in (0,1)])
    out={k:group(lambda r:r['seconds'][k]) for k in
         ('mo_to_ready','mo_to_game','game_to_input','input_to_data','data_to_menu',
          'dispatch_cpu','dispatch_elapsed','pg_main_wait','oar_reported_sum')}
    out['game_to_ready']=group(lambda r:r['seconds']['mo_to_ready']-r['seconds']['mo_to_game'])
    out['after_input']=group(lambda r:r['seconds']['input_to_data']+r['seconds']['data_to_menu'])
    for k in ('skee64.dll','PGLite.dll','OpenAnimationReplacer.dll','po3_KeywordItemDistributor.dll',
              'FasterCellLookup.dll','SexLabUtil.dll'):
        if all(k in r['listeners_ms'] for r in rows):out[k]=group(lambda r:r['listeners_ms'][k]/1000)
    return out


def verify(t,out,expected_hash):
    check(re.fullmatch('[0-9A-F]{64}',expected_hash),'binary digest')
    tags=['B'+str(i+1) for i in range(len(ORDER))]
    modules=['SkyrimStartupWait.dll','SkyrimStartupBulk.dll','SkyrimStartupPlacement.dll','ActiveStartup.dll']
    out.mkdir(parents=True,exist_ok=True)
    analyze(t,out,tags,'context',inspect,modules,expected_modes=ORDER)
    doc=load(out/'comparison.json')
    original=load(ROOT/'verification/formPages/comparison.json')
    check(doc['plugins']==original['plugins'] and doc['plugins']['EngineFixes.dll']==PIN and
          doc['vfs']=={**original['vfs'],'usvfs_x64.dll':expected_hash} and
          expected_hash!=original['vfs']['usvfs_x64.dll'],'wrong modules')
    check(load(t/'metadata/meta.json')==load(t/'metadata/meta-after.json'),'metadata')
    runs=doc['runs']
    check([r['mapper']['mode'] for r in runs]==['CACHE','CACHE']+['LOAD']*6,'cache states')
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
        print(routes(folder)['context'])
