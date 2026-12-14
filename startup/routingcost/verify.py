"""Check and summarize real Windows operations from the diagnostic-only build."""
import argparse,re,sys
from collections import defaultdict
from pathlib import Path
from statistics import mean
ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/'startup'),str(ROOT/'startup/trace')]
from startup.routingcost.render import script,PIN
from startup.fileclasses.verify import STAGES,TOPICS,decode
from startup.earlyviews.verify import run as verify_launch,load,check,sha,store,healthy,read

PRIOR=ROOT/'.local/earlyArmedTrial/B8/Modex.log'
PLAN=(1,2,2,2)
HEAD=('pid','main','loader','hz','start','plugins','input','loaded','end','rows','all','other','lost')
COLUMNS=('pid','tid','phase','api','routed','read','shape','extension','status',
         'count','before','physical','peak','id')
APIS=('fast','slow','attributeEx','attribute')
SHAPES=('other','game','data','gameBranch','dataBranch','plugins','strings','duplicateData','mods')
RESULTS=('ok','missing','parent','other')


def parse(raw,pid,main,loader,seconds):
    records=list(decode(raw,'STARTUPRCEND1',HEAD))
    check(len(records)==1,'incomplete report')
    h=records[0]
    check((h['pid'],h['main'],h['loader'])==(pid,main,loader) and 0<main!=loader>0,'identity')
    times=[h[k] for k in HEAD[4:9]]
    check(h['hz'] and not h['lost'] and times[0]>0 and all(a<b for a,b in zip(times,times[1:]))
          and (times[-1]-times[0])/h['hz']<=seconds+.1,'time order or coverage')
    rows=list(decode(raw,'STARTUPRC1',COLUMNS))
    check(len(rows)==h['rows']>0 and sum(r['count'] for r in rows)+h['other']==h['all'],'events')
    seen=set()
    out=[]
    for i,r in enumerate(rows):
        label=tuple(r[k] for k in COLUMNS[1:9])
        check(r['id']==i and r['pid']==pid and label not in seen and r['tid'] in (main,loader),'duplicate or mixed record')
        seen.add(label)
        check(0<r['count'] and r['peak']<=r['physical']<=r['peak']*r['count'],'elapsed')
        check(r['read']<2 and r['routed']<2,'flags')
        item=dict(role='main' if r['tid']==main else 'loader',routed=bool(r['routed']),
                  read=bool(r['read']),count=r['count'])
        for k,names in [('api',APIS),('phase',STAGES),('shape',SHAPES),('extension',TOPICS),('status',RESULTS)]:
            check(0<=r[k]<len(names),'label')
            item[k]=names[r[k]]
        for k in ('before','physical','peak'):item[k+'_ms']=round(1000*r[k]/h['hz'],5)
        out.append(item)
    for t in (main,loader):
        charge=sum(r['before']+r['physical'] for r in rows if r['tid']==t)
        check(0<charge<=times[-1]-times[0],'nested counts')
    return dict(header=h,rows=out)


def profile(d):
    session=load(d/'session.json')
    pid=session['game_pid']
    event=load(d/'arrival.json')
    result=load(d/'result.json')
    check(session['usvfs_hash'].lower()==PIN and event['pid']==pid,'process and build')
    matches=re.findall(r'(?m)^\[.+?\] \[\s*(\d+)\s*\] \[I\] BulkEnd1 pid=(\d+) mode=(\d+) ok=1\s*$',
                       read(d/'SkyrimStartupBulk.log'))
    check(len(matches)==1 and int(matches[0][1])==pid and int(matches[0][2])==(1 if d.name=='B1' else 2),
          'bulk completion')
    return parse(read(d/'usvfs.log'),pid,int(matches[0][0]),event['tid'],result['seconds']['game_to_menu'])


def full(d):
    launch=verify_launch(d,plan=PLAN,pin=PIN,render=script,reference=PRIOR,prior_age=7)
    return dict(tag=d.name,launch=launch,**profile(d))


