"""Train and relink local SKSE projects using the tested MSVC build graphs.

No game launches or changes to an existing build tree. Execute from a VS x64
developer shell. An off-tree build directory holds each set of LTCG objects.
The original Ninja post-build or deployment commands are never executed.
"""
from pathlib import Path
import argparse
import concurrent.futures
import ctypes
import hashlib
import json
import os
import shutil
import subprocess
import sys
import re
from ctypes import wintypes
import pefile

ROOT=Path(__file__).resolve().parents[2]
PRIVATE=ROOT/'.local'
PROJECTS={
    'fa':('audit8/b-fa','build','FasterSaveAndStartupLoading.dll',
          ('plo_pfm_core.lib','plo_epi_core.lib','plo_v2_modules.lib')),
    'pg':('bpg80','build','PGLite.dll',('PGLibRuntime.lib',)),
    'oar':('oarOut','Ahead','OpenAnimationReplacer.dll',()),
    'kid':('kidVS','Queries','po3_KeywordItemDistributor.dll',()),
    'mx':('study22/cmake-out','build','Modex.dll',()),
}


def need(ok,reason):
    if not ok:raise ValueError(reason)


def digest(path):
    with path.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest().upper()


def write(path,value):
    with path.open('x',encoding='utf8') as f:
        json.dump(value,f,ensure_ascii=False,sort_keys=True,indent=1)


def load(path):
    return json.loads(path.read_text('utf-8-sig'))


def argv(command):
    """Read MSVC flags including quoted preprocessor definitions from Ninja."""
    sh=ctypes.WinDLL('shell32')
    sh.CommandLineToArgvW.argtypes=[wintypes.LPCWSTR,ctypes.POINTER(ctypes.c_int)]
    sh.CommandLineToArgvW.restype=ctypes.POINTER(wintypes.LPWSTR)
    free=ctypes.WinDLL('kernel32').LocalFree
    free.argtypes=[ctypes.c_void_p]
    free.restype=ctypes.c_void_p
    n=ctypes.c_int()
    p=sh.CommandLineToArgvW(command,ctypes.byref(n))
    if not p:raise OSError('argv')
    try:return [p[i] for i in range(n.value)]
    finally:free(p)


def get_graph(key):
    folder,graph,module,archive=PROJECTS[key]
    project=PRIVATE/folder
    file=project/(graph+'.ninja')
    build=Path(re.search(r'(?m)^build (\S+?\.dll) .*?: CXX_SHARED_LIBRARY_LINKER__',
                         file.read_text('utf-8'))[1])
    ref=load(ROOT/'verification/reuseLocal/comparison.json')['plugins'][module]
    need(digest(project/build)==ref,'verified reference not found '+key)
    ninja=Path(next(line.split('=',1)[1] for line in (project/'CMakeCache.txt').read_text('utf8').splitlines()
                     if line.startswith('CMAKE_MAKE_PROGRAM:'))).resolve(strict=True)
    need(ninja.name.lower()=='ninja.exe' and Path(os.environ['ProgramFiles']) in ninja.parents,'CMake tool')
    r=subprocess.run([ninja,'-f',file.name,'-t','compdb','-x'],cwd=project,capture_output=True,check=True)
    commands={Path(x['output']):x['command'] for x in json.loads(r.stdout)}
    link=argv(commands[build].split(' -- ',1)[1].split(' &&',1)[0])
    libs={Path(n):argv(commands[Path(n)].split(' && ')[1]) for n in archive}
    units={Path(x):argv(commands[Path(x)]) for row in [link,*libs.values()] for x in row
           if x.lower().endswith('.obj')}
    need(units and len(libs)==len(archive),'incomplete input')
    return project,project/build,module,units,libs,link


def buildtool(exe,name):
    path=Path(exe).resolve(strict=True)
    need(path.name.lower()==name and name in ('cl.exe','lib.exe','link.exe','pgomgr.exe'),'compiler')
    root=Path(os.environ['VCToolsInstallDir']).resolve(strict=True)/'bin'/'Hostx64'/'x64'
    need(root/path.name==path,'use same MSVC x64 installation')
    return str(path)


