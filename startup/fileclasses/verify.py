"""Account for outer request durations and separately report nested Native calls."""
import argparse
from pathlib import Path
import re
from statistics import mean
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/'startup'),str(ROOT/'startup/trace')]
from startup.fileclasses.render import PIN,script
from startup.shareddirs.key_parts import FIELDS
from resourcework import guarded as suite
from resourcework.guarded import load,check,sha,store,TAGS
from resourcework.verify import STEADY,ordered,record,receipt,MODES,inspect_window,config,read
from combo import verify_unified as unified
from walkcache.verify_mapper import audit
from walkcache.build_addon import script_settings

STAGES=('early','plugins','loading','later')
OPS=('Open','DirOpen','Create','DirCreate','Basic','Full','ByName','Directory','Attributes',
     'AttributeEx','Find','Profile','Load','FullPath','Close')
TOPICS=('None','Other','Folder','Plugin','Archive','Strings','Library','Ini','Settings',
        'Data','Mesh','Image','Font','Animation','Script','Log','Shader','Sound','Pattern','Interface')
RESULTS=('Unknown','Success','NameMissing','PathMissing','Other')
HEAD=('pid','main','loader','hz','start','plugin','input','data','end','rows','calls','other','overflow','lost')
COLS=('pid','tid','phase','child','op','topic','status','calls','ticks','peak','names','unique','initial','overflow','id')


def decode(raw,token,fields):
    for line in raw.splitlines():
        if token not in line:continue
        suffix=line.split(token,1)[1].strip()
        check(line.count(token)==1 and re.fullmatch(r'[0-9]+(?: [0-9]+)*',suffix),'invalid survey row')
        values=[int(x) for x in suffix.split()]
        check(len(values)==len(fields) and max(values)<2**64,'survey field count or range')
        yield dict(zip(fields,values))


def parse(raw,pid,main,loader,seconds):
    header=list(decode(raw,'STARTUPFCEND1',HEAD))
    check(len(header)==1,'incomplete survey')
    h=header[0]
    check((h['pid'],h['main'],h['loader'])==(pid,main,loader) and 0<main!=loader>0,
          'unexpected process or thread')
    times=[h[k] for k in HEAD[4:9]]
    check(not h['lost'] and h['hz'] and all(a<b for a,b in zip(times,times[1:]))
          and times[0]>0 and (times[-1]-times[0])/h['hz']<=seconds+.05,'time range or lost rows')
    rows=list(decode(raw,'STARTUPFC1',COLS))
    check(len(rows)==h['rows']>0 and h['other']+sum(x['calls'] for x in rows)==h['calls']
          and sum(x['overflow'] for x in rows)<=h['overflow'],'row or request count')
    found=set()
    out=[]
    for j,r in enumerate(rows):
        tid,phase,child,op,topic,code=(r[k] for k in COLS[1:7])
        k=tid,phase,child,op,topic,code
        check(k not in found and r['pid']==pid and tid in (main,loader) and r['id']==j,
              'duplicate or mixed survey row')
        found.add(k)
        check(phase<len(STAGES) and child<2 and op<len(OPS) and topic<len(TOPICS) and code<len(RESULTS)
              and (not child or op<8 or OPS[op]=='Close'),'category')
        check(0<r['calls'] and r['unique']+r['overflow']<=r['names']<=r['calls']
             and r['peak']<=r['ticks']<=r['calls']*r['peak'] and r['initial']<=r['ticks']
             and r['initial']<=r['unique']*r['peak'],'timer or distinct count')
        check(r['names']==(0 if topic==0 else r['calls']),'unexpected filename data')
        row=dict(role='main' if tid==main else 'loader',phase=STAGES[phase],nested=bool(child),
                 operation=OPS[op],topic=TOPICS[topic],status=RESULTS[code])
        row.update({k:r[k] for k in ('calls','names','unique','overflow')})
        for n,f in [('ms','ticks'),('first_ms','initial'),('max_ms','peak')]:row[n]=round(1000*r[f]/h['hz'],5)
        out.append(row)
    for tid in (main,loader):
        samples=[x for x in rows if x['tid']==tid]
        outside=sum(x['ticks'] for x in samples if not x['child'])
        inside=sum(x['ticks'] for x in samples if x['child'])
        check(0<outside<=times[-1]-times[0] and inside<=outside,'double counted operation')
    return dict(summary=h,durations={k:(t-s)/h['hz'] for k,s,t in zip(STAGES,times,times[1:])},rows=out)

