"""Validate the form table using the existing engine, loader and interactive controls."""
import argparse
from pathlib import Path
import re,sys
ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT/'startup'),str(ROOT/'startup/trace'),str(ROOT)]
from branches.verify import load,check,read,prior,other_components,values,diff
from branches.verify import analyze,same_errors,store,report,compatibility

ORDER=(1,2,0,2,2,0,0,2)
PIN='9576E6C1235AB2E06E599AD0CFD109FDC545E5789DCF4FC560726E403D220EF0'
CAP=192*1024*1024
FIELDS=('pid tid mode reads hits primes updates replacements erases removed compared different '
        'spilled resets pages branches allocated cap').split()


def counters(raw,pid,mode,stage):
    entries=re.findall(r'(?m)\bStartupFormPages1 '+stage+r' ([^\r\n]+)',raw)
    check(len(entries)==1,'form pages '+stage)
    row=list(map(int,entries[0].split()))
    check(len(row)==len(FIELDS) and min(row)>=0,'bad fields')
    r=dict(zip(FIELDS,row))
    check(r['pid']==pid and r['tid']>0 and r['mode']==mode and r['cap']==CAP,'wrong process or mode')
    check(r['allocated']==2048*(r['pages']+r['branches'])<=r['cap'],'bad memory accounting')
    check(not r['different'] and r['hits']<=r['reads'] and r['removed']<=r['erases'] and
          r['replacements']<=r['updates'],'bad outcome')
    if mode==0:
        check(not any(row[3:-1]),'unexpected active table')
    else:
        check(r['reads']>0 and r['updates']>0 and r['hits']>0 and r['allocated']>0,'empty table')
        ops=r['reads']+r['updates']+r['primes']+r['erases']
        check(0<=r['spilled']<ops,'no indexed activity')
        if mode==1:
            check(r['compared']+r['spilled']==ops,'coverage')
        else:
            check(mode==2 and r['compared']==0,'incorrect fast mode')
    return r


def components(raw):
    return sorted(re.findall(r'(?m)\[I\]: (installed [^\r\n]+|set allocator to [^\r\n]+|imports replaced [^\r\n]+)',raw))


def proof(folder,active=None,*,order=ORDER):
    j=int(folder.name[1:])-1
    check(0<=j<len(order) and folder.name=='B'+str(j+1),'run index')
    mode=order[j]
    path=folder/'EngineFixes.log' if active is None else active
    raw=read(path)
    stock=read(ROOT/'.local/wholeProgramTrial/B5/EngineFixes.log')
    pid=load(folder/'session.json')['game_pid']
    check(components(raw)==components(stock) and 'installed form caching patch' in components(raw),'fix list change')
    check(raw.count('EngineFixes v7.0.20 PreLoad')==raw.count('EngineFixes SKSE Load')==1 and
          not re.search(r'\[(?:E|C)\]:',raw),'engine startup')
    check(re.findall(r'(?m)\bStartupFormPages1 start ([^\r\n]+)',raw)==[f'{pid} {mode} {CAP}'],'not activated')
    check(load(folder.parent/'before.json')['plugins']['EngineFixes.dll']==PIN,'unexpected module')
    data=counters(raw,pid,mode,'data')
    result={'fast':int(mode==2),'data':data}
    if active is None:
        check(data['tid']==load(folder/'arrival.json')['tid'],'data thread')
        has=(folder/'save.json').exists()
        check(raw.count('StartupFormPages1 save ')==int(has),'save events')
        if has:
            save=counters(raw,pid,mode,'save')
            check(not mode or save['reads']>data['reads'],'save activity')
            result['save']=save
    timing=re.findall(r'time to main menu (\d+)',raw)
    check(len(timing)==1,'timer')
    result['to_data']=int(timing[0])/1000
    return result


def inspect(folder,row):
    prior.inspect(folder,row,full_after_audit=True,local=True)
    row['pool']=other_components(folder)
    row['pages']=proof(folder)
    row['branch']=values(read(folder/'usvfs.log'),row['pages']['data']['pid'],1 if folder.name=='B1' else 2)


def stats(rows):
    check([r['pages']['data']['mode'] for r in rows]==list(ORDER[2:]),'comparison')
    def by(f):
        return diff(*[[round(f(r),6) for r in rows if r['pages']['data']['mode']==q] for q in (0,2)])
    out={k:by(lambda r:r['seconds'][k]) for k in
         ('mo_to_game','game_to_input','input_to_data','data_to_menu','mo_to_ready','dispatch_cpu','dispatch_elapsed')}
    out['game_to_ready']=by(lambda r:r['seconds']['mo_to_ready']-r['seconds']['mo_to_game'])
    out['after_input']=by(lambda r:r['seconds']['input_to_data']+r['seconds']['data_to_menu'])
    out['engine_report']=by(lambda r:r['pages']['to_data'])
    return out


def verify(t,out):
    tags=['B'+str(i+1) for i in range(len(ORDER))]
    modules=['SkyrimStartupWait.dll','SkyrimStartupBulk.dll','SkyrimStartupPlacement.dll','ActiveStartup.dll']
    out.mkdir(parents=True,exist_ok=True)
    analyze(t,out,tags,'pages',inspect,modules,expected_modes=[int(m==2) for m in ORDER])
    doc=load(out/'comparison.json')
    ref=load(ROOT/'verification/physicalBranches/comparison.json')
    check({**ref['plugins'],'EngineFixes.dll':PIN}==doc['plugins'] and ref['vfs']==doc['vfs'],'unexpected component')
    check(load(t/'metadata/meta.json')==load(t/'metadata/meta-after.json'),'metadata')
    rows=doc['runs']
    check([r['mapper']['mode'] for r in rows]==['CACHE']*2+['LOAD']*6,'catalog')
    doc['compatibility']=compatibility(t,rows)
    doc['pg_errors']=same_errors(t,tags)
    doc['preparation']=tags[:2]
    doc['comparison']=tags[2:]
    doc.pop('warm')
    for r in (rows[0],rows[-1]):
        check(r['save']['frames']>200 and r['navigation']['indices']==[0,1,0] and 'save' in r['pages'],'save')
    for r in rows[1:]:
        check(r['training']['metrics']['used']==rows[0]['training']['metrics']['checked'],'predictions')
        check(r['metadata']['metadata']==rows[0]['metadata']['metadata'],'mod metadata')
    s=stats(rows[2:])
    store(out/'effect.json',s)
    for k,v in s.items():print(k,v['baseline_mean'],v['optimized_mean'],v['pairs'])
    store(out/'drives.json',report(t))
    store(out/'comparison.json',doc)


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('folder',type=Path)
    parser.add_argument('--active-log',type=Path)
    parser.add_argument('--out',type=Path)
    a=parser.parse_args()
    if a.out:
        verify(a.folder,a.out)
    elif a.active_log:
        print(proof(a.folder,a.active_log))
    else:
        d=a.folder
        prior.catalog(d.parent,d.name,prior.CACHE)
        prior.activity(d,full_after_audit=True,local=True)
        other_components(d)
        print(proof(d))