def unit_flags(row,directory,obj):
    out=[buildtool(row[0],'cl.exe')]
    need(row[-1].lower().endswith(('.cpp','.cxx','.c','.cc')) and
         Path(row[-1]).is_absolute() and Path(row[-1]).is_file(),'missing source '+row[-1])
    seen=0
    for v in row[1:]:
        opt=v.replace('-','/',1) if v.startswith('-') else v
        if opt in ('/Zi','/Z7','/FS','/GL','/showIncludes','/Ob1','/Ob2','/Ob3','/O2'):
            continue
        if opt.startswith('/Fd'):continue
        if opt.startswith('/Fo'):
            seen+=1
            continue
        if opt.startswith('/Fp'):
            out.append('/Fp'+str(directory/'headers.pch'))
            continue
        need(not opt.lower().startswith(('@','/link','/fe','/ld','/fa','/fi:','/gl-'))
             and opt not in ('&&','&','|','>','<') and '\n' not in v,'unexpected argument '+v)
        out.append(v)
    need(seen==1 and any(x in ('/c','-c') for x in out),'not an object compile')
    out[-1:-1]=['/GL','/O2','/Ob3','/Gw','/Gy','/Z7','/Fo'+str(obj)]
    return out


def keyword_headers(target,project,units):
    # The CMake PCH names the original folder by absolute path. Overlay copies
    # of the same headers otherwise become distinct files for #pragma once.
    src=PRIVATE/'kid/include'
    changes=project/'Rules/include'
    inc=target/'include'
    headers={p.name:p for p in src.glob('*.h')}
    overlay={p.name:p for p in changes.glob('*.h')}
    need(set(overlay)==set(headers)-{'PCH.h'},'header set')
    altered={k for k,p in overlay.items() if p.read_text('utf-8-sig')!=headers[k].read_text('utf-8-sig')}
    need(altered=={'DependencyResolver.h','KeywordData.h'},'unknown KID source changes')
    need((inc/'../../../../startup/rules/Activity.h').resolve()==ROOT/'startup/rules/Activity.h','include depth')
    wrapper=project/'CMakeFiles/po3_KeywordItemDistributor.dir/cmake_pch.hxx'
    need([s for s in wrapper.read_text('utf8').splitlines() if s.startswith('#include')]==[
        '#include "'+(src/'PCH.h').as_posix()+'"'],'unexpected PCH')
    for row in units.values():
        for prefix in ('/FI','/Yc' if '/Yc'+wrapper.as_posix() in row else '/Yu'):
            row[row.index(prefix+wrapper.as_posix())]=prefix+(inc/'PCH.h').as_posix()
        row[row.index('-I'+str(changes))]='-I'+str(inc)
        row.remove('-I'+str(src))
    return {str(inc/k):str(v) for k,v in (headers|overlay).items()}


def prepare_headers(files,base):
    inc=base/'include'
    need(inc.resolve()==inc and not inc.is_symlink(),'header directory')
    inc.mkdir(exist_ok=True)
    for dest,source in files.items():
        dst,src=Path(dest),Path(source)
        need(dst.parent==inc and dst.resolve()==dst and dst.name==src.name,'header target')
        if not dst.exists():
            with dst.open('xb') as f:f.write(src.read_bytes())
        need(digest(dst)==digest(src),'stale header')
    need(set(map(str,inc.iterdir()))==set(files),'untracked headers')


