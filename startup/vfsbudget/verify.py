"""Check paired VFS timings. Outermost calls only. No resource names in the records."""
from pathlib import Path
from collections import defaultdict,Counter
import sys
import re
import argparse

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT/'startup'),str(ROOT/'startup/trace'),str(ROOT)]
from combo.compare import read,load,check
from combo import verify_unified as prior
from overlap.verify import other_components
from ties.verify import analyze
from records.verify import store
from compiler.verify import compatibility

KINDS='open open_dir create create_dir info attributes full_attributes list find_first win_attributes profile full_path load_module ansi_attributes ansi_extended wide_extended'.split()
ROUTES='unmarked external top nested existing_negative multiple game mapped_top mapped_nested mapped_other bypass'.split()
RESULTS='unclassified success absent_name absent_path other'.split()


def parse(raw,expected,worker,main_id):
    def data(marker,width):
        rows=[]
        for m in re.findall(r'(?m)\b'+marker+r' ([^\r\n]+)',raw):
            values=list(map(int,m.split()))
            check(len(values)==width and min(values)>=0,marker+' fields')
            rows.append(values)
        return rows
    ends=data('IOEND1',9)
    check(len(ends)==1,'end missing or duplicated')
    pid,main,loader,hz,count,total,other,oticks,lost=ends[0]
    check(pid==expected and loader==worker and main==main_id and main!=loader and
          min(pid,main,loader,hz,count,total)>0,'wrong process or thread')
    check(lost==0,'unbalanced native pair or overflow')
    result=[];seen=set()
    for a,who,phase,api,route,status,n,ticks,hits,inner in data('IOSTAGE1',10):
        check(a==pid and who in (main,loader) and phase in (1,2,3),'bad thread or phase')
        check(0<=api<len(KINDS) and route<len(ROUTES) and status<len(RESULTS),'category')
        key=(who,phase,api,route,status)
        check(key not in seen and 0<n and hits<=n and inner<=ticks and (hits or not inner),'time or count')
        seen.add(key)
        result.append(dict(thread='main' if who==main else 'worker',phase=phase,operation=KINDS[api],
            route=ROUTES[route],result=RESULTS[status],n=n,us=round(ticks*1e6/hz,2),
            timed=hits,inside_us=round(inner*1e6/hz,2)))
    check(len(result)==count and sum(r['n'] for r in result)==total,'missing rows')
    return dict(pid=pid,main=main,loader=loader,frequency=hz,calls=total,others=other,other_us=round(oticks*1e6/hz,2),
                rows=sorted(result,key=lambda r:-r['us']))


def totals(report):
    out=defaultdict(Counter)
    for r in report['rows']:
        role=r['thread']
        for key in ('sum',r['operation'],'stage'+str(r['phase'])):
            out[role,key].update({k:r[k] for k in ('n','timed','us','inside_us')})
        if r['result'] in ('absent_name','absent_path'):
            for key in ('miss','miss_'+r['route']):
                out[role,key].update({k:r[k] for k in ('n','timed','us','inside_us')})
    return {role+' '+key:{k:round(v,2) for k,v in row.items()} for (role,key),row in sorted(out.items())}


def io(d):
    a=load(d/'arrival.json')
    stamp=re.search(r'(?m)^\[.+?\]\s+\[\s*(\d+)\s*\].+SkyrimLoadTrace',read(d/'SkyrimLoadTrace.log'))
    check(stamp,'main thread')
    r=parse(read(d/'usvfs.log'),a['pid'],a['tid'],int(stamp[1]))
    check(r['pid']==load(d/'session.json')['game_pid'],'PID')
    check(r['calls']>1000 and {q['phase'] for q in r['rows']}=={1,2,3},'insufficient coverage')
    result=totals(r)
    for role in ('main','worker'):
        print(d.name,role,*[(k,round(result.get(role+' '+k,{}).get('us',0)/1e6,3))
              for k in ['sum','miss','miss_top','miss_nested','create','win_attributes','profile']])
    return r,result


def inspect(d,r):
    prior.inspect(d,r,full_after_audit=True,local=True)
    r['pool']=other_components(d)
    report,r['calls']=io(d)
    return report


def verify(t,out):
    tags=['B1','B2','B3','B4']
    modules=['SkyrimStartupWait.dll','SkyrimStartupBulk.dll','SkyrimStartupPlacement.dll','ActiveStartup.dll']
    def save(d,r):store(out/(d.name+'.json'),inspect(d,r))
    analyze(t,out,tags,'unified',save,modules,expected_modes=[0,1,1,1])
    doc=load(out/'comparison.json')
    old=load(ROOT/'verification/referenceCompiled/comparison.json')
    check(old['plugins']==doc['plugins'] and set(old['vfs'])==set(doc['vfs']) and
          {k for k in old['vfs'] if old['vfs'][k]!=doc['vfs'][k]}=={'usvfs_x64.dll'},'changed module')
    check(load(t/'metadata/meta.json')==load(t/'metadata/meta-after.json'),'metadata')
    check([r['mapper']['mode'] for r in doc['runs']]==['CACHE','CACHE','LOAD','LOAD'],'cache states')
    doc['compatibility']=compatibility(t,doc['runs'])
    doc.pop('warm')
    doc['diagnostic']=tags
    doc['repeat']=['B3','B4']
    store(out/'comparison.json',doc)


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('folder',type=Path)
    parser.add_argument('--out',type=Path)
    a=parser.parse_args()
    if a.out:verify(a.folder,a.out)
    else:
        d=a.folder
        prior.catalog(d.parent,d.name,prior.CACHE)
        prior.activity(d,full_after_audit=True,local=True)
        other_components(d)
        io(d)
