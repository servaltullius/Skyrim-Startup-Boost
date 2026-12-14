from pathlib import Path
import sys, re, json
from datetime import datetime,timezone,timedelta
from collections import Counter
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from startup.traversal.analyze import check,extract,load,read,save_json
from combo.boost import combined_run,check_runs
from combo.full import verify_restore
from pixels.verify import inspect
from resolve.verify import counters

def ticks(value):
    return datetime(1601,1,1,tzinfo=timezone.utc)+timedelta(microseconds=value//10)


def investigate(log,pid):
    rows=re.findall(r'\bSTARTUPPROOF1 (\d+) (\d+) (\d+) (\d+) (\d+)',log)
    check(len(rows)>1,'no proof')
    inv=pow(1099511628211,-1,1<<64)
    mask=(1<<64)-1
    results={}
    checks=load(ROOT/'.local/reviewScanTrial/ime-after-save.json')
    first=checks['write']-504911232000000000
    local=timezone(timedelta(hours=9))
    starts={}
    for p in (ROOT/'.local').glob('*Trial/*/zzzz_TypeMode.log'):
        if p.parent.name in ('backup','held'):continue
        l=re.findall(r'^\[(\d\d:\d\d:\d\d\.\d+)\].*?SimpleImeMenu is Closed',read(p),re.M)
        if not l:continue
        k=p.parent.parent.name+'/'+p.parent.name
        day=datetime.fromtimestamp(p.stat().st_mtime,tz=local).date().isoformat()
        starts[k]=datetime.fromisoformat(day+'T'+l[0]).replace(tzinfo=local)
    for raw in rows:
        process,n,original,previous,intermediate=map(int,raw)
        check(pid==process and n>0,'session changed')
        possibilities=[]
        for size in range(0,16385):
            candidate=((intermediate^size)*inv&mask)^previous
            if abs(candidate-first)>864000000000: continue
            when=ticks(candidate).astimezone(local)
            for name,value in starts.items():
                ms=(when-value).total_seconds()*1000
                if abs(ms)<=8:
                    possibilities.append({'bytes':size,'offset_ms':round(ms,4),'event':name,'ticks':candidate})
        results[str(original)]=dict(evidence=possibilities)
    check(any(e['ticks']==first and e['bytes']==checks['length'] for r in results.values() for e in r['evidence']),
          'reconstructed metadata must match preserved current file')
    return results


if __name__=='__main__':
    t=ROOT/'.local/metadataTrial'
    d=t/'B1'
    meta=load(d/'arrival.json')
    u=investigate(read(d/'usvfs.log'),meta['pid'])
    print({k:v['evidence'] for k,v in u.items() if v['evidence']})
    r=combined_run(t,'B1',filling=True,modules=('SkyrimStartupForms.dll','SkyrimStartupPixels.dll'))
    r['resolver']=counters(read(d/'SkyrimStartupForms.log'),meta['pid'],meta['tid'],'fast',False)
    r['pixels']=inspect(read(d/'SkyrimStartupPixels.log'),meta['pid'],meta['tid'],'fast',False)
    r['measurements']=extract(d,19)
    check_runs([r],load(ROOT/'verification/pixels/comparison.json')['runs'][3])
    out=dict(digests=u,measurement=r)
    if (t/'B2/usvfs.log').exists():
        other=t/'B2'
        warm=combined_run(t,'B2',modules=('SkyrimStartupForms.dll','SkyrimStartupPixels.dll'))
        m=load(other/'arrival.json')
        warm['resolver']=counters(read(other/'SkyrimStartupForms.log'),m['pid'],m['tid'],'fast',False)
        warm['pixels']=inspect(read(other/'SkyrimStartupPixels.log'),m['pid'],m['tid'],'fast',False)
        warm['measurements']=extract(other,19)
        check_runs([r,warm],load(ROOT/'verification/pixels/comparison.json')['runs'][3])
        check(investigate(read(other/'usvfs.log'),m['pid'])==u,'inconsistent replay')
        out['warm']=warm
    if (t/'verified.json').exists():out['restoration']=verify_restore(t)
    save_json(ROOT/'verification/metadata/counter.json',out)