def prepare(key,folder):
    project,base,module,units,libs,link=get_graph(key)
    target=folder/key
    flags=[]
    replace={path:target/('unit%03d.obj'%idx) for idx,path in enumerate(units)}
    inputs={}
    if key=='kid':
        headers=keyword_headers(target,project,units)
        inputs.update({name:digest(Path(name)) for name in headers.values()})
        inputs[str(ROOT/'startup/rules/Activity.h')]=digest(ROOT/'startup/rules/Activity.h')
    for old,row in units.items():
        obj=replace[old]
        cmd=unit_flags(row,target,obj)
        inputs[cmd[-1]]=digest(Path(cmd[-1]))
        flags.append(dict(command=cmd,output=str(obj),pch=any(x.startswith('/Yc') for x in cmd)))
    pchs=sum(x['pch'] for x in flags)
    need(pchs<=1 and (pchs or not any(any(v.startswith('/Yu') for v in x['command']) for x in flags)),'PCH mix')
    archives=[]
    for name,row in libs.items():
        obj=[Path(x) for x in row[1:] if x.lower().endswith('.obj')]
        need(len(obj)==len(row)-4 and obj and name.name==str(name),'library flags')
        out=target/name
        cmd=[buildtool(row[0],'lib.exe'),'/nologo','/machine:x64','/LTCG','/out:'+str(out)]
        archives.append(dict(command=cmd+[str(replace[p]) for p in obj],output=str(out)))
        replace[name]=out
    command=[buildtool(link[0],'link.exe')]
    for x in link[1:]:
        if x.lower().startswith(('/out:','/implib:','/pdb:','/pdbaltpath:','/debug','/incremental',
                                 '/ltcg','/opt:')):
            continue
        if x.startswith('/'):
            need(x.lower() in ('/nologo','/dll','/version:0.0','/machine:x64'),'link option '+x)
            command.append(x)
            continue
        path=Path(x)
        if path in replace:
            command.append(str(replace[path]))
            continue
        need(path.suffix.lower() in ('.lib','.res') and not x.startswith('@'),'unexpected link input '+x)
        q=project/path
        if q.is_file():
            command.append(str(q))
            inputs[str(q)]=digest(q)
        else:
            need(path.name==x and re.fullmatch(r'[\w.-]+\.lib',x,re.I),'library not found '+x)
            command.append(x)
    command+=['/INCREMENTAL:NO','/LTCG','/OPT:REF','/OPT:ICF','/DEBUG:FULL','/PDBALTPATH:%_PDB%',
              '/MANIFEST:EMBED','/MANIFESTUAC:NO']
    need(len(replace)==len(set(map(str,replace.values()))) and '/dll' in command,'link plan')
    return dict(project=str(project),reference=str(base),module=module,units=flags,
                archives=archives,inputs=inputs,link=command,**(dict(headers=headers) if key=='kid' else {}))


def verify_binary(base,exe,instrumented,manual=False,*,content_hash=False):
    def summary(path):
        pe=pefile.PE(str(path),fast_load=True)
        try:
            pe.parse_data_directories(directories=[0,1,2,13])
            imports=sorted({i.dll.decode().lower() for k in ('DIRECTORY_ENTRY_IMPORT','DIRECTORY_ENTRY_DELAY_IMPORT')
                            for i in getattr(pe,k,[])})
            exports=sorted([s.ordinal,s.name.decode('ascii') if s.name else '']
                           for s in pe.DIRECTORY_ENTRY_EXPORT.symbols)
            ver=getattr(pe,'VS_FIXEDFILEINFO',[])
            version=[[v.FileVersionMS,v.FileVersionLS,v.ProductVersionMS,v.ProductVersionLS] for v in ver]
            return dict(machine=pe.FILE_HEADER.Machine,imports=imports,exports=exports,version=version)
        finally:pe.close()
    old,y=summary(base),summary(exe)
    need(y['machine']==old['machine']==0x8664 and y['version']==old['version'],'runtime or version')
    expected=old['exports'].copy()
    if manual:
        need(instrumented,'only for training')
        expected.append([max(n for n,_ in expected)+1,'ZStartupProfileMenuV1'])
    need(expected==y['exports'] and any(v=='SKSEPlugin_Load' for _,v in y['exports']),'changed exports')
    need(('pgort140.dll' in y['imports'])==instrumented,'wrong instrumentation')
    extra=set(y['imports'])-set(old['imports'])-({'pgort140.dll'} if instrumented else set())
    if content_hash:
        need(not instrumented and not manual and base.name==exe.name=='Modex.dll' and
             'bcrypt.dll' in y['imports'],'expected Windows hash provider')
        extra.discard('bcrypt.dll')
    need(not extra,'additional runtime dependencies '+str(extra))
    return dict(name=exe.name,reference=digest(base),sha256=digest(exe),image=y,bytes=exe.stat().st_size)


