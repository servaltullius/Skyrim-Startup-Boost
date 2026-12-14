"""Read-only audit of the process-specific USVFS experiment."""
from pathlib import Path
import re,sys

root=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(root/'startup'))
from traffic.verify import scoped
from census.verify import summarize
from ties.verify import analyze
from combo.compare import load,read,check


def mode(text,pid):
    rows=[(int(p),int(value)) for p,value in re.findall(r"\bSTARTUPLOCAL1 (\d+) (\d+)",text)]
    check(rows and all(v==0 for p,v in rows if p!=pid),'wrong process selected')
    current=[v for p,v in rows if p==pid]
    check(len(current)==1 and current[0] in (0,1),'no distinct game selection')
    return current[0]


def inspect_route(path):
    meta=load(path/'session.json')
    fast=mode(read(path/'usvfs.log'),meta['game_pid'])
    print(path.name,'local',fast)
    return dict(fast=fast)


def trial(name='localGateTrial',directory='gate',tags=('B1','B2','B3','B4')):
    out=root/'verification'/directory
    def inspect(d,row):
        scoped(d,row)
        row['route']=inspect_route(d)
        row['census']=summarize(d,out,2)
    analyze(root/'.local'/name,out,tags,'route',inspect,('SkyrimStartupCensus.dll',))


if __name__=='__main__':trial()
