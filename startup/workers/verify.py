"""Compare the bounded workers against the original futures on the same OAR DLL."""
from pathlib import Path
import re,sys
root=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(root/'startup'))
from traffic.verify import scoped,traffic
from ties.verify import analyze
from records.verify import fields
from combo.compare import check,read


def inspect_jobs(log):
    group=fields(log,"OARW1")
    n=group['futures']
    legacy=group['legacy']
    check(n>0 and legacy>=0,'no futures')
    enabled=bool(group['parents'])
    if enabled:
        check(group['leaves']>0 and group['rootJobs']==n and group['leafJobs']>0,'invalid scheduling')
    else:
        check(all(group[k]==0 for k in ('leaves','rootJobs','leafJobs')),'unexpected worker')
    added=re.findall(r'  Adding mods: (\d+)ms',log)
    check(len(added)==1,'no adding duration')
    return dict(fast=int(enabled),add_ms=int(added[0]),**group)


def run():
    out=root/'verification/workers'
    ref=None
    def inspect(folder,row):
        nonlocal ref
        scoped(folder,row)
        traffic(folder,row,out)
        data=inspect_jobs(read(folder/'OpenAnimationReplacer.log'))
        if not ref: ref=data
        check(all(ref[k]==data[k] for k in ('futures','legacy')),'wrong number of tasks')
        print(folder.name,data)
        row['workers']=data
    analyze(root/'.local/workerTrial',out,('B1','B2','B3','B4'),'workers',inspect,('SkyrimStartupTraffic.dll',))


if __name__=='__main__':
    run()