def invoke(command,out,work,log,resume):
    if resume and out.is_file() and log.with_suffix('.done').is_file():
        need(digest(out)==load(log.with_suffix('.done'))['sha256'],'input binary changed')
        return
    # A failed tool may leave an incomplete object. Keep it for inspection.
    if out.exists() or log.exists():
        need(resume and not log.with_suffix('.done').exists(),'unexpected previous output')
        for index in range(1,25):
            scratch=log.parent/(log.stem+'.failed'+str(index))
            if not scratch.exists():break
        scratch.mkdir()
        for source in (out,log):
            if source.exists():
                need(source.is_file() and source.parent==scratch.parent and
                     source.resolve().parent==scratch.resolve().parent,'prior output')
                source.rename(scratch/source.name)
    need(not out.exists() and not log.exists(),'occupied output')
    with log.open('xb') as f:
        r=subprocess.run(command,cwd=work,stdout=f,stderr=subprocess.STDOUT)
    if r.returncode or not out.is_file():
        print(log,log.read_bytes()[-1400:].decode('utf8','replace'),flush=True)
        raise RuntimeError('build failed '+str(out))
    write(log.with_suffix('.done'),dict(sha256=digest(out)))


def attach(config,base,mode,resume):
    module=config['module']
    stage=base/mode
    stage.mkdir(exist_ok=resume)
    output=stage/module
    manual=mode=='sample' or (mode=='optimized' and (base/'sample/image.json').is_file())
    store=base/('profile-sample' if manual else 'profile')
    store.mkdir(exist_ok=True)
    database=store/Path(module).with_suffix('.pgd')
    opts=[f'/OUT:{output}',f'/IMPLIB:{output.with_suffix(".lib")}',f'/PDB:{output.with_suffix(".pdb")}']
    if mode=='train':
        opts.append('/FASTGENPROFILE:PGD='+str(database))
    elif mode=='sample':
        capture=stage/'Capture.obj'
        unit=ROOT/'startup/compiler/Capture.cpp'
        cc=buildtool(config['units'][0]['command'][0],'cl.exe')
        command=[cc,'/nologo','/O2','/MT','/Zl','/c','/EHsc','/Fo'+str(capture),str(unit)]
        invoke(command,capture,base,stage/'capture.log',resume)
        opts.extend(['/FASTGENPROFILE:PGD='+str(database),str(capture),'pgobootrun.lib'])
    elif mode=='optimized':
        need((store/'merged.json').is_file(),'unverified training data')
        opts.append('/USEPROFILE:PGD='+str(database))
    else:
        need(mode=='ltcg','unknown link')
    invoke(config['link']+opts,output,base,stage/'link.log',resume)
    proof=verify_binary(Path(config['reference']),output,mode in ('train','sample'),mode=='sample')
    if mode=='sample':
        proof['callback']=digest(unit)
    if mode in ('train','sample'):
        need(database.is_file() and database.stat().st_size>0,'missing profile')
        proof['empty_pgd']=digest(database)
    if mode=='optimized':
        raw=(stage/'link.log').read_bytes()
        match=re.search(rb'(\d+) of (\d+) functions \(([\d.]+)%\) were optimized using profile data',raw)
        need(match and int(match[1])>0 and float(match[3])>=95,'insufficient generated profile coverage')
        proof['functions']=[int(match[1]),int(match[2])]
    old=stage/'image.json'
    if old.exists():need(resume and load(old)==proof,'artifact drift')
    else:write(old,proof)
    print(mode,module,proof['sha256'],proof.get('functions',[]),flush=True)

def check_graph(config):
    for name,sha in config['inputs'].items():
        need(digest(Path(name))==sha,'changed source or library '+name)


