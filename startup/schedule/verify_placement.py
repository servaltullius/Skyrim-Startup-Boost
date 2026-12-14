"""Validate CPU affinity and its restoration separately from the priority test."""
from pathlib import Path
from statistics import mean
import sys
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'startup'))
from combo.compare import load,read,check
from combo.disk_report import report
from ties.verify import analyze
from records.verify import fields,store
from catalog.verify_integrated import inspect as integrated


def validate(start,end,p,owner,loader,pid):
    check(owner!=loader and start['main']==end['main']==p['main']==owner and
          start['pid']==end['pid']==p['pid']==pid and end['tid']==p['tid']==loader,'identity')
    check(start['armed']==end['armed']==start['ranked']==end['rank']==1 and
          end['started']==end['timing']==end['done']==1 and not (end['error'] or p['err'] or p['workererr']),
          'scheduling failed')
    check(start['fast']==end['fast']==p['fast'] and p['fast'] in (0,1),'mode')
    check(end['before']==end['after']==15,'priority changed')
    check(0<=p['first']<64 and 0<=p['second']<64 and p['second']==end['choice'],'invalid selection')
    check(p['before']==p['restored']==p['workerbefore'] and p['before'].bit_count()>=4,'not restored')
    check(p['chosen']==1<<p['first'] and p['workertarget']==1<<p['second'] and
          p['chosen'] & p['before'] and p['workertarget'] & p['before'],'invalid masks')
    check(p['during']==p['chosen' if p['fast'] else 'before'] and
          p['duringworker']==p['loadermask']==p['workertarget' if p['fast'] else 'workerbefore'],
          'affinity at startup or dispatch')
    for sample,bits in [('cpu','during'),('last','during'),('loadercpu','loadermask')]:
        check(0<=p[sample]<64 and p[bits] & (1<<p[sample]),'different CPU '+sample)
    check(p['us']>0 and p['cycles']>0 and end['cycles']>0 and
          0<end['user']+end['kernel']<=end['life']+150000 and end['life']<=end['wall']+150000,'timing')
    return dict(fast=p['fast'],main=p,worker=end)


def activity(path):
    msg=read(path/'SkyrimStartupPlacement.log')
    main=fields(read(path/'SkyrimStartupWait.log'),'InitWait1')['tid']
    return validate(fields(msg,'Schedule0'),fields(msg,'Schedule1'),fields(msg,'Placement1'),
                    main,load(path/'arrival.json')['tid'],load(path/'session.json')['game_pid'])


def inspect(path,row):
    integrated(path,row)
    x=activity(path)
    check(row['catalog']['mode']==(1 if path.name=='B1' else 2),'catalog')
    check(x['fast']==(path.name in ('B3','B4','B7')),'placement mode')
    row['placement']=x
    m,w=x['main'],x['worker']
    row['seconds'].update(primary=m['us']/1e6,worker_life=w['life']/1e6,
        worker_cpu=(w['kernel']+w['user'])/1e6,worker_user=w['user']/1e6,
        worker_kernel=w['kernel']/1e6,worker_off_cpu=(w['life']-w['kernel']-w['user'])/1e6)


def verify(t,out):
    out.mkdir(exist_ok=True,parents=True)
    tags=[p.name for p in sorted(t.glob('B?')) if (p/'result.json').exists()]
    check(len(tags)>=1 and len(tags)%2,'unpaired trials')
    analyze(t,out,tags,'placement',inspect,('SkyrimStartupWait.dll','SkyrimStartupBulk.dll','SkyrimStartupPlacement.dll'))
    runs=load(out/'comparison.json')['runs']
    store(out/'drives.json',report(t))
    if len(runs)<3:return
    pairs={}
    for k in ('mo_to_ready','mo_to_menu','mo_to_game','game_to_input','postpost_to_input',
              'input_to_data','data_to_menu','input_to_menu','dispatch_elapsed','dispatch_cpu','primary',
              'worker_life','worker_cpu','worker_kernel','worker_user','worker_off_cpu'):
        a,b=([round(r['seconds'][k],6) for r in runs[1:] if r['placement']['fast']==flag] for flag in (0,1))
        pairs[k]=dict(base=a,placed=b,mean_change=round(mean(b)-mean(a),6))
    store(out/'effect.json',pairs)
    print(pairs['mo_to_ready'],pairs['primary'],pairs['worker_life'])


if __name__=='__main__':
    if len(sys.argv)==2:
        x=activity(Path(sys.argv[1]))
        print(x['main'])
    else:
        verify(ROOT/'.local/placementTrial',ROOT/'verification/placement')
