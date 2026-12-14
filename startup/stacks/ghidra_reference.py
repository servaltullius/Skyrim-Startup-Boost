"""Inspect a local copy of an existing analysis. Export no disassembly or game data."""
from pathlib import Path
from contextlib import contextmanager
from collections import Counter
import hashlib,json,sys


def checksum(path):
    with path.open('rb') as f:
        return hashlib.file_digest(f,'sha256').hexdigest().upper()


@contextmanager
def program(install):
    import pyghidra
    root=Path(__file__).resolve().parents[2]
    report=json.loads((root/'verification/ghidraConnection/connection.json').read_bytes())
    source=Path.home()/'GhidraProjects'
    work=root/'build/Ghidra1170/reference'
    if work.is_symlink() or work.resolve()!=work or work.resolve()==source.resolve():
        raise ValueError('work path')
    title='SkyrimSE_1.6.1170'
    reference=source/'bin/1.6.1170/SkyrimSE.exe'
    if checksum(reference).lower()!=report['reference']:raise ValueError('reference file changed')
    manifest=json.loads((work/'inputs.json').read_bytes())
    for rel,pin in manifest.items():
        if not (work/rel).resolve().is_relative_to(work) or not (source/rel).resolve().is_relative_to(source):
            raise ValueError('unexpected names')
        if checksum(source/rel)!=pin:
            raise ValueError('source has changed')
        if rel.endswith('.gbf') and checksum(work/rel)!=pin:
            raise ValueError('project database mismatch')
    pyghidra.start(install_dir=install)
    project=pyghidra.open_project(str(work),title,create=False)
    try:
        p,consumer=pyghidra.consume_program(project,'/SkyrimSE.exe')
        try:
            if str(p.getExecutableSHA256()).lower()!=report['reference'] or str(p.getImageBase())!=report['details']['image_base']:
                raise ValueError('imported program mismatch')
            if p.isChanged():raise ValueError('unexpected edits')
            yield p,root
            if p.isChanged():raise ValueError('modified database')
        finally:
            p.release(consumer)
    finally:
        project.close()
    for rel,pin in manifest.items():
        if checksum(source/rel)!=pin:raise ValueError('original changed')


def inspect(p,locations):
    from ghidra.util.task import TaskMonitor
    space=p.getAddressFactory().getDefaultAddressSpace()
    manager=p.getFunctionManager()
    monitor=TaskMonitor.DUMMY
    found={}
    lookup={int(loc[0],16):int(key) for key,loc in locations.items()}
    for key,(start,end) in locations.items():
        begin,limit=int(start,16),int(end,16)
        f=manager.getFunctionAt(space.getAddress(begin))
        row=dict(span=limit-begin,entry=f is not None)
        found[key]=row
        if not f:continue
        count=Counter()
        body=f.getBody()
        for i in p.getListing().getInstructions(body,True):
            pos=i.getAddress().getOffset()
            if not begin<=pos<limit:continue
            count['inside']+=1
            flow=i.getFlowType()
            if flow.isCall():count['calls']+=1
            if flow.isJump() and flow.isConditional():count['branches']+=1
        callees={q.getEntryPoint().getOffset() for q in f.getCalledFunctions(monitor)}
        row.update(body=body.getNumAddresses(),pieces=body.getNumAddressRanges(),
                   inside=count['inside'],calls=count['calls'],branches=count['branches'],
                   others=len(callees-set(lookup)),known=sorted(lookup[k] for k in callees & set(lookup)))
    return dict(entries=found,total=manager.getFunctionCount())


if __name__=='__main__':
    with program(Path(sys.argv[1])) as (p,root):
        result=inspect(p,json.loads((root/'build/Ghidra1170/entries.json').read_bytes()))
    file=root/'verification/ghidraConnection/reference.json'
    with file.open('x',encoding='utf8') as f:json.dump(result,f,indent=1)
    print('Confirmed',sum(r.get('inside',0)>1 for r in result['entries'].values()),'analysis entries')
