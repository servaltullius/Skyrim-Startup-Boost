"""Verify exact-key sharing at the data event and before loading a save."""
import argparse,re,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT/'startup'),str(ROOT/'startup/trace'),str(ROOT)]
from formpages.verify import proof,PIN,check,read,load,other_components,prior,values,ORDER
from branches.verify import analyze,compatibility,same_errors,store,report,diff

MODULE='FasterSaveAndStartupLoading'
FIELDS='pid mode stopped probes matched verified different direct ambiguous shifted extra'.split()


def measure(log,pid,mode,phase='kDataLoaded'):
    check(mode in (0,1,2) and phase in ('kDataLoaded','kPreLoadGame'),'mode or stage')
    lines=re.findall(r'(?m)\[SharedString1\] at '+phase+r' ([^\r\n]+)',log)
    check(len(lines)==1,'missing shared string report')
    words=lines[0].split()
    check(len(words)==len(FIELDS) and all(re.fullmatch(k+r'=\d+',s) for k,s in zip(FIELDS,words)),
          'shared fields')
    row={k:int(v.split('=')[1]) for k,v in zip(FIELDS,words)}
    check(row['pid']==pid and pid>0 and row['mode']==mode and
          not (row['different'] or row['stopped']),'different string or mode')
    measures=re.findall(r'(?m)\[BSStringPoolFast\] SUMMARY at '+phase+r': ([^\r\n]+)',log)
    check(len(measures)==1,'pool summary')
    m=re.fullmatch(r'(on|OFF), CI (\d+) \(hits (\d+), misses (\d+), fb 0\), CS (\d+) '
                   r'\(hits (\d+), misses (\d+), fb 0\), seeded (\d+) buckets \((\d+) entries\), '
                   r'releases (\d+), missWalks (\d+), indexed (\d+)/(\d+) \(([\d.]+) MiB\), '
                   r'checks (\d+), MISMATCHES 0(; freed)?',measures[0])
    save=phase=='kPreLoadGame'
    check(m and (m[1]=='OFF')==bool(m[16])==save,'pool inactive or errors')
    ci,ci_hit,ci_miss,calls,hits,misses,buckets,seeded,releases,walk,entries,exact=map(int,m.group(*range(2,14)))
    check(ci==ci_hit+ci_miss and calls==hits+misses and min(calls,hits,misses,ci_hit,ci_miss,buckets,entries,int(m[15]))>0,
          'request counts')
    check((mode==2)==(exact==0)==(row['extra']==0),'secondary map')
    mib=float(m[14])
    check(mib>0 and row['extra'] < (mib+.05)*1048576,'storage accounting')
    n=row['probes']
    if mode:
        check(calls+misses<=n<=2*calls and row['matched']==hits,'coverage')
        check(row['ambiguous']+row['shifted']<=row['direct']<=n,'fallback')
        check(0<row['verified']<=n and (row['verified']==n if mode==1 else row['verified']>=n//64),
              'validation coverage')
    else:
        check(all(row[k]==0 for k in FIELDS[2:-1]),'disabled checks ran')
    row.update(calls=calls,hits=hits,misses=misses,ci_calls=ci,ci_hits=ci_hit,ci_misses=ci_miss,checks=int(m[15]),
               entries=entries,exact_entries=exact,mib=mib,fast=int(mode==2))
    return row


def details(folder,live=None,*,order=ORDER):
    i=int(folder.name[1:])-1
    check(0<=i<8 and folder.name==f'B{i+1}','run number')
    mode=order[i]
    pid=load(folder/'session.json')['game_pid']
    log=read((live or folder)/(MODULE+'.log'))
    strings=measure(log,pid,mode)
    if live is None:
        has=(folder/'save.json').exists()
        check(log.count('[SharedString1]')==1+int(has),'number of summaries')
        if has:
            follow=measure(log,pid,mode,'kPreLoadGame')
            check(follow['calls']>=strings['calls'] and follow['ci_calls']>strings['ci_calls'],'save event')
            strings['save']=follow
    ef=proof(folder,(live/'EngineFixes.log') if live else None,order=(1,)+(2,)*7)
    result=dict(strings=strings,pages=ef)
    if not live:
        result.update(pool=other_components(folder),branch=values(read(folder/'usvfs.log'),pid,1 if not i else 2))
    return result


def inspect(folder,row):
    prior.inspect(folder,row,full_after_audit=True,local=True)
    row.update(details(folder))
    w=row['placement']['worker']
    row['seconds'].update(life=w['life']/1e6,cpu=(w['user']+w['kernel'])/1e6)


def stats(runs):
    check([r['strings']['mode'] for r in runs]==list(ORDER[2:]),'comparison order')
    def group(fn):
        return diff(*[[round(fn(r),6) for r in runs if r['strings']['mode']==q] for q in (0,2)])
    out={k:group(lambda r:r['seconds'][k]) for k in
         ('mo_to_ready','mo_to_game','game_to_input','input_to_data','data_to_menu',
          'life','cpu','dispatch_cpu','dispatch_elapsed')}
    out['game_to_ready']=group(lambda r:r['seconds']['mo_to_ready']-r['seconds']['mo_to_game'])
    out['after_input']=group(lambda r:r['seconds']['input_to_data']+r['seconds']['data_to_menu'])
    out['pool_mib']=group(lambda r:r['strings']['mib'])
    return out


def verify(t,out,expected_hash):
    check(re.fullmatch('[0-9A-F]{64}',expected_hash),'binary digest')
    tags=['B'+str(i+1) for i in range(len(ORDER))]
    modules=['SkyrimStartupWait.dll','SkyrimStartupBulk.dll','SkyrimStartupPlacement.dll','ActiveStartup.dll']
    out.mkdir(exist_ok=True,parents=True)
    analyze(t,out,tags,'strings',inspect,modules,expected_modes=[int(m==2) for m in ORDER])
    doc=load(out/'comparison.json')
    ref=load(ROOT/'verification/formPages/comparison.json')
    check(doc['plugins']=={**ref['plugins'],MODULE+'.dll':expected_hash} and doc['plugins']['EngineFixes.dll']==PIN and
          doc['vfs']==ref['vfs'] and ref['plugins'][MODULE+'.dll']!=expected_hash,'wrong modules')
    check(load(t/'metadata/meta.json')==load(t/'metadata/meta-after.json'),'metadata')
    runs=doc['runs']
    check([r['mapper']['mode'] for r in runs]==['CACHE','CACHE']+['LOAD']*6,'catalog')
    doc.update(compatibility=compatibility(t,runs),pg_errors=same_errors(t,tags),preparation=tags[:2],comparison=tags[2:])
    doc.pop('warm')
    for r in (runs[0],runs[-1]):
        check(r['save']['frames']>200 and r['navigation']['indices']==[0,1,0] and 'save' in r['pages']
            and 'save' in r['strings'],'interactive')
    for r in runs[1:]:
        check(r['strings']['calls']==runs[0]['strings']['calls'],'exact call population changed')
        check(r['training']['metrics']['used']==runs[0]['training']['metrics']['checked'],'predictions')
        check(r['metadata']['metadata']==runs[0]['metadata']['metadata'],'metadata count')
    s=stats(runs[2:])
    store(out/'effect.json',s)
    for k,v in s.items():print(k,v['baseline_mean'],v['optimized_mean'],v['pairs'])
    store(out/'drives.json',report(t))
    store(out/'comparison.json',doc)


if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('folder',type=Path)
    p.add_argument('--out',type=Path)
    p.add_argument('--sha')
    p.add_argument('--live',type=Path)
    a=p.parse_args()
    if a.out:
        if not a.sha or a.live:p.error('missing SHA or unexpected live log')
        verify(a.folder,a.out,a.sha)
    else:
        if not a.live:
            prior.catalog(a.folder.parent,a.folder.name,prior.CACHE)
            prior.activity(a.folder,full_after_audit=True,local=True)
        print(details(a.folder,a.live)['strings'])
