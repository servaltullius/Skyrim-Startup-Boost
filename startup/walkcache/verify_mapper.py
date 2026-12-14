"""Validate launch-gated, automatic MO2 resource catalogs and their actual use."""
from pathlib import Path
from statistics import mean
import hashlib
import json
import re
import sys
ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT/'startup'),str(ROOT)]
from combo.compare import load,read,check
from combo.disk_report import report
from records.verify import store
from ties.verify import analyze
from catalog.verify_integrated import inspect as integrated
from schedule.verify_placement import activity as placement
from walkcache.inspect_cache import scan,equivalent
from walkcache.mapper import ROOTS,generation

ORDER=['CACHE','CACHE','off','LOAD','LOAD','off','off','LOAD']


def observation_dir(t,tag):
    check(bool(re.fullmatch('[AB][1-9][0-9]{0,8}',tag)),'invalid launch id')
    state=t/'state'
    attempts=state/'attempts'
    if not attempts.exists() and not attempts.is_symlink():return state  # older campaigns
    run=attempts/tag
    for p in (attempts,run):
        check(p.is_dir() and not p.is_symlink() and
              not getattr(p.lstat(),'st_file_attributes',0)&0x400,'missing launch diagnostics')
    return run


def log(t,tag):
    pid=load(t/tag/'session.json')['mo_pid']
    file=observation_dir(t,tag)/('mo-'+str(pid)+'.jsonl')
    return [json.loads(line) for line in file.read_text('utf-8').splitlines() if line]


def audit(t,tag,order=ORDER,*,catalog_series=None):
    # CRDW emits absolute paths even when the trial was passed relative to cwd.
    t=t.absolute()
    path=t/tag
    mode=order[int(tag[1:])-1]
    lines=log(t,tag)
    expect='off' if mode=='off' else 'mapping'
    check([x['event'] for x in lines]==['request',expect,'finished'] and lines[0]['selected']
          and lines[2]['code']==0,'unexpected MO2 events '+str(lines))
    check(lines[2]['status']=={'CACHE':'verified','LOAD':'reuse','off':'idle'}[mode],
          'uncertified event '+str(lines[2]))
    result=lines[1]
    crdw=read(path/'CRDW.log')
    check('CRDW AE 1.1.5' in crdw and not re.search(r'\] \[(?!I\])\w\] |failed|fallback',crdw,re.I),'bad CRDW log')
    direct=re.findall(r'Accelerated data\\([^\\]+)\\',crdw)
    opened=[Path(s.strip()) for s in re.findall(r'Opening: ([^\r\n]+)',crdw)]
    check(len(opened)+len(direct)==len(ROOTS),'incomplete resource groups')
    count=0
    if mode=='off':
        check(not opened and sorted(s.lower() for s in direct)==list(ROOTS),'accelerate')
    else:
        check(result['mode']==mode and 0<result['seconds']<9,'mapping timing')
        pairs=list((t/'state'/'trees').iterdir())
        if catalog_series is None:
            check(len(pairs)==1,'unexpected input change')
            pair=pairs[0]
            first_tag='B1'
        else:
            # Each compared VFS binary must generate its own two complete
            # inventories. Never accept one binary's proof for the other.
            check(len(catalog_series)==len(order) and len(set(catalog_series))==2,'series shape')
            number=int(tag[1:])
            active={int(p.parent.name[1:]) for p in t.glob('B*/session.json')
                    if re.fullmatch(r'B[1-9][0-9]*',p.parent.name)}
            check(number in active and active==set(range(1,max(active)+1)) and
                  max(active)<=len(order),'incomplete catalog samples')
            keys={}
            for i in sorted(active):
                group=catalog_series[i-1]
                event=log(t,'B'+str(i))[1]
                key=event['key']
                check(re.fullmatch(r'[a-f0-9]{64}',key) and keys.setdefault(group,key)==key,
                      'unexpected input within VFS series')
            check(len(set(keys.values()))==len(keys) and {p.name for p in pairs}==set(keys.values()) and
                  all(p.is_dir() and not p.is_symlink() for p in pairs),'unverified catalog folders')
            group=catalog_series[number-1]
            pair=t/'state'/'trees'/keys[group]
            ids=[i+1 for i,k in enumerate(catalog_series) if k==group]
            check(len(ids)>=2 and all(order[i-1]==('CACHE' if k<2 else 'LOAD') for k,i in enumerate(ids)),
                  'expected two independent inventories before reuse')
            first_tag='B'+str(ids[0])
        slot=pair/('one' if tag==first_tag else 'two')
        check(slot.name==result['slot'] and result['stamp']==log(t,'B1')[1]['stamp'],'wrong generation')
        names=sorted('data_'+root+'_.cache' for root in ROOTS)
        check(not direct and sorted(opened)==[slot/'list'/n for n in names],'incorrect cache path')
        files=scan(slot/'list')
        check(files==generation(slot,pair.name),'record hash')
        first=generation(pair/'one',pair.name)
        check(equivalent(files,first),'different generated sequences')
        reference=load(ROOT/'.local/walkTrial/cache-B1.json')
        check(equivalent(first,reference['files']),'different from manual catalog')
        count=sum(r['items'] for r in files.values())
    audio=re.findall(r'\[AudioFileFoundFast\] SUMMARY at kDataLoaded: on, calls (\d+) \(nonAudio (\d+), audio (\d+), fastAlias (\d+), rewriteFb 0, fullFb 0\), checks (\d+), MISMATCHES 0',read(path/'FasterSaveAndStartupLoading.log'))
    check(len(audio)==1,'unverified resource count')
    seen,other,sound,alias,checks=map(int,audio[0])
    check(seen==other+sound and sound==alias and checks and seen==load(ROOT/'.local/walkTrial/cache-B1.json')['items']
          and (mode=='off' or seen==count),'calls')
    return dict(mode=mode,fast=int(mode=='LOAD'),check_seconds=result.get('seconds',0),
                audio=sound,audited=checks,seen=seen,files=count)


