"""Resolve only locally built profiler modules and only when the measured digests match."""
from collections import Counter,defaultdict
from pathlib import Path
import sys,os,subprocess,re

ROOT=Path(__file__).resolve().parents[2]
LOCAL=ROOT/'.local'
sys.path.insert(0,str(ROOT/'startup'))
from stacks.critical import frames,clock,check,load,store
from stacks.report import Functions,checksum
from combo.full import delivery
from stacks.early import validate_launch

IMAGES={'usvfs_x64.dll':LOCAL/'scratch73/lib',
        'FasterSaveAndStartupLoading.dll':LOCAL/'audit8/b-fa',
        'PGLite.dll':LOCAL/'bpg59/bin','Modex.dll':LOCAL/'study22/cmake-out'}
PRIMARY={'skyrimse.exe','usvfs_x64.dll'}


def short_name(label):
    # No host paths or source file content in the report.
    name=label.split('(')[0].strip()
    if not name:return 'unresolved'
    name=re.sub(r'<.*>','<>',name)
    return name.split()[-1][-105:]


def symbols(image,offsets,*,formatter=short_name):
    addresses=sorted(offsets)
    if not addresses:return {}
    tool=Path(os.environ['ProgramFiles'])/'LLVM/bin/llvm-symbolizer.exe'
    cmd=[str(tool),'--relative-address','--no-inlines','--functions=short','--obj='+str(image.resolve())]
    raw=''.join(f'{a:#x}\n' for a in addresses).encode('ascii')
    out=subprocess.run(cmd,input=raw,stdout=subprocess.PIPE,check=True)
    parts=out.stdout.decode('utf8','replace').replace('\r','').strip().split('\n\n')
    check(len(parts)==len(addresses),'unexpected symbolizer output')
    ret={}
    for addr,block in zip(addresses,parts):
        lines=block.splitlines()
        val=formatter(lines[0])
        where=lines[-1].replace('\\','/').rsplit('/',1)[-1][:80]
        ret[addr]=(val,where)
    return ret


def winners(counts,top=20):
    return dict(counts.most_common(top))


def observed(path,summary,targets):
    s=validate_launch(path)
    check(summary['pid']==s['game_pid'],'wrong analysis')
    ts=load(path/'result.json')['timestamps']
    t0,t1,t2,t3=(clock(ts[k]) for k in ('mo','game','input','menu'))
    events=delivery(path)['rows']
    first=events[0]['utc_ns']/1e9
    for code,pid in [('launcher',s['mo_pid']),('game',s['game_pid'])]:
        for t,tid,stack in frames(path,code,pid,t0 if code=='launcher' else t1,t1 if code=='launcher' else t3):
            if code=='launcher':phase='launcher'
            elif tid==summary['main']:phase='early' if t<t2 else 'setup'
            elif tid==summary['loader']:phase='loading' if t<first else 'listeners'
            else:continue
            if phase=='setup' and t>=t2+summary['times']['input_setup']:continue
            if phase in ('loading','listeners') and t<t2:continue
            leaf=stack[0][0]
            seen=set()
            for i,(m,address) in enumerate(stack):
                if m not in targets or m in seen:continue
                seen.add(m)
                # Address above may be a return PC. Report only a sampled frame.
                caller=next((x[0] for x in stack[i+1:] if x[0]!=m),'-')
                yield (phase,m,address,leaf,caller)


def select_measured(name, expected, folders):
    """Resolve overrides using captured file bytes, never the name alone."""
    matches=[]
    for folder in folders:
        image=folder/name
        if not image.is_file() or not image.with_suffix('.pdb').is_file():
            continue
        check(image.resolve(strict=True).is_relative_to(LOCAL.resolve()),'nonlocal image')
        if checksum(image)==expected:
            matches.append(image)
    check(len(matches)==1,'missing or ambiguous symbol build '+name)
    return matches[0]


