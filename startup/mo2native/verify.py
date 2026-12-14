"""Full-start MO2 application comparison on one unchanged profile."""
import argparse
from pathlib import Path
from statistics import mean,median
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from startup.moactivity.verify import (run as capture, verify as verify_common, check, load,
                                      read, sha, TAGS, STAGES, observation_dir)

from startup.mo2native.render import PIN,VFS,script

MODES = ('check','check') + ('try',)*6
VARIANTS = ('check','trial','stock','stock','trial','stock','stock','trial')
SERIES = tuple('stock' if mode=='stock' else 'candidate' for mode in VARIANTS)
PRIOR = ROOT/'.local/nativeFoldersTrial/B1/Modex.log'
AUDIT = ROOT/'verification/mo2native'
STOCK, BUILT = [load(AUDIT/'retained.json')[key] for key in ('stock_sha256','built_sha256')]


def validate_trace(mode, stats, pid):
    if mode=='stock':
        check(stats is None, 'native trial on stock launcher')
        return
    check(mode in ('trial','check') and stats and stats['mo_pid']==pid, 'unknown launch')
    check(stats['different']==stats['failed']==0 and stats['staged']>0 and
          stats['entries']==stats['staged']+stats['fallback'] and stats['clean']<=stats['staged'] and
          stats['compared']==(stats['staged'] if mode=='check' else 0),'invalid staged metadata')
    check(0<stats['batch_ms']<=stats['total_ms'],'invalid application clock')


def native(d):
    i = TAGS.index(d.name)
    source = d.parent/'native'
    status = load(source/f'{d.name}-done.json')
    expected = BUILT if VARIANTS[i]!='stock' else STOCK
    check(status['tag']==d.name and status['next']==status['done']['sha']==expected,'wrong MO2 build')
    trace = observation_dir(d.parent,d.name)/'launch-native.json'
    record = load(trace) if trace.exists() else None
    pid = load(d/'session.json')['mo_pid']
    validate_trace(VARIANTS[i],record,pid)
    log = read(d/'mo_interface.log')
    revision = '9c130cb-m1' if VARIANTS[i]!='stock' else '9c130cbf'
    check('version 2.5.2 revision '+revision in log, 'wrong MO2 revision')
    manifest=trace.parent/'folder-native.json'
    code=load(manifest) if manifest.exists() else None
    if record:
        check(code and code['mo_pid']==pid and code['code']==0 and
              code['count']==record['entries'] and code['ms']>0 and code['wait_ms']>=0,
              'native folder scan was not delivered')
    else:
        check(code is None,'unexpected explicit folder scan')
    return dict(mode=VARIANTS[i],record=record,folders=code)


def run(d):
    extra = native(d)
    launcher=BUILT if extra['mode']!='stock' else STOCK
    row=capture(d, modes=MODES, reference=PRIOR, age=0, launcher=(STOCK,launcher),
                pin=PIN,render=script,catalog_series=SERIES)
    row['native']=extra
    return row


def same_inputs(row, rows):
    idx=TAGS.index(row['label'])
    parts=row['checks']['parts']
    check(len(rows)==8 and parts==rows[SERIES.index(SERIES[idx])]['checks']['parts'],
          'inputs changed within series')
    first=rows[0]['checks']['parts']
    expected=set() if SERIES[idx]==SERIES[0] else {'files'}
    check(first.keys()==parts.keys() and {k for k in first if first[k]!=parts[k]}==expected,
          'unexpected difference between series')


def compare(rows):
    check([r['label'] for r in rows]==list(TAGS[2:]) and
          [r['native']['mode'] for r in rows]==list(VARIANTS[2:]) and
          all(r['roots']['method']=='try' for r in rows),'incomplete crossover')
    check([r['checks']['phase'] for r in rows]==['CACHE','CACHE','LOAD','LOAD','LOAD','LOAD'],
          'incomplete independent generations')
    rows=rows[2:]
    def measure(fn):
        left=[];right=[]
        for i in range(0,4,2):
            old,new=sorted(rows[i:i+2],key=lambda r:r['native']['mode'])
            left.append(fn(old));right.append(fn(new))
        changes=[round(y-x,6) for x,y in zip(left,right)]
        return dict(stock=left,trial=right,paired_delta=changes,stock_mean=round(mean(left),6),
                    trial_mean=round(mean(right),6),delta=round(mean(changes),6),
                    median_delta=round(median(changes),6))
    data={key:measure(lambda r:r[group][key]) for group,keys in (
        ('intervals',(*STAGES,'ready')), ('seconds',('mo_before_root','root_build','mappings_to_game')),
        ('roots',('first',))) for key in keys}
    data['game_ready']=measure(lambda r:round(r['intervals']['ready']-r['intervals']['launcher'],6))
    return data


def restored(trial):
    initial=load(trial/'native/initial.json')
    final=load(trial/'native/restore-done.json')
    check(initial['original']==final['done'] and final['next']==STOCK and
          initial['trial']==BUILT,'wrong launcher after restoration')
    check(sha(trial/'native/original.exe').upper()==STOCK and
          sha(trial/'native/candidate.exe').upper()==BUILT, 'backup')
    base=STOCK
    for tag in (*TAGS,'restore'):
        d=load(trial/'native'/f'{tag}-done.json')
        check(d['prior']==base,'transition')
        if d['next']!=base:
            check(sha(trial/'native'/f'{tag}-prior.exe').upper()==base,'missing prior file')
        base=d['next']


if __name__=='__main__':
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('dir',type=Path)
    cli.add_argument('--out',type=Path)
    cli.add_argument('--trace',action='store_true')
    args=cli.parse_args()
    if args.out:
        restored(args.dir)
        verify_common(args.dir,args.out,reader=run,compare=compare,pin=PIN,vfs=VFS,compare_inputs=same_inputs)
    elif args.trace:
        print(native(args.dir))
    else:
        rec=run(args.dir)
        print(rec['native'])
        print(rec['intervals'])
