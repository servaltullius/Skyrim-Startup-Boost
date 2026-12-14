"""Require upstream-equivalent mesh counters and exclusions before timing a trial."""
from pathlib import Path
import re
import hashlib
from statistics import mean
import sys
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'startup'))
from combo.compare import load,read,check
from catalog.verify_integrated import inspect as integrated
from schedule.verify_placement import activity as worker
from ties.verify import analyze
from records.verify import fields,store


def output(log):
    def row(expr):
        matches=re.findall(expr,log)
        check(len(matches)==1,'single line '+expr[:25])
        return [int(n) for n in re.findall(r'\d+',matches[0])]
    errors=sorted(re.findall(r'(?m)\[(?:error|critical)\] \[\d+\] ([^\r\n]+)',log))
    return dict(
        errors=len(errors),details=hashlib.sha256('\n'.join(errors).encode()).hexdigest(),
        stock=row(r'Offline output: \d+ record models .+?left out of the file map'),
        uses=row(r'Found \d+ record model uses of \d+ meshes'),
        planned=row(r'Planned \d+ mesh families with \d+ variant paths .+?record types\)'),
        registered=row(r'Registered \d+ mesh streams .+?weighted pairs have one\)'),
        models=row(r'Pointed \d+ record models at variant paths .+?no streams\)'),
        lights=row(r'Wrote \d+ Light Placer entries for the variant paths'),
        configs=row(r'\(\d+ configs read\)'),
        faces=row(r'Registered \d+ facegen streams of \d+ NPC forms'))


def validate(x,mode,n,pid,tid):
    check(x['pid']==pid and x['tid']==tid,'wrong process or loader')
    check((x['audit'],x['fast'])==(int(mode==1),int(mode==2)),'marker not consumed')
    check(x['items']==n and n>0 and x['mismatch']==0,'unverified batch')
    check(x['checked']==(n if mode==1 else (n+96)//97 if mode==2 else 0),'validation count')
    check(1<=x['workers']<=6 if mode else x['workers']==0,'worker count')
    check(x['reused']+x['native']<=n and x['signature']>0,'invalid coverage')
    check(x['reused']>0 and x['native']==0 if mode==2 else x['native']>0 and x['reused']==0,
          'no fast path or unexpected reuse')
    return x


def match_audit(fast,other):
    check(other['audit']==1 and not other['fast'] and other['checked']==other['items']
          and not other['mismatch'] and not other['reused'],'reference must be fully audited')
    check(other['items']==fast['items'] and other['signature']==fast['signature']
          and other['native']==fast['native']+fast['reused'],'ordered decisions differed')


def actual(path):
    base=load(path.parent/'before.json')
    if (path.parent/('compiler-'+path.name)).exists():
        from compiler.verify import run_proof
        base['plugins'].update(run_proof(path)['modules'])
    return base


def trial(path,mode,*,reference=None):
    data=read(path/'PGLite.log')
    old=output(read(ROOT/'.local/startupCpuTrial/B1/PGLite.log'))
    result=output(data)
    check(old==result,'changed output or errors')
    m=load(path/'session.json')
    r=validate(fields(data,'PatternBatch1'),mode,result['uses'][-1],m['game_pid'],load(path/'arrival.json')['tid'])
    if reference is not None:
        check(reference.name=='B1' and mode==2,'unsupported external reference')
        before=actual(path)
        audit=actual(reference)
        check(before['control']==audit['control'] and before['plugins']==audit['plugins'] and
              {k:v['sha'] for k,v in before['B'].items()}=={k:v['sha'] for k,v in audit['B'].items()},
              'different reference inputs or binaries')
        match_audit(r,trial(reference,1)['raw'])
    elif path.name!='B1':
        match_audit(r,fields(read(path.parent/'B1/PGLite.log'),'PatternBatch1'))
    total,plan=re.search(r'Data-load work done in (\d+) ms: .+? plan (\d+) ms',data).groups()
    return dict(raw=r,fast=int(mode==2),plan=int(plan),total=int(total),output=result)


def inspect(path,row):
    integrated(path,row)
    row['placement']=worker(path)
    check(row['placement']['fast']==1,'worker changed')
    mode=1 if path.name=='B1' else 2 if path.name in ('B3','B4','B7') else 0
    check(row['catalog']['mode']==(1 if mode==1 else 2),'baseline')
    x=trial(path,mode)
    row['pattern']=x
    row['seconds'].update(pg_plan=x['plan']/1e3,pg_total=x['total']/1e3,
                          pg_validation=x['raw']['compare_us']/1e6,pg_batch=x['raw']['batch_us']/1e6)


def summary(t,out):
    out.mkdir(parents=True,exist_ok=True)
    tags=[d.name for d in sorted(t.glob('B?')) if (d/'result.json').exists()]
    check(tags and len(tags)%2,'unpaired launches')
    analyze(t,out,tags,'pattern',inspect,('SkyrimStartupWait.dll','SkyrimStartupBulk.dll','SkyrimStartupPlacement.dll'))
    obj=load(out/'comparison.json')
    check('PGLite.dll' in obj['plugins'],'overlay missing')
    runs=obj['runs']
    if len(runs)<3:return
    effects={}
    for k in ('mo_to_ready','mo_to_game','game_to_input','input_to_menu','data_to_menu',
              'dispatch_elapsed','pg_plan','pg_total','pg_validation','pg_batch'):
        a,b=([round(r['seconds'][k],6) for r in runs[1:] if r['pattern']['fast']==flag] for flag in (0,1))
        effects[k]=dict(base=a,parallel=b,mean_change=round(mean(b)-mean(a),6))
    store(out/'effect.json',effects)
    print(effects['mo_to_ready'],effects['pg_plan'],effects['pg_total'])


if __name__=='__main__':
    if len(sys.argv)==3:print(trial(Path(sys.argv[1]),int(sys.argv[2])))
    else:summary(ROOT/'.local/patternTrial',ROOT/'verification/patterns')
