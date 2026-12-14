"""Match installed release PDBs to selected SKSE modules, then analyze startup samples.

Results never contain source paths, mod folder names, absolute addresses or raw
stacks. Trace module names and sizes are weaker than captured file digests.
"""
from pathlib import Path, PureWindowsPath
from collections import Counter
from zipfile import ZipFile
import os, re, sys, json, shutil, subprocess, tempfile, uuid, hashlib
import pefile

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'startup'))
from stacks.critical import frames, clock, group
from stacks.early import validate_launch
from stacks.extract import start_utc, images_for
from stacks.critical_sources import symbols
from combo.compare import check, load
from combo.full import delivery
from records.verify import store

TOOLS = Path(os.environ['ProgramFiles']) / 'LLVM' / 'bin'


def readable(name):
    # Parentheses and spaces inside template arguments must not truncate
    # concurrent_hash_map<...>::lookup<...> into a bare pointer symbol.
    parts=[]
    depth=0
    for c in name:
        if c=='<' and not (depth==0 and ''.join(parts).endswith('operator')):
            if not depth:parts.append('<>')
            depth+=1
        elif depth and c=='>':
            depth-=1
        elif not depth:
            if c=='(':break
            parts.append(c)
    label=''.join(parts).strip()
    if not label or '/' in label or '\\' in label:return 'unresolved'
    # Keep the value type that separates the form table from the tree LOD table.
    match=re.search(r'concurrent_hash_map<unsigned int,\s*RE::(TESForm|TESObjectREFR)\s*\*\s*,',name)
    if match:
        label=label.replace('concurrent_hash_map<>','concurrent_hash_map<'+match[1]+'>',1)
    return label[-148:]


def identity(p):
    pdb=p.with_suffix('.pdb')
    for image in (p,pdb):
        check(image.is_file() and not image.is_symlink() and image.resolve(strict=True)==image,
              'need direct files')
        check(0 < image.stat().st_size < 2**31,'file size')
    with pefile.PE(str(p),fast_load=True) as pe:
        pe.parse_data_directories(directories=[6])
        records=[pe.get_data(x.struct.AddressOfRawData,x.struct.SizeOfData)
                 for x in pe.DIRECTORY_ENTRY_DEBUG if x.struct.Type==2]
        check(len(records)==1 and records[0].startswith(b'RSDS') and len(records[0])>=24,'CodeView signature')
        guid=uuid.UUID(bytes_le=records[0][4:20])
        age=int.from_bytes(records[0][20:24],'little')
        size=pe.OPTIONAL_HEADER.SizeOfImage
    dump=subprocess.run([str(TOOLS/'llvm-pdbutil.exe'),'dump','-summary',str(pdb)],
                        capture_output=True,check=True,timeout=30).stdout.decode('utf8','replace')
    ref=re.findall(r'(?m)^\s*GUID:\s*({[A-Fa-f0-9-]+})\s*$',dump)
    ver=re.findall(r'(?m)^\s*Age:\s*([0-9]+)\s*$',dump)
    check(len(ref)==len(ver)==1 and uuid.UUID(ref[0])==guid and int(ver[0])==age,'PDB mismatch')
    return dict(bytes_in_image=size,dll_sha256=hashlib.sha256(p.read_bytes()).hexdigest(),
                pdb_signature_verified=True)


def spans(folder, pid, names, *, process='SkyrimSE.exe'):
    check(process.casefold() in ('skyrimse.exe','modorganizer.exe') and type(pid)==int and pid>0,
          'unexpected process')
    filt=re.compile(re.escape(process.encode('ascii'))+rb'\s+\(\s*'+str(pid).encode()+rb'\s*\)',re.I)
    observed={key:set() for key in names}
    with tempfile.TemporaryDirectory() as tmp, ZipFile(folder/'cpu.diagsession') as z:
        items=[e for e in z.infolist() if e.filename.casefold().endswith('.etl')]
        check(len(items)==1 and 0<items[0].file_size<1<<30,'invalid capture')
        path=Path(tmp)/'trace.etl'
        with z.open(items[0]) as src, path.open('xb') as dst: shutil.copyfileobj(src,dst,1024*1024)
        start_utc(path)
        with subprocess.Popen(['xperf','-i',str(path),'-a','dumper'],stdout=subprocess.PIPE,bufsize=524288) as p:
            for line in p.stdout:
                zline=line.lstrip()
                if not zline.startswith((b'I-Start,',b'I-DCStart,',b'I-End,',b'I-DCEnd,')): continue
                parts=zline.split(b',',3)
                if len(parts)!=4 or not filt.fullmatch(parts[2].strip()): continue
                lo,hi,dll=images_for(zline)
                if dll.casefold() in observed:
                    observed[dll.casefold()].add((lo,hi))
            check(p.wait()==0,'capture conversion')
    check(all(len(q)==1 for q in observed.values()),'missing or multiple modules')
    return {k:next(iter(points))[1]-next(iter(points))[0] for k,points in observed.items()}


