"""Correlate the traversal, VFS and SKSE loader phases. No path identities in logs."""
from pathlib import Path
import sys,re
from statistics import mean
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'startup'))
from combo.compare import load,read,check
from records.verify import fields,store
from combo.disk_report import report
from wait.verify import inspect as inspect_wait
from ties.verify import analyze

HEAD='pid tid mode seq prefix root status rc used dirs workers files preparation_ns delivery_ns names bytes order changed failure compared different'.split()
KEEP=('seq','prefix','root','rc','names','bytes','order')

def parse(text,pid,main,require_audit=True):
    meta=fields(text,'TreeVisitEnd1')
    check(meta['pid']==pid and meta['tid']==main and meta['mode'] in (0,1,2),'tree session')
    groups=re.findall(r'\] TreeVisit1 ([^\r\n]+)',text)
    check(len(groups)==meta['count']>0,'missing traversal')
    rows=[]
    for index,line in enumerate(groups):
        row={k:(x if k in ('prefix','root') else int(x)) for k,x in zip(HEAD,line.split(),strict=True)}
        check(row['seq']==index and row['pid']==pid and row['tid']==main and row['mode']==meta['mode'],'order')
        check(not row['changed'] and not row['failure'],'callback protocol')
        check(row['used']==int(meta['mode']==2 and row['status']==0),'unexpected path')
        if not row['status']:
            if require_audit:
                check(row['rc']==0 and row['files']==row['names'] and not row['different'],'different names')
            check(row['workers']<=row['dirs'],'invalid directory counts')
            check(row['compared']==(row['files'] if meta['mode']==1 else 0),'incomplete audit')
        else:
            check(not (row['used'] or row['compared'] or row['different']),'bad fallback')
        rows.append(row)
    def total(key):
        return sum(r[key] for r in rows)
    return dict(mode=meta['mode'],fast=int(meta['mode']==2),visits=len(rows),entries=total('names'),
        used=total('used'),compared=total('compared'),different=total('different'),background=total('workers'),
        prep_s=round(total('preparation_ns')/1e9,6),delivery_s=round(total('delivery_ns')/1e9,6),
        total_s=round((total('preparation_ns')+total('delivery_ns'))/1e9,6),rows=rows)

def visits(path,strict=True):
    pid=load(path/'session.json')['game_pid']
    tid=int(re.search(r'(?m)^\[.+?\]\s+\[\s*(\d+)\s*\].+SkyrimLoadTrace',read(path/'SkyrimLoadTrace.log'))[1])
    return parse(read(path/'SkyrimStartupLoose.log'),pid,tid,strict)


def check_reference(ref,run):
    check(ref['mode']==1 and ref['compared']>0 and not ref['different'],'reference audit')
    check(len(run['rows'])==len(ref['rows']),'request total')
    for sample,live in zip(ref['rows'],run['rows']):
        check(all(sample[k]==live[k] for k in KEEP),'tree output changed')
        if live['used']:
            check(sample['status']==sample['different']==0 and sample['compared']==live['names'],
                'use outside verified requests')


def inspect(path,row):
    inspect_wait(path,row)
    check(row['wait']['fast']==1,'wait configuration changed')
    r=visits(path)
    row['loose']=r
    row['seconds']['mount']=r['total_s']
    print(path.name,{k:v for k,v in r.items() if k!='rows'})


def summary(t,out,tags):
    analyze(t,out,tags,'loose',inspect,('SkyrimStartupWait.dll','SkyrimStartupLoose.dll'))
    data=load(out/'comparison.json')['runs']
    ref=data[0]['loose']
    for row in data[1:]:
        check_reference(ref,row['loose'])
    store(out/'drives.json',report(t))
    effect={}
    for key in ('mo_to_ready','mo_to_game','game_to_input','postpost_to_d3d','mount','input_to_menu'):
        a,b=([r['seconds'][key] for r in data[1:] if r['loose']['mode']==m] for m in (0,2))
        if a and b:
            effect[key]=dict(native=a,parallel=b,mean_change=round(mean(b)-mean(a),6))
    if effect:
        store(out/'effect.json',effect)
        print(effect['mo_to_ready'],effect['mount'])


if __name__=='__main__':
    if len(sys.argv)>1:
        t=Path(sys.argv[1])
        r=visits(t)
        print({k:v for k,v in r.items() if k!='rows'})
    else:
        t=ROOT/'.local/looseTrial'
        summary(t,ROOT/'verification/loose',[p.name for p in sorted(t.glob('B?')) if (p/'result.json').exists()])
