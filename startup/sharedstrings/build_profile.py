"""Rebuild one translation unit against the verified local MSVC startup profile.

Only a copy of the already linked PGD is passed to LINK. Never run the game,
train new counters, or modify any input object, database, or existing build.
"""
import argparse,re,subprocess,sys
from pathlib import Path

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from startup.compiler.rebuild import (prepare,check_graph,digest,load,write,need,
                                      invoke,verify_binary,buildtool,PRIVATE)
from startup.sharedstrings.prepare import patch,HERE,SOURCE,BASE,DIGEST

OLD='DC4A17C6BF7247EE77A41DEEFA0DD7800BC15222221E0D049D466887CEA2D9CD'
MERGE='5336FB931BC1B779168543A4B9AE73FA49D8088647007D6A73B98387372C7D85'
POST_LINK='D9FB7D49B17E749881E5B8508073C0DA74AAF867BE3A7F556CD1B38CB3B1A83B'


def replace(command,changes):
    need(all(command.count(item)==1 for item in changes),'unexpected command')
    return [changes.get(x,x) for x in command]


def rebuild(out,source,*,header=HERE/'ExactIndex.h',transform=patch):
    home=PRIVATE/'trained84'
    base=home/'fa'
    original=PRIVATE/'audit8'/'FasterSaveAndStartupLoading'
    config=prepare('fa',home)
    need(config==load(base/'build.json'),'build plan changed')
    check_graph(config)
    module=config['module']
    dll=base/'optimized'/module
    need(digest(dll)==OLD==load(dll.with_name('image.json'))['sha256'],'baseline changed')
    need(all(p.resolve()==p and PRIVATE in p.parents and home not in p.parents and original not in p.parents
             for p in (out,source)) and not out.exists() and source.is_dir() and
             source not in out.parents,'private staging directory')
    def git(*cmd):
        return subprocess.check_output(['git','-C',str(original),*cmd],text=True).strip()
    need(git('rev-parse','HEAD')==BASE and not git('status','--porcelain','--untracked-files=all'),'checkout')
    need(digest(original/SOURCE).lower()==DIGEST.lower(),'original source')
    old=set(git('ls-files','--','src').splitlines())
    added=SOURCE.with_name(header.name)
    files={p.relative_to(source).as_posix() for p in (source/'src').rglob('*') if p.is_file()}
    need(files==old|{added.as_posix()} and added.as_posix() not in old,'source set')
    for name in files:
        p=source/name
        need(p.resolve()==p and not p.is_symlink(),'unexpected link')
        rel=Path(name)
        if rel==SOURCE:
            need(p.read_text('utf8')==transform((original/rel).read_text('utf8')),'staged change')
        elif rel==added:
            need(digest(p)==digest(header),'staged header')
        else:need(digest(p)==digest(original/rel),'unrelated source changed')
    for entry in config['units']+config['archives']:
        p=Path(entry['output'])
        need(p.parent==base and digest(p)==load(p.with_suffix('.done'))['sha256'],'object changed')
    pgd=(base/'profile-sample'/module).with_suffix('.pgd')
    data=load(pgd.with_name('merged.json'))
    need(digest(pgd)==POST_LINK and data['hash']==MERGE and len(data['sources'])==2,'profile changed')
    sample=load(base/'sample/image.json')
    for j,ref in enumerate(data['sources'],2):
        folder=home/'counters'/f'sampleCompilerTrial-B{j}'
        capture=load(folder/'samples.json')
        row=capture['samples'][module]
        f=folder/row['sample']
        need(row['instrumented']==sample['sha256'] and capture['pid']==ref['pid'] and
             f.resolve().parent==folder and digest(f)==row['sha256']==ref['sha256'] and
             f.stat().st_size==ref['bytes'],'counter set')
    unit,=[x for x in config['units'] if x['command'][-1]==str(original/SOURCE)]
    oldobj=unit['output']
    archive,=[x for x in config['archives'] if oldobj in x['command']]
    oldlib=archive['output']
    obj,lib,exe=out/Path(oldobj).name,out/Path(oldlib).name,out/module
    need(not unit['pch'] and Path(oldlib).name=='plo_v2_modules.lib','shape')
    compile_unit=replace(unit['command'],{'/Fo'+oldobj:'/Fo'+str(obj),
                         '-I'+str(original/'src'):'-I'+str(source/'src'),str(original/SOURCE):str(source/SOURCE)})
    package=replace(archive['command'],{oldobj:str(obj),'/out:'+oldlib:'/out:'+str(lib)})
    database=out/pgd.name
    link=replace(config['link'],{oldlib:str(lib)})+[
        '/OUT:'+str(exe),'/IMPLIB:'+str(exe.with_suffix('.lib')),
        '/PDB:'+str(exe.with_suffix('.pdb')),'/USEPROFILE:PGD='+str(database)]
    out.mkdir()
    with database.open('xb') as f:f.write(pgd.read_bytes())
    need(digest(database)==POST_LINK,'profile copy')
    write(out/'plan.json',dict(compiler=compile_unit,library=package,link=link,source=digest(source/SOURCE),
                               header=digest(source/added),prior=OLD,database=digest(database)))
    for cmd,name,p in [(compile_unit,'cl',obj),(package,'lib',lib),(link,'link',exe)]:
        buildtool(cmd[0],name+'.exe')
        invoke(cmd,p,out,out/(name+'.log'),False)
    raw=(out/'link.log').read_bytes()
    m=re.search(rb'(\d+) of (\d+) functions \(([\d.]+)%\) were optimized using profile data',raw)
    need(m and int(m[1])>0 and float(m[3])>=95,'unexpected PGO coverage')
    need(digest(pgd)==POST_LINK and digest(dll)==OLD,'original build drifted')
    proof=verify_binary(dll,exe,False)
    proof.update(functions=[int(m[1]),int(m[2])],changed=SOURCE.as_posix(),source=digest(source/SOURCE),
                 header=digest(source/added),profile_input=POST_LINK,profile_merged_before_85=MERGE,
                 profile_used=[x['sha256'] for x in data['sources']])
    write(out/'image.json',proof)
    print(proof['name'],proof['sha256'],proof['functions'])


if __name__=='__main__':
    cli=argparse.ArgumentParser()
    cli.add_argument('folder',type=Path)
    args=cli.parse_args()
    folder=args.folder.resolve(strict=True)
    rebuild(folder/'optimized',folder/'source')
