"""Compare the two resource paths with the installed clients, not the audit."""
from pathlib import Path
import re,sys,json,argparse
ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT/'startup'),str(ROOT/'startup/trace'),str(ROOT)]
from progress.verify import (check,analyze,prior,load,read,store,report,same_errors,segment,STAGES,
    diff,compatibility,digest,STEADY,record,receipt,ordered,parse_log,identities,config,inspect_window,MODES)
from records.verify import fields

TRIAL=(1,2,0,2,2,0,0,2)
ORDER=tuple(int(x==2)for x in TRIAL)
PH='po3_PhotoMode'
FS='po3_FloatingSubtitles'
OUT=ROOT/'verification/resourcework'
REFERENCE=ROOT/'.local/resourceWorkTrial/B4/Modex.log'
PREVIOUS=ROOT/'verification/progress/comparison.json'


def selection(build,step,stamp,marker):
    label='B'+str(step) if 1<=step<=len(TRIAL) else 'exit'
    target=TRIAL[step-1] if label!='exit' else 0
    wanted={}
    check(set(build)=={k+'.dll'for k in (PH,FS)},'client list')
    if target:
        wanted={k:v['trial']['sha']for k,v in build.items()}
        wanted['SkyrimStartupResources.'+('audit'if target==1 else 'fast')]=marker
    check(stamp==dict(tag=label,mode=target,files=wanted),'unexpected selection')
    return target


def measure(photos,subtitles,mode,pid):
    for raw in (photos,subtitles):
        check(raw.count('DATA LOADED')==1 and 'Game version : 1-6-1170-0'in raw and
              not re.search(r'(?i)\b(error|failure|failed|critical)\b',raw),'client errors')
    check('Installed StartPhotoMode console command'in photos and 'Installed StopPhotoMode console command'in photos,
          'missing activation')
    parsed=re.findall(r'Parsing \.ILSTRINGS files took (\d+) (ms|s)\. (\d+) localized strings found',subtitles)
    check(len(parsed)==1 and 'Max subtitle distance:'in subtitles and 'Subtitle speaker color:'in subtitles,'subtitles')
    duration,unit,total=parsed[0]
    elapsed,count=int(duration)*(1000 if unit=='s' else 1),int(total)
    check(count>0,'empty subtitles')
    img=fields(photos,'ResourceImages1',required=bool(mode))
    sub=fields(subtitles,'ResourceStrings1',required=bool(mode))
    if not mode:
        check(sub is None and img is None,'trial in control')
    else:
        for row in (img,sub):
            check(row['pid']==pid and row['mode']==mode and row['mismatch']==row['fallback']==0 and row['us']>0,
                  'worker fallback or mismatch')
        check(img['count']>1 and img['count']==img['loaded'] and img['order']==0 and
              2<=img['workers']<=img['slots']<=6 and img['largest']*img['slots']<=192*1024**2 and
              img['largest']>0 and img['bytes']>=img['largest'] and img['compared']==(img['count'] if mode==1 else 0),
              'image coverage')
        check(sub['texts']==count and sub['identifiers']>0 and sub['compared']==int(mode==1) and sub['shape']>0,
              'subtitle coverage')
    return dict(fast=int(mode==2),mode=mode,elapsed=elapsed,texts=count,images=img,strings=sub)


def resources(d):
    stmt=load(d.parent/('resources-'+d.name+'.json'))
    mode=selection(load(OUT/'build.json'),int(d.name[1:]),stmt,digest(d.parent/'mode-fast'))
    pid=load(d/'session.json')['game_pid']
    loaded=read(d/'skse64.log')
    for name in (PH,FS):
        check(sum(s.startswith('plugin '+name+'.dll ') and 'loaded correctly'in s for s in loaded.splitlines())==1,
              'missing plugin '+name)
    return measure(read(d/(PH+'.log')),read(d/(FS+'.log')),mode,pid)


