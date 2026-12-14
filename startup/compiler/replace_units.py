"""Compile changed translation units against a copy of a pinned training profile."""
from pathlib import Path
import sys,re
HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
sys.path.insert(0,str(ROOT))
from startup.sharedstrings.build_profile import replace
from startup.compiler.rebuild import (prepare,check_graph,digest,load,write,need,
                                      invoke,verify_binary,buildtool,PRIVATE)

def rebuild(folder,*,key,inputs,sources,pins):
    OLD,POST,MERGE=pins
    home=PRIVATE/'trained84'
    base=home/key
    need(folder.resolve()==folder and folder.parent==PRIVATE and not folder.exists(),'new folder only')
    config=prepare(key,home)
    need(config==load(base/'build.json'),'build graph changed')
    check_graph(config)
    module=config['module']
    dll=base/'optimized'/module
    need(digest(dll)==OLD==load(dll.with_name('image.json'))['sha256'],'baseline')
    pgd=(base/'profile-sample'/module).with_suffix('.pgd')
    data=load(pgd.with_name('merged.json'))
    need(digest(pgd)==POST and data['hash']==MERGE and len(data['sources'])==2,'PGD')
    sample=load(base/'sample/image.json')
    for j,ref in enumerate(data['sources'],2):
        where=home/'counters'/f'sampleCompilerTrial-B{j}'
        capture=load(where/'samples.json')
        row=capture['samples'][module]
        f=where/row['sample']
        need(row['instrumented']==sample['sha256'] and capture['pid']==ref['pid'] and
             f.resolve().parent==where and digest(f)==row['sha256']==ref['sha256'] and
             f.stat().st_size==ref['bytes'],'profile inputs')
    for entry in config['units']+config['archives']:
        p=Path(entry['output'])
        need(p.parent==base and digest(p)==load(p.with_suffix('.done'))['sha256'],'object changed')
    fixture=sources()
    need(fixture and all(p.name in fixture for p in inputs) and
         all(Path(k).name==k and k not in ('','.','..') for k in fixture),'replacement files')
    need(len(inputs)>0 and len(set(p.name for p in inputs))==len(inputs),'program units')
    source=folder/'source'
    out=folder/'optimized'
    out.mkdir(parents=True)
    source.mkdir()
    for name,content in fixture.items():
        with (source/name).open('xb') as f:f.write(content)
    commands=[]
    changes={}
    for path in inputs:
        unit,=[x for x in config['units'] if x['command'][-1]==str(path)]
        old=unit['output']
        obj=out/Path(old).name
        flags=unit['command']
        crt='-MD' if key=='mx' else '-MT'
        need(not unit['pch'] and crt in flags and '/Fp'+str(base/'headers.pch') in flags,'CRT or PCH changed')
        command=replace(flags,{'/Fo'+old:'/Fo'+str(obj),str(path):str(source/path.name)})
        commands.append((command,obj))
        changes[old]=str(obj)
    exe=out/module
    database=out/pgd.name
    link=replace(config['link'],changes)+[
        '/OUT:'+str(exe),'/IMPLIB:'+str(exe.with_suffix('.lib')),
        '/PDB:'+str(exe.with_suffix('.pdb')),'/USEPROFILE:PGD='+str(database)]
    with database.open('xb') as f:f.write(pgd.read_bytes())
    need(digest(database)==POST,'profile copy')
    proven={name:digest(source/name) for name in fixture}
    write(out/'plan.json',dict(units=[cmd for cmd,obj in commands],link=link,source=proven,prior=OLD,database=POST))
    for cmd,obj in commands:
        buildtool(cmd[0],'cl.exe')
        invoke(cmd,obj,out,obj.with_suffix('.log'),False)
    buildtool(link[0],'link.exe')
    invoke(link,exe,out,out/'link.log',False)
    raw=(out/'link.log').read_bytes()
    hit=re.search(rb'(\d+) of (\d+) functions \(([\d.]+)%\) were optimized using profile data',raw)
    need(hit and int(hit[1])>0 and float(hit[3])>=95,'coverage')
    need(digest(pgd)==POST and digest(dll)==OLD and proven=={n:digest(source/n) for n in fixture},'drift')
    proof=verify_binary(dll,exe,False,content_hash=key=='mx' and 'Proof.h' in fixture)
    proof.update(functions=[int(hit[1]),int(hit[2])],sources=proven,profile_input=POST,profile_merged_before_85=MERGE,
                 profile_used=[x['sha256'] for x in data['sources']])
    write(out/'image.json',proof)
    print(proof['name'],proof['sha256'],proof['functions'])