def verify_plugins(d,*,tags=TAGS[:4],render=script,clients=suite.prior.clients,
                   reference=ROOT/'.local/catalogPartsTrial/A2/Modex.log',seeded=False,catalog_series=None):
    tag=d.name
    j=int(tag[1:])-1
    check(tag in tags and tag==f'B{j+1}','tag')
    t=d.parent
    suite.event(t,tag)
    suite.disabled(t)
    suite.validate_reader(suite.trace(d,t/'metadata'))
    check(load(t/'health-B1.json')['incidents']==[],'first application fault')
    previous=reference
    check(sha(t/'prior.log')==sha(previous) and ('CellReceipt1' in read(previous))==seeded,'prior receipt')
    check(config(t,d)==inspect_window(d)['fast']==1,'progress module')
    p=t/'StartupCatalog.py'
    if (t/'verified.json').exists():p=t/'held/StartupCatalog.py'
    raw=p.read_bytes()
    check(render(script_settings(raw))==raw and sha(p).lower()==load(t/'mapper.json')['script'].lower(),
          'catalog identity')
    proof=receipt(d,record(d),j,modes=MODES,seeded=seeded)
    check(proof['certificate']['samples']==suite.prior.previous.sample_receipt()['samples'],'receipt drift')
    # Separate proofs are required for each binary, including the organizer.
    warmups=2 if catalog_series is None else 4
    if catalog_series is not None:
        check(len(catalog_series)==len(tags)==8 and len(set(catalog_series))==2 and
              catalog_series[0]==catalog_series[1]!=catalog_series[2]==catalog_series[3],
              'catalog order')
    cache=('CACHE',)*warmups+('LOAD',)*(len(unified.CACHE)-warmups)
    evidence=ordered(d,order=STEADY,shared_order=tuple(int(x=='LOAD') for x in cache),warmups=warmups)
    check(set(evidence['shared']['parts'])==set(FIELDS),'missing input signatures')
    mode=audit(t,tag,cache,catalog_series=catalog_series)
    check(mode['fast']==int(j>=warmups),'cache state')
    res=clients(d)
    check(res['mode']==2,'unexpected resource clients')
    if j:
        state=unified.activity(d,installed=True,local=True,audited=t/'B1',observe_metadata=True)
        check(state['unified']['fast']==1 and not state['metadata']['fast'],'fast mode')
    else:
        check(unified.buffers(d,1)['fast']==unified.patterns(d,1)['fast']==unified.settings(d,1)['fast']
              ==unified.early(d)['fast']==unified.metadata(d,0,t/'metadata')['fast']==0,'unverified audit')
        evt=load(d/'arrival.json')
        for module,inspect in [('SkyrimStartupForms',unified.forms),('SkyrimStartupPixels',unified.images)]:
            raw=read(d/(module+'.log'))
            unified.verify_client(raw,module,evt['pid'],True)
            inspect(raw,evt['pid'],evt['tid'],'fast',False)
    return dict(snapshot=evidence['shared']['stamp'],parts=evidence['shared']['parts'],
                files=mode['files'],phase=mode['mode'],cells=proof['entries'])


