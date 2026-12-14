"""A setting-only comparison using the vendor's separate progress option."""
from pathlib import Path
import re,sys,argparse,hashlib
ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT/'startup'),str(ROOT/'startup/trace'),str(ROOT)]
from receipt.verify import (check,analyze,prior,load,read,store,report,same_errors,segment,STAGES,
    diff,compatibility,digest,STEADY,record,receipt,ordered,parse_log,identities)
ORDER=(0,1,0,1,1,0,0,1)
MODES=(1,2,2,2,2,2,2,2)
NAME='FasterCellLookup'
INI='29DB0DF628325816E79533186AC4078B5CF5F1C1DFA6EC5053969CDC230E87FC'
DLL='D254A8040307E7EB54AA27496578C765CE26075042F65169281E629827F1EEFD'
PREVIOUS=ROOT/'.local/launchModsTrial/B8'


def outcome(raw):
    def one(pattern):
        found=re.findall(pattern,raw)
        check(len(found)==1,'missing or duplicate '+pattern[:23])
        return found[0]
    visible=one(r'Settings: enable-patches=true, cell-queue-batch=false, find-cell-logging=false, cell-queue-logging=false, progress-window=(true|false)\b')
    one(r'Patches: load-gates=on, lookup-gates=on, runtime=AE 1.6.1170')
    one(r'FasterCellLookup v1-7-2-0 loading')
    post=int(one(r'Phase: post-kDataLoaded work took (\d+) ms'))
    files,worlds,intact,threads=map(int,one(r'Generator: (\d+) plugin\(s\) needing work across (\d+) worldspace\(s\), (\d+) already OFST-intact, (\d+) thread\(s\)'))
    elapsed,done,total,extras=one(r'Generator: done in (\d+) ms . files=(\d+)/(\d+), ([a-zA-Z0-9=, -]+)')
    fields=extras.strip().split(', ')
    counts={k:int(v) for k,v in (field.split('=')for field in fields)}
    check(len(counts)==len(fields) and 0<int(done)==int(total)==files and
        counts['OFST-intact']==intact and counts['identity-failed']==counts['scan-failed']==0,
        'incomplete result')
    warnings=sorted(re.findall(r'(?m)\[warning\] (.+)$',raw))
    check(len(warnings)>=counts['verify-mismatch'] and '[error]' not in raw and '[critical]' not in raw,
          'unexpected errors')
    check(0<int(elapsed)<=post+2 and post-int(elapsed)<=50,'post time')
    digest_w=hashlib.sha256('\n'.join(warnings).encode('utf8')).hexdigest()
    return dict(fast=int(visible=='false'),elapsed=int(elapsed),post=post,
        coverage=dict(files=files,worlds=worlds,threads=threads,counts=counts,warnings=len(warnings),details=digest_w))


def config(t,d):
    base=t/'default.ini'
    alt=t/'alternate.ini'
    check(digest(base)==INI and alt.read_bytes()==base.read_bytes().replace(
              b'ShowProgressWindow=1',b'ShowProgressWindow=0') and digest(alt)!=INI,'setting delta')
    before=load(t/'before.json')['control']
    check(before[NAME+'.dll']==DLL and before[NAME+'.ini']==INI,'wrong origin')
    cfg=load(t/('progress-'+d.name+'.json'))
    check(cfg['tag']==d.name and type(cfg['overlay'])==bool and cfg['sha']==digest(alt if cfg['overlay'] else base),
          'wrong copy')
    return int(cfg['overlay'])


def inspect_window(d):
    value=outcome(read(d/(NAME+'.log')))
    check(outcome(read(PREVIOUS/(NAME+'.log')))['coverage']==value['coverage'],'cell table drift')
    return value


def single(d,rec=None):
    i=int(d.name[1:])-1
    old=parse_log(read(d.parent/'prior.log'))
    check(old==parse_log(read(PREVIOUS/'Modex.log')),'previous receipt')
    proof=receipt(d,rec or record(d),i,modes=MODES,seeded=True)
    check(all(proof['certificate'][k]==old[k]for k in ('scope','sequence','map','samples')),'record proof')
    window=inspect_window(d)
    check(window['fast']==config(d.parent,d)==ORDER[i],'window selection did not take effect')
    return dict(**ordered(d,order=STEADY),proof=proof,window=window)


def inspect(d,r):
    prior.inspect(d,r,full_after_audit=True,local=True)
    r.update(single(d,r['records']))


def effect(rows):
    check([r['window']['fast'] for r in rows]==list(ORDER[2:]),'incomplete pairs')
    def group(fn):
        return diff(*[[round(fn(r),6) for r in rows if r['window']['fast']==m]for m in (0,1)])
    out={k:group(lambda r:r['seconds'][k])for k in ('mo_to_ready','dispatch_elapsed','mapping','mo_to_game')}
    for phase in STAGES:
        out['time_'+phase]=group(lambda r:r['timeline'][phase])
    out['work']=group(lambda r:r['window']['post']/1000)
    out['generator']=group(lambda r:r['window']['elapsed']/1000)
    out['observed']=group(lambda r:r['listeners_ms'][NAME+'.dll']/1000)
    out['unrelated']=group(lambda r:r['timeline']['listeners']-r['window']['post']/1000)
    return out


def verify(t,out):
    out.mkdir(exist_ok=True,parents=True)
    tags=['B'+str(i+1)for i in range(8)]
    modules=['SkyrimStartupWait.dll','SkyrimStartupBulk.dll','SkyrimStartupPlacement.dll','ActiveStartup.dll']
    analyze(t,out,tags,'window',inspect,modules,expected_modes=ORDER)
    doc=load(out/'comparison.json')
    identities(doc)
    check(load(t/'metadata/meta.json')==load(t/'metadata/meta-after.json'),'metadata')
    rows=doc['runs']
    check([r['mapper']['mode']for r in rows]==['CACHE','CACHE']+['LOAD']*6,'cache')
    check(len({r['shared']['stamp']for r in rows})==len({r['proof']['bound_bytes']for r in rows})==1,'corpus')
    doc.update(compatibility=compatibility(t,rows),pg_errors=same_errors(t,tags),
               preparation=tags[:2],comparison=tags[2:])
    doc.pop('warm')
    check(rows[-1]['save']['frames']>200 and rows[-1]['navigation']['indices']==[0,1,0] and
          all('save' in rows[-1][k]for k in ('pages','strings')),'save')
    for r,e in zip(rows,load(out/'dispatch.json'),strict=True):r['timeline']=segment(r,e)
    for r in rows[1:]:
        check(r['training']['metrics']['used']==rows[0]['training']['metrics']['checked'],'predictions')
        check(r['metadata']['metadata']==rows[0]['metadata']['metadata'],'metadata readback')
    check(load(t/'FasterCellLookup.ini.absent.json')['absent'],'missing overlay backup')
    delta=effect(rows[2:])
    store(out/'effect.json',delta)
    store(out/'drives.json',report(t))
    store(out/'comparison.json',doc)
    for k,v in delta.items():print(k,v['baseline_mean'],v['optimized_mean'],v['pairs'])


if __name__=='__main__':
    cli=argparse.ArgumentParser()
    cli.add_argument('trial',type=Path)
    cli.add_argument('--out',type=Path)
    args=cli.parse_args()
    if args.out:verify(args.trial,args.out)
    else:
        d=args.trial
        prior.catalog(d.parent,d.name,prior.CACHE)
        prior.activity(d,full_after_audit=True,local=True)
        w=single(d)['window']
        print(d.name,w['fast'],w['post'],w['coverage']['counts'])
