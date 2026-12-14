"""Validate the two optional SKSE clients without counting early preparation as a speedup."""
from pathlib import Path
import argparse,sys
ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT/'startup'),str(ROOT/'startup/trace'),str(ROOT)]
from branches.verify import (read,load,check,prior,analyze,other_components,compatibility,
                             same_errors,values,store,report)

def branch(d):
    return values(read(d/'usvfs.log'),load(d/'session.json')['game_pid'],1 if d.name=='B1' else 2)

def inspect(d,r):
    prior.inspect(d,r,full_after_audit=True,local=True,prepared=True)
    r['pool']=other_components(d)
    r['branch']=branch(d)

def verify(t,out):
    tags=[p.name for p in sorted(t.glob('B?')) if (p/'result.json').is_file()]
    check(1<=len(tags)<=8 and tags==['B'+str(i+1) for i in range(len(tags))],'runs')
    modules=['SkyrimStartupWait.dll','SkyrimStartupBulk.dll','SkyrimStartupPlacement.dll','ActiveStartup.dll']
    out.mkdir(exist_ok=True,parents=True)
    analyze(t,out,tags,'branch',inspect,modules,expected_modes=[0]+[1]*(len(tags)-1))
    doc=load(out/'comparison.json')
    old=load(ROOT/'verification/referenceBranches/comparison.json')
    check(old['vfs']==doc['vfs'] and set(old['plugins'])==set(doc['plugins']) and
          {k for k in old['plugins'] if old['plugins'][k]!=doc['plugins'][k]}==
          {'SkyrimStartupForms.dll','SkyrimStartupPixels.dll'},'unrelated module change')
    check(load(t/'metadata/meta.json')==load(t/'metadata/meta-after.json'),'metadata')
    rows=doc['runs']
    check([r['mapper']['mode'] for r in rows]==(['CACHE','CACHE']+['LOAD']*6)[:len(tags)],'cache states')
    doc['compatibility']=compatibility(t,rows)
    doc['pg_errors']=same_errors(t,tags)
    doc.pop('warm')
    doc['preparation']=tags[:2]
    doc['ordinary']=tags[2:]
    doc['early_uses']={k:[r['label'] for r in rows if r['links'][k]['source']==2] for k in rows[0]['links']}
    if len(tags)>=4:
        check(rows[-1]['save']['frames']>200 and rows[-1]['navigation']['indices']==[0,1,0],'save')
    for r in rows[1:]:
        check(r['training']['metrics']['used']==rows[0]['training']['metrics']['checked'],'predictions')
        check(r['metadata']['metadata']==rows[0]['metadata']['metadata'],'mod metadata')
    store(out/'drives.json',report(t))
    store(out/'comparison.json',doc)
    print(doc['early_uses'])

if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('folder',type=Path)
    parser.add_argument('--out',type=Path)
    args=parser.parse_args()
    if args.out: verify(args.folder,args.out)
    else:
        d=args.folder
        prior.catalog(d.parent,d.name,prior.CACHE)
        v=prior.activity(d,full_after_audit=True,local=True,prepared=True)
        other_components(d)
        print(v['links'],branch(d)['mode'])
