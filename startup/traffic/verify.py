"""Match captured calls to their launch, check late projects and summarize intervals."""
from pathlib import Path
from collections import defaultdict
import re,sys

root=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(root/"startup"))
from traffic.analyze import parse
from rules.verify import queries
from ties.verify import analyze
from records.verify import fields,store
from combo.compare import load,read,check


def traffic(folder,row,output):
    data=read(folder/'SkyrimStartupTraffic.log')
    observation=load(folder/'arrival.json')
    doc=parse(data,observation['pid'])
    check(doc['loader']==observation['tid'],'loader mismatch')
    busy=defaultdict(set)
    for line in data.splitlines():
        if not line.startswith('F '):continue
        _,phase,t,ep,op,n,dt,high=line.split()
        if int(dt)>100000 and int(t) not in (doc['main'],doc['loader']):
            busy[int(ep)].add(int(t))
    doc['busy_by_slot']={i:len(x) for i,x in sorted(busy.items())}
    store(output/(folder.name+'.json'),doc)
    row['traffic']=dict(count=doc['operations'],max_active=max(map(len,busy.values())),phases=doc['boundary_s'],
                 total_s={k:v['total_s'] for k,v in doc['roles'].items()})
    print(folder.name,row['traffic'])


def scoped(path,row):
    log=read(path/'OpenAnimationReplacer.log')
    matches=re.findall(r'\] OARB1 (true|false) (\S+) (.+)',log)
    check(matches and [name for flag,name,rest in matches if flag=='true']==['DefaultMale','DefaultFemale'],'unexpected batching scope')
    late=[s for flag,name,s in matches if flag=='false']
    check(all(s.split()[-3:]==['0','0','0'] for s in late),'late batching')
    check(bool(late)==('save' in row),'late projects or missing world')
    check('additional' not in row['ties'],'late tie telemetry')
    row['late_projects']=len(late)
    queries(path,row)
    check(row['queries']['fast']==1,'expected startup accelerated')


def trial():
    out=root/'verification/traffic'
    def inspect(folder,row):
        scoped(folder,row)
        traffic(folder,row,out)
    analyze(root/'.local/flowTrial',out,('B1','B2'),'queries',inspect,('SkyrimStartupTraffic.dll',))


if __name__=='__main__':
    trial()