def summary(data):
    groups=defaultdict(lambda:[0,0,0])
    for r in data['rows']:
        key=tuple(r[k] for k in ('role','api','routed','read','shape','extension','status'))
        bucket=groups[key]
        for j,name in enumerate(('count','before_ms','physical_ms')):bucket[j]+=r[name]
    return groups


def top(data):
    rows=summary(data)
    for key,v in sorted(rows.items(),key=lambda p:-p[1][2])[:12]:
        print('/'.join(map(str,key)),v[0],round(v[1],3),round(v[2],3))

def measure(rows):
    # Average per launch, counting an absent group as zero.
    costs=[summary(d) for d in rows]
    all_keys=set().union(*(set(x) for x in costs))
    items=[]
    for key in sorted(all_keys):
        value=dict(zip(('role','api','routed','read','shape','extension','status'),key))
        for i,col in enumerate(('calls','before_ms','physical_ms')):
            value[col]=round(mean(x.get(key,(0,0,0))[i] for x in costs),4)
        items.append(value)
    by_role={}
    for role in ('main','loader'):
        mine=[q for q in items if q['role']==role]
        for label,predicate in [
                ('all',lambda r:True),('routed',lambda r:r['routed']),
                ('open',lambda r:r['api'] in APIS[:2]),('no_file',lambda r:not r['routed']
                 and r['read'] and r['status'] in ('missing','parent')),
                ('direct',lambda r:not r['routed'] and r['read'] and r['shape']=='data' and r['status']=='missing')]:
            hits=[r for r in mine if predicate(r)]
            by_role[role+'_'+label]={k:round(sum(q[k] for q in hits),4)for k in ('calls','before_ms','physical_ms')}
    return dict(tags=[d['tag'] for d in rows],totals=by_role,rows=sorted(items,key=lambda r:-r['physical_ms']))


def verify(t,out):
    state=load(t/'verified.json')
    before=load(t/'before.json')
    healthy(load(t/'health-final.json'),len(PLAN),state['checked'])
    check(state['lease_released'] and not state['running'] and state['rootbuilder'] and
          state['control']==before['control'] and state['test_files_absent']>0,'restore')
    check(load(t/'metadata/meta-after.json')==load(t/'metadata/meta.json'),'metadata')
    check(sha(ROOT/'.local/routeCost131/lib/usvfs_x64.dll').lower()==PIN==
          before['B']['usvfs_x64.dll']['sha'].lower(),'diagnostic hash')
    check(all(sha(t/'held'/marker)==sha(t/'mode-fast') for marker in
              ('B2-SkyrimStartupEarly.audit','B5-SkyrimStartupEarly.fast','B5-ActiveStartup.fast')),'markers')
    rows=[full(t/f'B{i+1}') for i in range(len(PLAN))]
    for doc in rows:
        a,b=doc['launch'],rows[0]['launch']
        check(a['loaded']==b['loaded'] and a['common']==b['common'],'plugin sequence')
        for k in ('snapshot','parts','files','cells'):
            check(a['checks'][k]==b['checks'][k],'catalog changed')
        store(out/(doc['tag']+'.json'),doc)
    stats=measure(rows[2:])
    stats['restored']={k:state[k]for k in ('controls_verified','test_files_absent','lease_released','checked')}
    store(out/'summary.json',stats)
    print(stats['totals'])


if __name__=='__main__':
    cli=argparse.ArgumentParser()
    cli.add_argument('folder',type=Path)
    cli.add_argument('--out',type=Path)
    cli.add_argument('--profile-only',action='store_true')
    args=cli.parse_args()
    if args.out:verify(args.folder,args.out)
    else:
        doc=profile(args.folder) if args.profile_only else full(args.folder)
        print(doc['header'])
        if 'launch' in doc:print(doc['launch']['intervals'])
        top(doc)