def repeatability(doc):
    samples=doc['observations']
    check(not doc['timings_eligible'] and [x['mode']for x in samples]==[1,2,1,1] and
          len({x['strings']['pid']for x in samples})==4 and doc['restoration']['restored']['lease_released'],
          'incomplete study')
    reviews=[r for r in samples if r['mode']==1]
    expected={r['strings']['shape']for r in reviews}
    check(len(expected)>1 and doc['reviewed']==sorted(expected),'original variation not reproduced')
    check(all(r['strings']['compared']==1 and r['images']['compared']==r['images']['count']>0 and
              not any(r[feature][key] for key in ('fallback','mismatch') for feature in ('strings','images'))
              for r in reviews),'review discrepancy')
    return reviews


def consistency(observations):
    for kind,keys in [('images',['count','bytes','largest']),('strings',['texts','identifiers'])]:
        check(len({tuple(d[kind][k] for k in keys)for d in observations})==1,'inconsistent coverage')
    # An original table can differ between processes. Keep all observed shapes,
    # require exact equality of both maps against the same-process original, and
    # require the crossover trial to reproduce the reviewed counts.
    for row in observations:
        check(row['strings']['shape']>0 and
              row['strings']['compared']==int(row['mode']==1) and row['strings']['mismatch']==0,
              'subtitle evidence')


def single(d,rec=None):
    i=int(d.name[1:])-1
    check(digest(d.parent/'prior.log')==digest(REFERENCE) and parse_log(read(REFERENCE))['age']==3,'stale input')
    proof=receipt(d,rec or record(d),i,modes=MODES,seeded=True)
    old=load(PREVIOUS)['runs'][0]['proof']['certificate']
    check(all(proof['certificate'][k]==old[k]for k in ('scope','sequence','map','samples')),'receipt identity')
    window=inspect_window(d)
    check(window['fast']==config(d.parent,d)==1,'progress')
    data=resources(d)
    book=load(OUT/'study.json')
    reviewed=repeatability(book)
    if i:
        other=resources(d.parent/'B1')
        check(data['texts']==other['texts'],'string count')
        if data['fast']:consistency([*reviewed,other,data])
    else:consistency([*reviewed,data])
    return dict(**ordered(d,order=STEADY),proof=proof,window=window,resources=data)


def inspect(d,r):
    prior.inspect(d,r,full_after_audit=True,local=True)
    r.update(single(d,r['records']))


def effect(rows):
    check([r['resources']['fast'] for r in rows]==list(ORDER[2:]),'incomplete pairs')
    def group(fn):
        return diff(*[[round(fn(r),6) for r in rows if r['resources']['fast']==m]for m in (0,1)])
    out={k:group(lambda r:r['seconds'][k])for k in ('mo_to_ready','dispatch_elapsed','mapping','mo_to_game')}
    for phase in STAGES:
        out['time_'+phase]=group(lambda r:r['timeline'][phase])
    for k in (PH,FS):
        out[k]=group(lambda r:r['listeners_ms'][k+'.dll']/1000)
    out['parse']=group(lambda r:r['resources']['elapsed']/1000)
    out['both']=group(lambda r:sum(r['listeners_ms'][k+'.dll']for k in (PH,FS))/1000)
    return out

def verify(t,out):
    out.mkdir(exist_ok=True,parents=True)
    tags=['B'+str(i+1)for i in range(8)]
    modules=['SkyrimStartupWait.dll','SkyrimStartupBulk.dll','SkyrimStartupPlacement.dll','ActiveStartup.dll']
    build=load(OUT/'build.json')
    original=load(t/'before.json')['control']
    check(all(original[k]==v['original']['sha']for k,v in build.items()),'installed clients')
    marker=digest(t/'mode-fast')
    selection(build,9,load(t/'resources-exit.json'),marker)
    for tag in ('B3','B6','exit'):
        for name,v in build.items():
            check(digest(t/'held'/(tag+'-'+name))==v['trial']['sha'],'file rollback')
        check(digest(t/'held'/(tag+'-SkyrimStartupResources.fast'))==marker,'fast rollback')
    check(digest(t/'held/B2-SkyrimStartupResources.audit')==marker,'review rollback')
    analyze(t,out,tags,'resources',inspect,modules,expected_modes=ORDER)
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
    doc['resources']=build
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
        w=single(d)['resources']
        print(d.name,w)