def measured_sources(trial,digest):
    from stacks.plugin_symbols import identity
    images={k:p/k for k,p in IMAGES.items()}
    vfs='usvfs_x64.dll'
    images[vfs]=select_measured(vfs,digest[vfs],[IMAGES[vfs],LOCAL/'branches89/lib',LOCAL/'dirshare104b/lib'])
    plan=trial/'compiler.json'
    if plan.is_file():
        data=load(plan)
        check(data['mode']=='optimized','profiled images must contain no collector')
        overrides={'FasterSaveAndStartupLoading.dll':[LOCAL/'oneMap102/optimized'],
                   'PGLite.dll':[LOCAL/'groups108/optimized',LOCAL/'pathBatch115b/optimized'],
                   'po3_KeywordItemDistributor.dll':[LOCAL/'keyBatch115b/optimized'],
                   'Modex.dll':[LOCAL/'mxBook117b/optimized']}
        for name,entry in data['clients'].items():
            path=Path(entry['file']).resolve(strict=True)
            check(path.is_relative_to(LOCAL.resolve()) and path.name==name and
                  entry['sha256']==checksum(path) and path.with_suffix('.pdb').is_file(),
                  'unverified compiler input '+name)
            if entry['sha256']!=digest[name]:
                check(name in overrides,'unknown replacement '+name)
                path=select_measured(name,digest[name],overrides[name])
            images[name]=path
    for name,image in images.items():
        check(identity(image)['dll_sha256'].upper()==digest[name],'binary drift '+name)
    return {name.lower():p for name,p in images.items()}


def resource_sources(trial,base,tags=('B6','B7')):
    """Only consider the paired workers when both runs and restoration prove the same files."""
    receipts=[trial/('resources-'+tag+'.json') for tag in tags]
    if not any(p.exists() for p in receipts):return {}
    from stacks.plugin_symbols import identity
    meta=ROOT/'verification/resourcework/build.json'
    check(checksum(meta)=='729B58391EDDAEFC61B1F9A19B08322921C0CB48A48A88A0D2A1723BC363C2E2',
          'resource build drift')
    build=load(meta)
    marker='SkyrimStartupResources.fast'
    expected={**{name:r['trial']['sha'] for name,r in build.items()},marker:checksum(trial/'mode-fast')}
    check(load(trial/'resources-exit.json')==dict(tag='exit',mode=0,files={}) and
          load(trial/'verified.json')['lease_released'],'overlay still active')
    for path,tag in zip(receipts,tags):
        check(path.is_file() and load(path)==dict(tag=tag,mode=2,files=expected),'inconsistent worker selection')
    for name,required in expected.items():
        check(checksum(trial/'held'/('exit-'+name))==required and
              load(trial/(name+'.absent.json'))['absent'],'overlay proof '+name)
    images={}
    for name,row in build.items():
        check(name not in base['plugins'] and base['control'][name]==row['original']['sha'],'installed client')
        selected=select_measured(name,expected[name],[LOCAL/'staging123'/row['build']])
        check(identity(selected)['dll_sha256'].upper()==expected[name],'unmatched PDB')
        images[name.lower()]=selected
    return images


def analyze(trial,folder,exe):
    base=load(trial/'before.json')
    digest={**base['plugins'],**{k:v['sha'] for k,v in base['B'].items()}}
    sources=measured_sources(trial,digest)
    sources.update(resource_sources(trial,base))
    check(checksum(exe)==base['control']['SkyrimSE.exe'],'game changed')
    game=Functions(exe)
    ids=[q for q in ('B6','B7') if (trial/q/'game.tsv.gz').exists()]
    check(ids==['B6','B7'],'no paired profiles')
    totals=defaultdict(Counter)
    take=defaultdict(set)
    counts=Counter()
    targets=set(sources)|PRIMARY
    for label in ids:
        summary=load(folder/(label+'-critical.json'))
        for phase,m,address,leaf,caller in observed(trial/label,summary,targets):
            if m=='skyrimse.exe':
                entry=game.resolve(address)
                if entry is None:continue
                totals[phase,'engine','inclusive'][hex(entry)]+=1
                if leaf==m:totals[phase,'engine','self'][hex(entry)]+=1
                continue
            take[m].add(address)
            counts[phase,m,address,leaf,caller]+=1
    labels={m:symbols(sources[m],values) for m,values in take.items()}
    for (p,m,a,leaf,caller),n in counts.items():
        name,where=labels[m][a]
        totals[p,m,'fn'][name]+=n
        totals[p,m,'file'][where]+=n
        totals[p,m,'leaf'][leaf]+=n
        totals[p,m,'caller'][caller]+=n
        if leaf==m:totals[p,m,'self'][name]+=n
    data={}
    for (phase,m,k),t in sorted(totals.items()):
        data.setdefault(phase,{}).setdefault(m,{})[k]=dict(samples=sum(t.values()),top=winners(t,40))
    store(folder/'sources.json',data)
    for key,d in data.items():
        for name,target in d.items():
            block=target['inclusive' if name=='engine' else 'fn']
            if block['samples']<250:continue
            print(key,name,block['samples'],','.join('%s=%s'%q for q in list(block['top'].items())[:3]))


if __name__=='__main__':analyze(*(Path(q) for q in sys.argv[1:]))
