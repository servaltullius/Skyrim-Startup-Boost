"""Two independent, local generations before measuring reuse on full launches."""
from pathlib import Path
from statistics import mean
import re
import sys
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'startup'))
from combo.compare import load,read,check
from combo.disk_report import report
from ties.verify import analyze
from records.verify import store
from catalog.verify_integrated import inspect as integrated
from schedule.verify_placement import activity as placement
from walkcache.inspect_cache import equivalent,scan

PHASES=['first-CACHE','second-CACHE','ACCELERATE','second-LOAD','second-LOAD',
        'ACCELERATE','ACCELERATE','second-LOAD']


def proof(t,tag,phases=PHASES):
    d=t/tag
    gate=load(t/f'gate-{tag}.json')
    base=load(t/'gate-B1.json')
    inv=gate['inventory']
    phase=gate['mode']
    check(phase==phases[int(tag[1:])-1] and inv['stamp']==base['inventory']['stamp'],'gate')
    check(0<inv['elapsed']<=gate['cost'] and gate['groups']==base['groups'],'gate timing or scope')
    names=sorted('data_'+s+'_.cache' for s in gate['groups'])
    log=read(d/'CRDW.log')
    check('CRDW AE 1.1.5' in log and not re.search(r'\] \[(?!I\])\w\] |failed|fallback',log,re.I),
          'bad log')
    opened=[Path(s.strip()) for s in re.findall(r'Opening: ([^\r\n]+)',log)]
    direct=re.findall(r'Accelerated data\\([^\\]+)\\',log)
    check(len(names)==len(set(names))==len(opened)+len(direct),'coverage')
    files={}
    if phase=='ACCELERATE':
        check(not opened and sorted(s.lower() for s in direct)==gate['groups'],'wrong walk')
    else:
        folder=t/'trees'/phase.split('-')[0]
        check(not direct and sorted(opened)==sorted(folder/n for n in names),'wrong source')
        files=scan(folder)
        check(sorted(files)==names,'file coverage')
        if phase!='first-CACHE':
            first=load(t/'cache-B1.json')
            check(equivalent(first['files'],files) and first['inventory']==inv['stamp'],'different manifests')
        if phase=='second-LOAD':
            check(load(t/'cache-B2.json')['files']==files,'cache mutated')
    return dict(correct=True,mode=phase,fast=int(phase.endswith('-LOAD')),inventory=inv['stamp'],
                items=sum(v['items'] for v in files.values()),groups=len(names),files=files,
                check_seconds=gate['cost'],walk_seconds=inv['elapsed'])


def record(t,tag):
    r=proof(t,tag)
    out=t/f'cache-{tag}.json'
    if out.exists():
        check(load(out)==r,'modified cache proof')
    else:
        store(out,r)
    print(tag,r['mode'],r['items'],r['groups'],r['check_seconds'])
    return r


def inspect(path,row):
    integrated(path,row)
    check(row['catalog']['mode']==(1 if path.name=='B1' else 2),'catalog mode')
    row['placement']=placement(path)
    check(row['placement']['fast']==1,'placement')
    w=record(path.parent,path.name)
    audio=re.findall(r'\[AudioFileFoundFast\] SUMMARY at kDataLoaded: on, calls (\d+) \(nonAudio (\d+), audio (\d+), fastAlias (\d+), rewriteFb 0, fullFb 0\), checks (\d+), MISMATCHES 0',read(path/'FasterSaveAndStartupLoading.log'))
    check(len(audio)==1,'unverified file count')
    count,other,sound,alias,checks=map(int,audio[0])
    check(count==other+sound and alias==sound and checks and count==load(path.parent/'cache-B1.json')['items'],'resource count drift')
    row['walk']=dict(w,seen=count,audio=sound,audited=checks)
    row['seconds']['with_validation']=row['seconds']['mo_to_ready']+(w['check_seconds'] if w['fast'] else 0)


def verify(t,out):
    out.mkdir(exist_ok=True,parents=True)
    tags=['B'+str(i+1) for i in range(len(PHASES))]
    analyze(t,out,tags,'walk',inspect,('SkyrimStartupWait.dll','SkyrimStartupBulk.dll','SkyrimStartupPlacement.dll'),
            expected_modes=[int(p.endswith('-LOAD')) for p in PHASES])
    data=load(out/'comparison.json')
    data.pop('warm')
    runs=data['runs']
    controls=data['restoration']['restored']['control']
    check(controls==load(t/'before.json')['control'],'provider drift')
    check(runs[-1]['save']['frames']>200 and runs[-1]['navigation']['indices']==[0,1,0],'game check')
    data['preparation']=tags[:2]
    store(out/'comparison.json',data)
    store(out/'drives.json',report(t))
    summary={}
    for k in ('mo_to_ready','with_validation','mo_to_game','game_to_input','postpost_to_input',
              'input_to_data','data_to_menu','dispatch_elapsed','dispatch_cpu'):
        a,b=([round(r['seconds'][k],6) for r in runs[2:] if r['walk']['fast']==flag] for flag in (0,1))
        summary[k]=dict(base=a,load=b,mean_change=round(mean(b)-mean(a),6))
    store(out/'effect.json',summary)
    print(summary['mo_to_ready'],summary['with_validation'])


if __name__=='__main__':
    t=ROOT/'.local/walkTrial'
    if len(sys.argv)==2:
        record(t,sys.argv[1])
    else:
        verify(t,ROOT/'verification/walkcache')
