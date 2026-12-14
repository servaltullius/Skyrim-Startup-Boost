"""Validate measured launches once the test overlays are removed."""
import sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'startup'))
from combo.compare import check,load
from combo.disk_report import report
from records.verify import store
from catalog.verify_integrated import inspect as integrated
from schedule.verify import activity
from stacks.early import analyze as phases
from stacks.routing import read_run
from ties.verify import analyze


def inspect(path,row):
    integrated(path,row)
    row['scheduler']=activity(path)
    check(row['scheduler']['fast']==0 and row['catalog']['mode']==(1 if path.name=='B1' else 2),
          'changed timing conditions')


def verify(t,out):
    out.mkdir(parents=True,exist_ok=True)
    tags=[p.name for p in sorted(t.glob('B?')) if (p/'result.json').exists()]
    check('B1' in tags and len(tags)>=2,'no measured trials')
    analyze(t,out,tags,'scheduler',inspect,('SkyrimStartupWait.dll','SkyrimStartupBulk.dll','SkyrimStartupSchedule.dll'),
            expected_modes=[0]*len(tags))
    store(out/'drives.json',report(t))
    results={}
    allocation={}
    for tag in tags[1:]:
        path=t/tag
        if not (path/'cpu-summary.json').is_file():continue
        r=phases(path)
        check(all(r[k]['samples']==v['samples'] for k,v in load(path/'cpu-summary.json').items()),
              'CPU summary no longer agrees')
        results[tag]=r
        if (path/'percpu.json').exists():
            allocation[tag]=read_run(path)
    check(results,'no usable profiles')
    store(out/'samples.json',results)
    store(out/'routing.json',allocation)
    print('validated',list(results))


if __name__=='__main__':
    verify(ROOT/'.local/startupCpuTrial',ROOT/'verification/launcher')
