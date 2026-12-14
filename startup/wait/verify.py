"""Analyze paired startup wait trials with matching archived payloads."""
from pathlib import Path
from statistics import mean,median
import re,sys
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'startup'))
from ties.verify import analyze
from traffic.verify import scoped
from records.verify import fields,store
from combo.compare import read,load,check
from combo.disk_report import report
from combo.full import delivery


def validate(data,main,pid):
    r=fields(data,'InitWait1')
    check(r['pid']==pid and r['tid']==main,'wait ownership')
    check(r['guard']==1 and r['errors']==0,'wait guard or fallback')
    check(r['fast'] in (0,1) and min(r[k] for k in ['calls','timeout','input'])>=0,'bad count')
    check(r['calls']==r['timeout']+r['input'] and bool(r['calls'])==bool(r['fast']),'not applied')
    check(0<r['cpu_us']<=r['wall_us']+100000,'timing')
    return r


def inspect(path,row):
    scoped(path,row)
    tid=int(re.search(r'(?m)^\[.+?\]\s+\[\s*(\d+)\s*\].+SkyrimLoadTrace',read(path/'SkyrimLoadTrace.log'))[1])
    pid=load(path/'session.json')['game_pid']
    x=validate(read(path/'SkyrimStartupWait.log'),tid,pid)
    row['wait']=x
    sec=row['seconds']
    check(abs(x['wall_us']/1e6-sec['input_to_data']-sec['data_to_menu'])<0.35,'window disagreement')
    d=delivery(path)
    sec['main_thread_cpu']=round(x['cpu_us']/1e6,6)
    sec['input_to_menu']=round(x['wall_us']/1e6,6)
    sec['dispatch_elapsed']=d['elapsed']
    sec['dispatch_cpu']=d['cpu_s']
    sec['outside_dispatch']=sec['input_to_menu']-sec['dispatch_elapsed']
    print(path.name,x)


def compare(t,out,tags):
    analyze(t,out,tags,'wait',inspect,('SkyrimStartupWait.dll',))
    rows=load(out/'comparison.json')['runs']
    check(rows[0]['wait']['fast']==0,'fill needs a reference')
    rows=rows[1:]
    drives=report(t)
    store(out/'drives.json',drives)
    stats={}
    for row,tag in zip(rows,tags[1:]):
        row['seconds']['game_cpu']=drives[tag]['process']['game']['cpu_sec']
    for k in ('mo_to_menu','mo_to_ready','mo_to_game','game_to_input','input_to_menu',
              'outside_dispatch','dispatch_elapsed','dispatch_cpu','main_thread_cpu','game_cpu'):
        a,b=([row['seconds'][k] for row in rows if row['wait']['fast']==f] for f in (0,1))
        stats[k]=dict(base=a,wait=b,mean_change=round(mean(b)-mean(a),6),
                      median_change=round(median(b)-median(a),6))
    store(out/'effect.json',stats)
    print(stats['mo_to_ready'],stats['main_thread_cpu'])


if __name__=='__main__':
    t=ROOT/'.local/waitTrial'
    tags=[p.name for p in sorted(t.glob('B?')) if (p/'result.json').exists()]
    compare(t,ROOT/'verification/wait',tags)
