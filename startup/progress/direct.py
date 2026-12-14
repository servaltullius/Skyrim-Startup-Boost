"""Interleave untouched launches, an empty receipt, repeated runs and CPU samples."""
from pathlib import Path
from zipfile import ZipFile
import argparse,sys
ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/'startup'),str(ROOT/'startup/trace')]
from reference import verify_direct as direct
from jointtables import direct as previous_trial
from jointtables.verify import compatibility,same_errors,check,load,store,MODULE
from combo.compare import read
from buffers.verify import groups
from sharedstrings.verify import measure
from shareddirs.verify import shared,scene_files
from startup.shareddirs.render_auto import script,DLL
from startup.walkcache.build_addon import script_settings
from startup.kit.manage import digest,sha
from startup.meta.render import render
from stacks.elapsed import segment
from stacks.early import validate_launch

from receipt.verify import identities,record,receipt
from ordered.verify import BINS,counters
from progress.verify import NAME,config,inspect_window
AUDIT=ROOT/'.local/progressWindowTrial/B1'
PREV=ROOT/'verification/progress'
PRIOR=ROOT/'verification/catalogReady'
EXTRA=('SkyrimStartupOrdered.fast','SkyrimStartupProof.fast',NAME+'.ini')
CHANGED=(*BINS,'Modex.dll')
SHARE=(0,0,1,1,1,1,1)


def profile(expected,prior):
    expected,prior=previous_trial.profile(expected,prior)
    table=load(PREV/'comparison.json')
    identities(table)
    check(set(table['plugins'])==set(expected) and set(table['vfs'])==set(prior['vfs']),'changed modules')
    before={**expected,**prior['vfs']}
    after={**table['plugins'],**table['vfs']}
    check({k for k in before if before[k]!=after[k]}==set(CHANGED) and
          after['usvfs_x64.dll'].lower()==DLL,'module versions')
    return table['plugins'],dict(prior,vfs=table['vfs'])


def payload(t,base,*,mapper=script):
    t=t.resolve()
    previous=load(PRIOR/'package.json')
    source=ROOT/'dist'/previous['archive']
    check(source.parent.resolve()==(ROOT/'dist').resolve() and sha(source)==previous['sha256'],'prior kit')
    with ZipFile(source) as z:
        check(z.testzip() is None and digest(z.read('manifest.json'))==previous['manifest'],'archive integrity')
        old={k.removeprefix('payload/'):digest(z.read(k)) for k in z.namelist() if k.startswith('payload/')}
    files={**base['plugins'],**{n:v['sha'] for n,v in base['B'].items()}}
    held=t/'held'
    for k in tuple(old)+EXTRA:
        if k not in files:
            marker=held/('restore-FasterCellLookup.ini' if k==NAME+'.ini' else 'mode-9-fast' if k=='SkyrimStartupPixels.fast' else 'B9-'+k)
            files[k]=sha(marker)
            if k in EXTRA:
                check(files[k]==sha(AUDIT.parent/'held'/marker.name),'unproven fast flag')
    check(set(files)==set(old)|set(EXTRA) and {k for k in old if old[k]!=files[k]}==set(CHANGED),
          'unexpected package differences')
    plugin=(held/'StartupCatalog.py').read_bytes()
    example=script_settings(plugin)
    check(mapper(example)==plugin and
          mapper(None).replace(b'SETTINGS = None',b'SETTINGS = '+ascii(example).encode('ascii'))==plugin and
          example['sha256']==load(t/'mapper.json')['inventory']==sha(ROOT/'.local/Inventory63.exe').lower() and
          example['ini']==base['control']['CRDW.ini'].lower() and example['audit'],'automatic mapper')
    check((held/'StartupMetadata.py').read_bytes()==render(Path(example['instance']),t/'metadata',4),'metadata')
    return dict(base=previous,files=files,mapper_verified=True)


