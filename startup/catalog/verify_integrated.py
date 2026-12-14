"""Check two independently audited optimizations in the same launch."""
from pathlib import Path
from statistics import mean
import sys
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'startup'))
from combo.compare import load,read,check
from combo.disk_report import report
from combo.full import verify_restore
from ties.verify import analyze
from records.verify import store
from ahead.verify import inspect as inspect_reader
from catalog.verify import activity


def inspect(path,row):
    row['catalog']=activity(path)
    inspect_reader(path,row,row['catalog']['mode'])
    check(row['catalog']['mode']==row['ahead']['mode'],'switches disagree')
    if row['catalog']['mode']:
        s=row['catalog']['summary']
        c=row['catalog']['totals']
        a=row['ahead']
        check(s['done']==1 and not (s['error'] or s['unusable'] or s['failed']),'monitor unavailable')
        check(not c['different'] and c['checked'],'unverified directory data')
        check(not (a['flags'] or a['first'] or a['second'] or a['different']),'unverified animation data')
    if (path/'movement.json').exists():
        m=load(path/'movement.json')
        check(m['pid']==load(path/'session.json')['game_pid'] and m['indices']==[0,1,0] and not m['held'],'menu input')
        row['navigation']=m


def verify(t,out):
    out.mkdir(exist_ok=True,parents=True)
    tags=[p.name for p in sorted(t.glob('B?')) if (p/'result.json').exists()]
    check(len(tags)>0 and len(tags)%2==1,'unpaired launches')
    analyze(t,out,tags,'catalog',inspect,('SkyrimStartupWait.dll','SkyrimStartupBulk.dll'))
    runs=load(out/'comparison.json')['runs']
    check([r['catalog']['mode'] for r in runs]==[1,0,2,2,0,0,2][:len(tags)],'order')
    store(out/'drives.json',report(t))
    if len(runs)<3:return
    summary={}
    for key in ('mo_to_ready','mo_to_menu','mo_to_game','game_to_input','input_to_menu',
                'input_to_data','data_to_menu','dispatch_elapsed','dispatch_cpu',
                'replacer_creation','main_thread_cpu'):
        a,b=([r['seconds'][key] for r in runs[1:] if r['catalog']['fast']==pick] for pick in (0,1))
        summary[key]=dict(base=a,combined=b,mean_change=round(mean(b)-mean(a),6))
    store(out/'effect.json',summary)
    print(summary['mo_to_ready'])


if __name__=='__main__':
    if len(sys.argv)==3:
        verify(ROOT/'.local'/sys.argv[1],ROOT/'verification'/sys.argv[2])
    else:
        verify(ROOT/'.local/integratedTrial',ROOT/'verification/integrated')