def images(base, providers):
    base=base.resolve(strict=True)
    selected={}
    for stem, folder in providers.items():
        check(re.fullmatch(r'[A-Za-z0-9_-]+',stem) and folder not in ('','.','..') and
              PureWindowsPath(folder).name==folder,'invalid provider')
        p=base/folder/'SKSE'/'Plugins'/(stem+'.dll')
        check(p.resolve().is_relative_to(base) and p.name.casefold() not in selected,'source folder')
        selected[p.name.casefold()]=p
    check(selected,'no selected modules')
    return selected

def analyze(folder, source, manifest):
    launch=validate_launch(folder)
    pid=launch['game_pid']
    bounds=spans(folder,pid,manifest)
    for name,meta in manifest.items():
        check(bounds[name]==meta['bytes_in_image'],'image span changed: '+name)
    ts=load(folder/'result.json')['timestamps']
    begin=clock(ts['game'])
    inp=clock(ts['input'])
    end=clock(ts['menu'])
    dispatch=delivery(folder)['rows'][0]['utc_ns']/1e9
    check(begin<inp<dispatch<end,'invalid timing')
    check(source['pid']==pid and source['loader']==load(folder/'arrival.json')['tid'],'thread identity')
    first=next(t for t,tid,_ in frames(folder,'game',pid,inp,dispatch) if tid==source['loader'])
    check(abs(first-inp-source['times']['input_setup'])<1e-5,'loader handoff')
    rows=Counter()
    for t,tid,stack in frames(folder,'game',pid,begin,end):
        phase='init' if t<inp else 'setup' if t<first else 'data' if t<dispatch else 'listeners'
        lane='primary' if tid==(source['main'] if t<first else source['loader']) else 'other'
        leaf=stack[0][0]
        direct=group(stack)
        for dll,offset in stack:
            if dll not in manifest:continue
            check(0<=offset<bounds[dll],'bad sample')
            rows[dll,offset,phase,lane,direct,leaf]+=1
            # One nearest selected caller per sample, inclusive of OS, VFS etc.
            break
    return rows


def summary(raw,table):
    from collections import defaultdict
    result={}
    parts=defaultdict(Counter)
    for (module,address,phase,lane,inner,leaf),n in raw.items():
        sym,_=table[module][address]
        key=(module,phase,lane)
        count=result.setdefault(key,Counter())
        count['inclusive']+=n
        count['classified_here']+=n*(inner==module)
        count['leaf']+=n*(leaf==module)
        count['resolved']+=n*(sym not in ('??','?','unresolved'))
        parts[key,'callee'][inner]+=n
        parts[key,'nearest_function'][sym]+=n
        if inner==module:parts[key,'classified_function'][sym]+=n
        if leaf==module:parts[key,'leaf_function'][sym]+=n
    out={}
    for key in sorted(result):
        module,phase,lane=key
        r=dict(result[key])
        for field in ('callee','nearest_function','classified_function','leaf_function'):
            r[field]=dict(parts[key,field].most_common(10))
        out.setdefault(module,{}).setdefault(phase,{})[lane]=r
    check(sum(x['inclusive'] for x in result.values())==raw.total(),'missing samples')
    return out


def build(criteria,base,providers):
    return build_images(criteria,images(base,providers))


def build_images(criteria,images_by_key):
    meta={k:identity(p) for k,p in images_by_key.items()}
    runs={}
    for name,folder,source in criteria:
        check(name not in runs,'duplicate run')
        runs[name]=analyze(folder,load(source),meta)
    table={}
    for key,p in images_by_key.items():
        targets={a for r in runs.values() for mod,a,*_ in r if key==mod}
        table[key]=symbols(p,targets,formatter=readable)
        check(meta[key]==identity(p),'local files changed')
    return {'modules':meta, 'runs':{k:summary(r,table) for k,r in runs.items()}}


if __name__=='__main__':
    import argparse
    parser=argparse.ArgumentParser()
    parser.add_argument('mods',type=Path)
    parser.add_argument('providers',type=Path)
    parser.add_argument('--run',nargs=3,action='append',required=True,metavar=('LABEL','TRACE','ANALYSIS'))
    parser.add_argument('--out',type=Path,required=True)
    args=parser.parse_args()
    criteria=[(name,Path(folder),Path(source)) for name,folder,source in args.run]
    store(args.out,build(criteria,args.mods,load(args.providers)))