def features(d):
    j=direct.TAGS.index(d.name)
    pid=load(d/'session.json')['game_pid']
    mo=load(d/'session.json')['mo_pid']
    x=shared(d,mo,j,SHARE)
    log=read(d/(MODULE+'.log'))
    strings=measure(log,pid,2)
    save=(d/'save.json').exists()
    check(log.count('[SharedString1]')==1+int(save),'pool reports')
    if save:
        strings['save']=measure(log,pid,2,'kPreLoadGame')
        check(strings['save']['ci_calls']>strings['ci_calls'],'post menu strings')
    p=groups(read(d/'PGLite.log'),pid,1,0)
    sample=load(PREV/'comparison.json')['runs'][0]['buffers']
    check(p['meshes']==sample['meshes'] and p['append']['inserts']==sample['append']['inserts'] and
          all(p['plan'][k]==sample['plan'][k] for k in ('families','variants')),'record drift')
    names=scene_files(d)
    check(names==scene_files(AUDIT) and names==scene_files(d.parent/'A1'),'scene input changed')
    check('STARTUPENTRY1' not in read(d/'usvfs.log'),'unexpected conversion optimization')
    if d.name in direct.PROFILED:validate_launch(d)
    order=counters(read(d/'po3_KeywordItemDistributor.log'),read(d/'PGLite.log'),pid,1,0)
    check(order['path']['count']==p['meshes'],'records changed')
    check(sha(d.parent/'prior.log')==sha(d.parent/'A1/Modex.log') and
          'CellReceipt1' not in read(d.parent/'prior.log'),'not previously stock')
    cert=receipt(d,record(d),j,modes=(2,)*len(direct.TAGS))
    check(cert['certificate']['samples']==sample_receipt()['samples'] and
          cert['certificate']['scope']==sample_receipt()['scope'],'different cell inputs')
    status=inspect_window(d)
    check(status['fast']==config(d.parent,d)==1,'progress override')
    return dict(shared=x,strings=strings,buffers=p,scenes=len(names),
                proof=cert,ordered=order,window=status)


def sample_receipt():
    return load(PREV/'comparison.json')['runs'][0]['proof']['certificate']


def one(t,tag,*,audited=AUDIT,observe_metadata=False):
    r=direct.validate_one(t,tag,pages=True,audited=audited,observe_metadata=observe_metadata)
    if tag.startswith('B'):
        a=features(t/tag)
        r.update(shared=a['shared']['mode'],strings=a['strings']['verified'],records=a['buffers']['append']['inserts'],
                 ordered=a['ordered']['fast'],age=a['proof']['age'],full=a['proof']['full'],progress_ms=a['window']['post'])
    else:
        check(scene_files(t/tag)==scene_files(audited),'original scenes')
        check(not inspect_window(t/tag)['fast'],'unexpected stock settings')
    print(r)


def verify(t,out,*,suite=None):
    direct.verify(t,out,pages=True,joint=suite or sys.modules[__name__])
    doc=load(out/'comparison.json')
    rows=doc['runs']
    check([r['shared']['used'] for r in rows[1:-1]]==list(SHARE),'snapshot mode')
    check(len({r['shared']['stamp'] for r in rows[1:-1]})==1,'inventory changed')
    check(all(scene_files(t/r['label'])==scene_files(AUDIT) for r in rows),'scene contents')
    for r in (rows[0],rows[-1]):
        r['window']=inspect_window(t/r['label'])
        check(not r['window']['fast'],'reference window')
    check([r['proof']['age']for r in rows[1:-1]]==list(range(7)),'receipt ages')
    check([r['proof']['full']for r in rows[1:-1]]==[1]+[0]*6,'receipt reset')
    check(all(r['window']['coverage']==rows[0]['window']['coverage'] for r in rows),'output changes')
    check(load(t/'log-reviewed.json')['checked'] and load(t/'FasterCellLookup.ini.absent.json')['absent'],
          'missing backup evidence')
    events=load(out/'dispatch.json')
    for r,d in zip(rows,events,strict=True):
        r['timeline']=segment(r,d)
    doc.update(compatibility=compatibility(t,rows[1:-1]),
               pg_errors=same_errors(t,[r['label'] for r in rows]))
    store(out/'comparison.json',doc)


if __name__=='__main__':
    cli=argparse.ArgumentParser()
    cli.add_argument('trial',type=Path)
    g=cli.add_mutually_exclusive_group(required=True)
    g.add_argument('--run',choices=['A1','A2',*direct.TAGS])
    g.add_argument('--out',type=Path)
    args=cli.parse_args()
    if args.run:one(args.trial,args.run)
    else:verify(args.trial,args.out)
