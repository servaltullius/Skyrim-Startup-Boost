"""Interleaved comparison of gated startup improvements with the v60 baseline."""
from pathlib import Path
from statistics import mean,median
import argparse
import hashlib
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT/'startup'),str(ROOT/'startup/trace'),str(ROOT)]
from combo.compare import load,read,check
from combo.disk_report import report
from records.verify import store
from ties.verify import analyze
from walkcache.verify_mapper import inspect as mapper
from schedule.verify_early import activity as early
from patterns.verify import trial as patterns
from inflate.verify import activity as blocks,hint
from verify_ini import activity as settings


def measures(rows):
    check([v['joint']['fast'] for v in rows]==[0,1,1,0,0,1],'order')
    effects={}
    for k in ('mo_to_ready','mo_to_menu','mo_to_game','game_to_input','postpost_to_input',
              'input_to_data','data_to_menu','input_to_menu','dispatch_elapsed','dispatch_cpu',
              'mapping','early_init','ini_data','ini_profile','pg_plan','pg_total','inflate_build'):
        a,b=([round(r['seconds'][k],6) for r in rows if r['joint']['fast']==flag] for flag in (0,1))
        effects[k]=dict(base=a,joint=b,pairs=[round(y-x,6) for x,y in zip(a,b)],
            base_mean=round(mean(a),6),joint_mean=round(mean(b),6),
            base_median=median(a),joint_median=median(b),mean_change=round(mean(b)-mean(a),6))
    return effects


def collect(path,row,with_blocks):
    mapper(path,row)
    j=int(path.name[1:])
    fast=int(j in (4,5,8))
    mode=1 if j==1 else 2*fast
    h=early(path)
    p=patterns(path,mode)
    s=settings(path,mode)
    check(h['fast']==fast==p['fast']==s['fast']==row['mapper']['fast'],'mixed activation')
    check(row['ini']['signature']==s['signature'] and row['ini']['skipped']==s['skipped'],'ini report')
    row.update(joint=dict(fast=fast),early=h,patterns=p,training=s)
    if with_blocks:
        x=blocks(path,j if j<=2 else 3*fast)
        check(x['fast']==fast,'deflate mode')
        row['blocks']=x
    row['seconds'].update(mapping=row['mapper']['check_seconds'],early_init=h['us']/1e6,
                          ini_data=s['data_us']/1e6,ini_profile=s['global_us']/1e6,
                          pg_plan=p['plan']/1e3,pg_total=p['total']/1e3,
                          inflate_build=x['work']['us']/1e6 if with_blocks else 0.0)


def verify(t,out,with_blocks):
    tags=['B'+str(i+1) for i in range(8)]
    out.mkdir(exist_ok=True,parents=True)
    modules=['SkyrimStartupWait.dll','SkyrimStartupBulk.dll','SkyrimStartupPlacement.dll','ActiveStartup.dll']
    if with_blocks:
        modules.append('SkyrimStartupBlocks.dll')
        buf=hint(read(t/'B1'/'SkyrimStartupBlocks.log'))
        check(buf==(t/'filter.bin').read_bytes()==(t/'held'/'SkyrimStartupBlocks.hint').read_bytes(),'filter')
        store(out/'trailers.json',load(t/'trailers.json'))
    analyze(t,out,tags,'joint',lambda d,r:collect(d,r,with_blocks),modules,
            expected_modes=[0,0,0,1,1,0,0,1])
    obj=load(out/'comparison.json')
    runs=obj['runs']
    obj.pop('warm')
    m=load(t/'mapper.json')
    check(m['script']==hashlib.sha256((t/'held/StartupCatalog.py').read_bytes()).hexdigest(),'mapper digest')
    check('PGLite.dll' in obj['plugins'] and 'SkyrimLoadTrace.dll' in obj['plugins'],'overlay')
    obj.update(mapper=m,preparation=tags[:2],blocks=with_blocks)
    check(runs[-1]['save']['frames']>200 and runs[-1]['navigation']['indices']==[0,1,0],'save and selection')
    for row in runs[1:]:
        if row['joint']['fast']:
            check(row['training']['metrics']['used']==runs[0]['training']['metrics']['checked'],'different prediction count')
            if with_blocks:
                w=runs[1]['blocks']
                for k in ('candidates','unique','duplicate','files','bytes','in','out','bad','slabs'):
                    check(row['blocks']['work'][k]==w['work'][k],'different compressed index')
                for k in ('candidates','miss','bytes'):
                    check(row['blocks']['read'][k]==w['read'][k],'different decompression coverage')
    effects=measures(runs[2:])
    store(out/'comparison.json',obj)
    store(out/'drives.json',report(t))
    store(out/'effect.json',effects)
    for key in ('mo_to_ready','mo_to_game','game_to_input','input_to_data','data_to_menu'):
        print(key,effects[key])


if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('trial',type=Path)
    p.add_argument('output',type=Path)
    p.add_argument('--blocks',action='store_true')
    args=p.parse_args()
    verify(args.trial,args.output,args.blocks)