def inspect(path,row,order=ORDER,*,first_mode=1,catalog_series=None):
    check(first_mode in (1,2),'invalid initial mode')
    integrated(path,row)
    check(row['catalog']['mode']==(first_mode if path.name=='B1' else 2),'catalog mode')
    row['placement']=placement(path)
    check(row['placement']['fast']==1,'placement')
    row['mapper']=audit(path.parent,path.name,order,catalog_series=catalog_series)


def verify(t,out):
    out.mkdir(parents=True,exist_ok=True)
    tags=[f'B{i+1}' for i in range(len(ORDER))]
    analyze(t,out,tags,'mapper',inspect,('SkyrimStartupWait.dll','SkyrimStartupBulk.dll','SkyrimStartupPlacement.dll'),
            expected_modes=[int(m=='LOAD') for m in ORDER])
    r=load(out/'comparison.json')
    r.pop('warm')
    m=load(t/'mapper.json')
    check(m['script']==hashlib.sha256((t/'held/StartupCatalog.py').read_bytes()).hexdigest(),'script digest')
    r.update(mapper=m,preparation=tags[:2])
    store(out/'comparison.json',r)
    store(out/'drives.json',report(t))
    runs=r['runs']
    check(runs[-1]['save']['frames']>200 and runs[-1]['navigation']['indices']==[0,1,0],'game interaction')
    pairs={}
    for k in ('mo_to_ready','mo_to_menu','mo_to_game','game_to_input','postpost_to_input',
              'input_to_data','data_to_menu','dispatch_elapsed','dispatch_cpu'):
        a,b=([round(r['seconds'][k],6) for r in runs[2:] if r['mapper']['fast']==flag] for flag in (0,1))
        pairs[k]=dict(base=a,automatic=b,mean_change=round(mean(b)-mean(a),6))
    store(out/'effect.json',pairs)
    print(pairs['mo_to_ready'],pairs['mo_to_game'],pairs['game_to_input'])


if __name__=='__main__':
    t=ROOT/'.local/verifiedTrial'
    if len(sys.argv)==2:print(audit(t,sys.argv[1]))
    elif len(sys.argv)==3:print(audit(ROOT/'.local'/sys.argv[1],sys.argv[2]))
    else:verify(t,ROOT/'verification/mapper')
