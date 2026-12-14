"""Cross-check the interval between input initialization and creation of the data loader."""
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
from schedule.verify_placement import activity as placement
from schedule.verify_early import activity as early


def validate(x,p):
    check(x['pid']==p['pid'] and x['main']==p['main'],'wrong launch')
    check(x['phase']==2 and x['err']==0,'did not end before worker creation')
    check(x['before']==x['restored']==p['before']==p['restored'] and x['before'].bit_count()>=4,'failed restoration')
    check(x['fast'] in (0,1) and 0<=x['choice']<64 and x['target']==(1<<x['choice']) and
          x['target']&x['before'] and x['applied']==(x['target'] if x['fast'] else x['before']),'wrong placement')
    for name in ('cpu','last'):
        check(0<=x[name]<64 and (1<<x[name])&x['applied'],'invalid CPU')
    check(x['cycles']>0 and x['us']>0,'empty interval')
    return x


def activity(path):
    current=placement(path)
    check(current['fast']==1 and early(path)['fast']==1,'core selection disabled')
    return validate(fields(read(path/'SkyrimStartupPlacement.log'),'Handoff1'),current['main'])


def inspect(path,row):
    integrated(path,row)
    check(row['catalog']['mode']==(1 if path.name=='B1' else 2),'catalog mode')
    row['early']=early(path)
    row['placement']=p=placement(path)
    row['handoff']=x=activity(path)
    check(x['fast']==(path.name in ('B3','B4','B7')),'wrong trial switch')
    row['seconds'].update(transition=x['us']/1e6,worker=p['worker']['life']/1e6,
                          first=row['early']['us']/1e6,primary=p['main']['us']/1e6)


def verify(t,out):
    out.mkdir(exist_ok=True,parents=True)
    tags=[p.name for p in sorted(t.glob('B?')) if (p/'result.json').exists()]
    check(len(tags)>=1 and len(tags)%2,'unpaired trials')
    analyze(t,out,tags,'handoff',inspect,('SkyrimStartupWait.dll','SkyrimStartupBulk.dll',
                                         'SkyrimStartupPlacement.dll','ActiveStartup.dll'))
    runs=load(out/'comparison.json')['runs']
    store(out/'drives.json',report(t))
    if len(runs)<3:return
    pairs={}
    for k in ('mo_to_ready','mo_to_menu','mo_to_game','game_to_input','input_to_data',
              'data_to_menu','input_to_menu','first','primary','transition','worker'):
        a,b=([round(r['seconds'][k],6) for r in runs[1:] if r['handoff']['fast']==flag] for flag in (0,1))
        pairs[k]=dict(base=a,handoff=b,mean_change=round(mean(b)-mean(a),6))
    store(out/'effect.json',pairs)
    print(pairs['mo_to_ready'],pairs['transition'],pairs['input_to_data'])


if __name__=='__main__':
    if len(sys.argv)==2:print(activity(Path(sys.argv[1])))
    else:verify(ROOT/'.local/handoffTrial',ROOT/'verification/handoff')