def run(d):
    session=load(d/'session.json')
    evt=load(d/'arrival.json')
    seconds=load(d/'result.json')['seconds']
    pid=session['game_pid']
    check(session['usvfs_hash'].lower()==PIN and evt['pid']==pid,'wrong VFS or session')
    match=re.findall(r'(?m)^\[.+?\] \[\s*(\d+)\s*\] \[I\] BulkEnd1 pid=(\d+) mode=(\d+) ok=1\s*$',
                     read(d/'SkyrimStartupBulk.log'))
    check(len(match)==1 and int(match[0][1])==pid and int(match[0][2])==(1 if d.name=='B1' else 2),
          'incorrect coordinator')
    main=int(match[0][0])
    measurement=parse(read(d/'usvfs.log'),pid,main,evt['tid'],seconds['game_to_menu'])
    verification=verify_plugins(d)
    return dict(label=d.name,checks=verification,**measurement)


def summarize(run):
    out={}
    for r in run['rows']:
        # Loader first matters after kInputLoaded. Main can still be active then.
        # Keep both separate here so no sum spans simultaneously working threads.
        if r['nested']:continue
        key=r['role']+'_'+r['phase']
        cell=out.setdefault(key,dict(count=0,ms=0.))
        cell['count']+=r['calls']
        cell['ms']=round(cell['ms']+r['ms'],5)
    return out


def verify(t,out):
    base=load(t/'before.json')
    status=load(t/'verified.json')
    suite.healthy(load(t/'health-final.json'),4,status['checked'])
    check(status['lease_released'] and status['control']==base['control'] and status['test_files_absent']>0,
          'missing restoration or lock release')
    check(load(t/'metadata/meta-after.json')==load(t/'metadata/meta.json'),'metadata changed')
    check(sha(ROOT/'.local/fileClasses127/lib/usvfs_x64.dll').lower()==PIN,'diagnostic binary')
    ref=load(ROOT/'verification/catalogOnly/comparison.json')['package']['files']
    check(base['B']['usvfs_x64.dll']['sha'].lower()==PIN and all(ref[k]==v for k,v in base['plugins'].items()),
          'different build')
    rows=[]
    for j in range(1,5):
        r=run(t/f'B{j}')
        if j>1:
            for name in ('parts','snapshot','files','cells'):
                check(r['checks'][name]==rows[0]['checks'][name],'input changed')
        r['totals']=summarize(r)
        rows.append(r)
    out.mkdir(exist_ok=True,parents=True)
    for row in rows:store(out/(row['label']+'.json'),row)
    candidates=ranking(rows[2:])
    store(out/'summary.json',dict(pin=PIN,restored=status['checked'],sessions=len(rows),
                                  totals=[r['totals'] for r in rows],ranking=candidates))
    print(candidates[:3])

def ranking(rows):
    check([x['label'] for x in rows]==['B3','B4'],'two reuse samples required')
    buckets={}
    for sequence,run in enumerate(rows):
        for r in run['rows']:
            if r['nested']:continue
            key=tuple(r[f] for f in ('role','phase','operation','topic','status'))
            check((key,sequence) not in buckets,'duplicate decision')
            buckets[key,sequence]=r
    stats=[]
    for k in sorted({v[0] for v in buckets}):
        pair=[buckets.get((k,j),{}) for j in range(2)]
        if max(r.get('ms',0) for r in pair)<5.:continue
        item=dict(zip(('role','phase','operation','topic','status'),k))
        for name in ('calls','ms','max_ms','names','unique','overflow','first_ms'):
            item[name]=[d.get(name,0) for d in pair]
        item['mean_ms']=round(mean(item['ms']),4)
        item['repeat_ms']=None if sum(item['overflow']) or sum(item['names'])!=sum(item['calls']) else round(
            item['mean_ms']-mean(item['first_ms']),4)
        stats.append(item)
    return sorted(stats,key=lambda a:-a['mean_ms'])


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('path',type=Path)
    parser.add_argument('--out',type=Path)
    opt=parser.parse_args()
    if opt.out:verify(opt.path,opt.out)
    else:
        result=run(opt.path)
        print(result['summary'])
        print(summarize(result))
