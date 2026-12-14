"""Count all entry paths, including those absent from the original fast-path log."""
from pathlib import Path
import argparse,re,sys
ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT/'startup'),str(ROOT)]
from jointtables.verify import (analyze,check,compatibility,load,inspect,report,collect,
                                same_errors,store,MODULE)
from combo.compare import read
ROUTES=('ciOther ciHigh ciLength ciHit ciMiss csOther csEarly csNull '
        'csAsciiSame csHighSame csHighMixed csFirst csSecond csMiss').split()
FIELDS='calls inserted samples ticks longest frequency'.split()


def metrics(log,pid,strings):
    rows=re.findall(r'(?m)\[PoolWork1\] kDataLoaded ([^\r\n]+)',log)
    check(len(rows)==len(ROUTES),'missing or duplicate counters')
    parts={}
    for index,(name,line) in enumerate(zip(ROUTES,rows,strict=True)):
        vals=list(map(int,line.split()))
        check(len(vals)==2+len(FIELDS) and min(vals)>=0 and vals[:2]==[pid,index],'pid or counter drift')
        item=dict(zip(FIELDS,vals[2:],strict=True))
        calls,n,s,t,peak,hz=vals[2:]
        check(hz>0 and calls>=n and calls>=s and
              ((s==t==peak==0) or (s>0 and peak<=t<=peak*s)),'impossible measurement')
        item['sample_avg_ns']=round(1e9*t/(s*hz),1) if s else None
        item['sample_max_us']=round(1e6*peak/hz,2) if s else None
        item['estimated_work_ms']=round(1e3*t*calls/(s*hz),3) if s>=128 else None
        parts[name]=item
    check(len({e['frequency'] for e in parts.values()})==1,'different counter units')
    def count(*keys):return sum(parts[k]['calls'] for k in keys)
    check(count('ciHit')==strings['ci_hits'] and count('ciMiss')==strings['ci_misses'] and
          count('csFirst','csSecond')==strings['hits'] and count('csMiss')==strings['misses'],
          'different active measurements')
    return dict(routes=parts,ci_all=count(*ROUTES[:5]),cs_all=count(*ROUTES[5:]),
                cs_skipped=count(*ROUTES[5:11]),cs_active=strings['calls'])


def with_work(d,r):
    if r:inspect(d,r)
    else:r.update(collect(d))
    r['work']=metrics(read(d/(MODULE+'.log')),load(d/'session.json')['game_pid'],r['strings'])
    for key,part in r['work']['routes'].items():
        if part['calls']:
            print(d.name,key,part['calls'],part['inserted'],part['samples'],part['estimated_work_ms'])


def verify(t,out):
    out.mkdir(parents=True,exist_ok=True)
    tags=['B1','B2']
    modules=['SkyrimStartupWait.dll','SkyrimStartupBulk.dll','SkyrimStartupPlacement.dll','ActiveStartup.dll']
    analyze(t,out,tags,'buffers',with_work,modules,expected_modes=(0,1))
    doc=load(out/'comparison.json')
    reference=load(ROOT/'verification/jointtables/comparison.json')
    proof=load(ROOT/'.local/measures112/optimized/image.json')
    name=MODULE+'.dll'
    check(doc['plugins']=={**reference['plugins'],name:proof['sha256']} and
          reference['plugins'][name]!=proof['sha256'] and doc['vfs']==reference['vfs'],'different DLLs')
    check(load(t/'metadata/meta.json')==load(t/'metadata/meta-after.json'),'metadata')
    rows=doc['runs']
    check([r['mapper']['mode'] for r in rows]==['CACHE','CACHE'] and
          rows[0]['shared']['stamp']==rows[1]['shared']['stamp'],'cache states')
    doc.update(compatibility=compatibility(t,rows),pg_errors=same_errors(t,tags),
               preparation=tags,comparison=[])
    doc.pop('warm')
    store(out/'drives.json',report(t))
    store(out/'comparison.json',doc)


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('folder',type=Path)
    parser.add_argument('--out',type=Path)
    a=parser.parse_args()
    if a.out:verify(a.folder,a.out)
    else:with_work(a.folder,{})
