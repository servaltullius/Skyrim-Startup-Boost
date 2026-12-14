"""Compare repeat file metadata queries with native file attributes in this launch."""
from pathlib import Path
from statistics import mean
import re,sys
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'startup'))
from combo.compare import load,read,check
from combo.disk_report import report
from ties.verify import analyze
from records.verify import fields,store
from catalog.verify_integrated import inspect as integrated
NAMES='phase kind calls filtered records proof eligible observed failed differences timeDiff sizeDiff flagsDiff served'.split()


def parse(body,pid,mode):
    prefix=' '+str(pid)+' '+str(mode)+' '
    lines=re.findall(r'\bSTARTUPSTAT2'+prefix+r'([0-9 ]+)',body)
    end=re.findall(r'\bSTARTUPSTATEND2'+prefix+r'([0-9 ]+)',body)
    check(len(lines)==6 and end==['0'] and mode in (0,1,2),'incomplete or invalidated run')
    rows=[dict(zip(NAMES,map(int,line.split()),strict=True)) for line in lines]
    check([(r['phase'],r['kind']) for r in rows]==[(s,k) for s in (1,2,3) for k in (0,1)],'ordering')
    for r in rows:
        check(r['calls']>=r['filtered']>=r['records']>=r['proof']==r['eligible']>=r['served'],'coverage')
        check(r['records']==r['observed']+r['failed']+r['served'],'incomplete comparisons')
        check(r['observed']>=r['differences']>=max(r[k] for k in ('timeDiff','sizeDiff','flagsDiff')),'mismatches')
        if mode==0:check(not r['filtered'],'unexpected enabled')
        if mode!=2:check(not r['served'],'unexpected serving')
        else:check(r['eligible']-r['served']==(r['eligible']+63)//64,'missing comparison')
    totals={key:sum(r[key] for r in rows) for key in NAMES[2:]}
    check(totals['calls']>0,'empty run')
    return dict(mode=mode,fast=int(mode==2),groups=rows,totals=totals)


def activity(path):
    pid=load(path/'session.json')['game_pid']
    report=fields(read(path/'SkyrimStartupPaths.log'),'PathsEnd1')
    check(report['pid']==pid and report['ok']==1,'client error')
    return parse(read(path/'usvfs.log'),pid,report['mode'])


def inspect(path,row):
    integrated(path,row)
    check(row['catalog']['fast'] and row['ahead']['fast'],'different integration')
    row['attributes']=activity(path)
    print(path.name,row['attributes']['totals'])


def verify(t,out):
    out.mkdir(exist_ok=True,parents=True)
    tags=[p.name for p in sorted(t.glob('B?')) if (p/'result.json').exists()]
    check(len(tags)>=1 and len(tags)%2,'unpaired')
    analyze(t,out,tags,'attributes',inspect,
            ('SkyrimStartupWait.dll','SkyrimStartupBulk.dll','SkyrimStartupPaths.dll'))
    runs=load(out/'comparison.json')['runs']
    check([r['attributes']['mode'] for r in runs]==[1]+[i%2*2 for i in range(len(tags)-1)],'order')
    store(out/'drives.json',report(t))
    if len(runs)<3:return
    summary={}
    for key in ('mo_to_ready','mo_to_menu','mo_to_game','game_to_input','input_to_menu',
                'input_to_data','data_to_menu','dispatch_elapsed','dispatch_cpu',
                'replacer_creation','main_thread_cpu'):
        a,b=([r['seconds'][key] for r in runs[1:] if r['attributes']['fast']==pick] for pick in (0,1))
        summary[key]=dict(base=a,attributes=b,mean_change=round(mean(b)-mean(a),6))
    store(out/'effect.json',summary)
    print(summary['mo_to_ready'])


if __name__=='__main__':
    if len(sys.argv)==2:
        r=activity(Path(sys.argv[1]))
        for g in r['groups']:print(*g.values())
        print(r['totals'])
    elif len(sys.argv)==3:verify(ROOT/'.local'/sys.argv[1],ROOT/'verification'/sys.argv[2])
    else:verify(ROOT/'.local/attributeTrial',ROOT/'verification/attributes')
