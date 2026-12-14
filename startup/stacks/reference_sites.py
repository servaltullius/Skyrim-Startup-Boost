"""Extract return sites from the local reference for CPU sample matching only."""
from pathlib import Path
import sys,json
from ghidra_reference import program


def collect(p,entries):
    space=p.getAddressFactory().getDefaultAddressSpace()
    base=p.getImageBase().getOffset()
    manager=p.getFunctionManager()
    groups={}
    for key,(begin,end) in entries.items():
        lo,hi=int(begin,16),int(end,16)
        f=manager.getFunctionAt(space.getAddress(lo))
        if not f:continue
        indices={}
        for instruction in p.getListing().getInstructions(f.getBody(),True):
            loc=instruction.getAddress().getOffset()
            if not lo<=loc<hi or not instruction.getFlowType().isCall():continue
            following=instruction.getFallThrough()
            if following is None:continue
            resume=following.getOffset()
            if not loc<resume<hi:continue
            targets=[x.getOffset() for x in instruction.getFlows() if x.getAddressSpace()==space]
            if str(resume-base) in indices:raise ValueError('ambiguous return')
            indices[str(resume-base)]=targets[0]-base if len(targets)==1 else None
        groups[key]=indices
    return groups


if __name__=='__main__':
    with program(Path(sys.argv[1])) as (p,root):
        target=root/'build/Ghidra1170'
        entries=json.loads((target/'entries.json').read_bytes())
        data=collect(p,entries)
        result=dict(image=str(p.getExecutableSHA256()).lower(),entries=entries,groups=data)
    with (target/'reference-sites.json').open('x',encoding='utf8') as stream:
        json.dump(result,stream)
    print('reference groups',len(data),'return sites',sum(len(k) for k in data.values()))