def merge(base,config,records):
    filename=Path(config['module'])
    manual=(base/'sample/image.json').is_file()
    stage=base/('profile-sample' if manual else 'profile')
    pgd=stage/filename.with_suffix('.pgd')
    proof=load(base/('sample' if manual else 'train')/'image.json')
    need(not (stage/'merged.json').exists() and digest(pgd)==proof['empty_pgd'],'profile already processed')
    need(records,'no training manifests')
    seen=set()
    sources=[]
    source_files=[]
    for manifest in records:
        manifest=manifest.resolve(strict=True)
        need(PRIVATE in manifest.parents,'use only local evidence')
        reference=load(manifest)
        entry=reference['samples'][filename.name]
        need(entry['instrumented']==proof['sha256'] and reference['pid']>0,'instrumented binary')
        if manual:need(re.fullmatch(re.escape(filename.stem)+r'-Startup!\d+\.pgc',entry['sample']),'menu sample')
        sample=(manifest.parent/entry['sample']).resolve(strict=True)
        need(sample.parent==manifest.parent and sample.suffix.lower()=='.pgc'
             and sample.is_file() and digest(sample)==entry['sha256'] and sample not in seen,'sample')
        seen.add(sample)
        sources.append(dict(pid=reference['pid'],sha256=entry['sha256'],bytes=sample.stat().st_size))
        source_files.append(sample)
    pgomgr=buildtool(Path(os.environ['VCToolsInstallDir'])/'bin/Hostx64/x64/pgomgr.exe','pgomgr.exe')
    with (stage/'merge.log').open('xb') as f:
        for cmd in ([pgomgr,'/merge',*source_files,pgd],[pgomgr,'/summary',pgd]):
            subprocess.run(cmd,cwd=stage,stdout=f,stderr=subprocess.STDOUT,check=True)
    need(digest(pgd)!=proof['empty_pgd'],'no data')
    write(stage/'merged.json',dict(hash=digest(pgd),sources=sources))


def run(key,args,path):
    spec=prepare(key,path)
    base=path/key
    mode=args.mode
    if mode=='validate':
        print(key,spec['module'],len(spec['units']),len(spec['archives']),len(spec['inputs']))
        return
    base.mkdir(exist_ok=args.resume or mode!='train')
    if spec.get('headers'):prepare_headers(spec['headers'],base)
    plan=base/'build.json'
    if plan.exists():
        need(load(plan)==spec,'original build or sources changed')
    else:
        need(mode=='train','train first')
        write(plan,spec)
    if mode=='train':
        def compile_task(entry):
            obj=Path(entry['output'])
            invoke(entry['command'],obj,Path(spec['project']),obj.with_suffix('.log'),args.resume)
        for entry in spec['units']:
            if entry['pch']:compile_task(entry)
        with concurrent.futures.ThreadPoolExecutor(max_workers=args.jobs) as pool:
            list(pool.map(compile_task,[e for e in spec['units'] if not e['pch']]))
        for entry in spec['archives']:compile_task(entry)
    else:
        for item in spec['units']+spec['archives']:
            p=Path(item['output'])
            need(digest(p)==load(p.with_suffix('.done'))['sha256'],'object changed')
    check_graph(spec)
    if mode=='optimized':
        merged=base/('profile-sample' if (base/'sample/image.json').is_file() else 'profile')/'merged.json'
        if not merged.exists():
            merge(base,spec,args.records)
        else:
            need(args.resume and digest(merged.parent/Path(spec['module']).with_suffix('.pgd'))==load(merged)['hash'],
                 'profile state')
    attach(spec,base,mode,args.resume)


def main():
    p=argparse.ArgumentParser()
    p.add_argument('mode',choices=('validate','train','sample','ltcg','optimized'))
    p.add_argument('keys',nargs='+',choices=list(PROJECTS))
    p.add_argument('--name',required=True)
    p.add_argument('--resume',action='store_true')
    p.add_argument('--jobs',type=int,default=6)
    p.add_argument('--records',nargs='*',type=Path)
    args=p.parse_args()
    need(re.fullmatch(r'[A-Za-z]\w{1,31}',args.name) and 1<=args.jobs<=12 and
         len(set(args.keys))==len(args.keys),'arguments')
    need(not any(os.environ.get(n) for n in ('CL','_CL_','LINK','_LINK_','VCPROFILE_PATH')),'compiler environment')
    path=PRIVATE/args.name
    need(path.resolve()==path and set(args.keys)<=set(PROJECTS),'local directory')
    if args.mode!='validate':
        path.mkdir(exist_ok=True)
        for path_key in args.keys:
            folder=path/path_key
            need(folder.resolve()==folder and not folder.is_symlink(),'private output')
    for key in args.keys:run(key,args,path)


if __name__=='__main__':main()
