"""Partition primary CPU samples by runtime operations visible before the first caller.

No private OS symbols, nearest-export guesses, or timing extrapolation. Use
only exact exported starts of x64 exception ranges. Label a sample once.
"""
from collections import Counter,defaultdict
from functools import lru_cache
from pathlib import Path
import argparse,os,sys,hashlib
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'startup'))
from stacks.critical import SYSTEM,frames,clock,delivery,load,check,store,validate_launch
from stacks.report import Functions

RUNTIME=SYSTEM|{'shlwapi.dll','win32u.dll'}
OPERATIONS=(
    ('threads',{'Thread32Next','Thread32First','CreateToolhelp32Snapshot'}),
    ('files',{'Nt'+s for s in ('CreateFile','QueryAttributesFile','QueryFullAttributesFile','OpenFile',
        'QueryInformationFile','ReadFile','QueryDirectoryFile','QueryDirectoryFileEx')}),
    ('close',{'NtClose'}),
    ('heap',{'RtlAllocateHeap','RtlReAllocateHeap','RtlFreeHeap','_malloc_base','malloc','free','realloc','_free_base'}),
    ('compare',{'strcmp','wcscmp','_stricmp','_stricmp_l','_strnicmp','_strnicmp_l',
                '_wcsicmp','_wcsnicmp','PathMatchSpecW','PathMatchSpecExW'}),
    ('wait',{'SleepEx','Sleep','WaitForSingleObjectEx','WaitForSingleObject','WaitForMultipleObjects',
             'NtWaitForSingleObject','NtWaitForMultipleObjects','NtDelayExecution'}),
    ('lock',{'RtlEnterCriticalSection','RtlAcquireSRWLockShared','RtlAcquireSRWLockExclusive',
             'RtlReleaseSRWLockExclusive','RtlReleaseSRWLockShared','RtlLeaveCriticalSection'}),
    ('copy',{'memcpy','memmove','wmemmove','wmemcpy'})
)
TAGS={k:label for label,names in OPERATIONS for k in names}
RANK={name:i for i,(name,_) in enumerate(OPERATIONS)}


def concept(exports):
    names={('Nt'+name[2:]) if name.startswith('Zw') else name for name in exports}
    return frozenset(TAGS[n] for n in names if n in TAGS)


class Resolver:
    def __init__(self):
        self.manifest={}
        self.tables={}

    @lru_cache(maxsize=50000)
    def match(self,module,offset):
        check(module in RUNTIME,'unsupported path')
        if module not in self.tables:
            image=Path(os.environ['SystemRoot'])/'System32'/module
            check(image.is_file() and not image.is_symlink(),'missing runtime')
            obj=Functions(image)
            obj.pe.parse_data_directories(directories=[0])
            names=defaultdict(set)
            for sym in obj.pe.DIRECTORY_ENTRY_EXPORT.symbols:
                if sym.name and not sym.forwarder and sym.address in obj.ranges:
                    names[sym.address].add(sym.name.decode('ascii','replace'))
            self.tables[module]=obj,{k:concept(v) for k,v in names.items()}
            self.manifest[module]=dict(sha256=hashlib.sha256(image.read_bytes()).hexdigest(),
                                       image_size=obj.pe.OPTIONAL_HEADER.SizeOfImage,
                                       mtime=image.stat().st_mtime)
        obj,table=self.tables[module]
        start=obj.resolve(offset)
        return table.get(start,())


def classify(stack,resolve):
    tags=set()
    caller='unresolved'
    for module,addr in stack:
        if module not in RUNTIME:
            caller=module
            break
        tags.update(resolve(module,addr))
    return (min(tags,key=RANK.get) if tags else 'unclassified'),caller


def partition(rows,resolve):
    phases=defaultdict(Counter)
    members=defaultdict(Counter)
    activities=defaultdict(Counter)
    for phase,stack in rows:
        check(stack,'empty stack')
        kind,caller=classify(stack,resolve)
        phases[phase][kind]+=1
        if phase!='launcher':
            members[kind][caller]+=1
        activities[phase,kind][caller]+=1
    return dict(counts={k:dict(v.most_common()) for k,v in phases.items()},
          game={k:dict(samples=v.total(),callers=dict(v.most_common(16))) for k,v in members.items()},
          by_phase={phase:{k:dict(v.most_common(6)) for (p,k),v in activities.items() if p==phase}
                    for phase in phases})


def analyze(path,crit,resolver):
    session=validate_launch(path)
    header=load(crit)
    times=load(path/'result.json')['timestamps']
    mo,begin,inp,menu=[clock(times[k]) for k in ('mo','game','input','menu')]
    dispatch=delivery(path)['rows'][0]['utc_ns']/1e9
    pid=session['game_pid']
    loader=load(path/'arrival.json')['tid']
    main=header['main']
    check(pid==header['pid'] and loader==header['loader'] and main!=loader,'wrong PIDs')
    first=next(t for t,tid,_ in frames(path,'game',pid,inp,dispatch) if tid==loader)
    check(mo<begin<inp<=first<dispatch<menu,'invalid order')
    def selected():
        for _,_,stack in frames(path,'launcher',session['mo_pid'],mo,begin):
            yield 'launcher',stack
        for t,tid,stack in frames(path,'game',pid,begin,menu):
            if tid!=(main if t<first else loader):continue
            yield ('pre' if t<inp else 'handoff' if t<first else 'data' if t<dispatch else 'listeners'),stack
    doc=partition(selected(),resolver.match)
    for k,phases in {'pre':['game_start','plugin_setup','before_d3d','graphics'],
                     'handoff':['input_setup'],'data':['data'],'listeners':['listeners'],'launcher':['launcher']}.items():
        check(sum(doc['counts'][k].values())==sum(header['sections'][x]['samples'] for x in phases),'wrong selection')
    doc['system_files_changed_since_capture']=[m for m,v in resolver.manifest.items() if v['mtime']>mo]
    return doc


if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('--run',nargs=3,action='append',required=True)
    p.add_argument('--out',type=Path,required=True)
    args=p.parse_args()
    db=Resolver()
    runs={}
    for label,folder,ref in args.run:
        check(label not in runs,'duplicate')
        doc=analyze(Path(folder),Path(ref),db)
        runs[label]=doc
        print(label,{k:v['samples'] for k,v in doc['game'].items()})
    store(args.out,dict(system=db.manifest,runs=runs))
