"""Check the tested source tree, build and installed SKSE interface before launch."""
from pathlib import Path
import json,hashlib,pefile
from transform import HERE,ROOT,OUT,BASE,PROJECTS,FLAVORS,plan,sha,require

EXPECTED={'po3_PhotoMode.dll':'A3599E46D8B7321075D795BA881D265CD543FFC515C3B041F4B6E90F3A63D024',
          'po3_FloatingSubtitles.dll':'7C767E3E580B37E9E7A37D32807F402BCDD8A002CF9CCAF031784FE74B0C9F2B'}

def inspect(path):
    with pefile.PE(str(path),fast_load=True)as pe:
        require(pe.FILE_HEADER.Machine==0x8664,'unexpected architecture')
        pe.parse_data_directories(directories=[pefile.DIRECTORY_ENTRY[d]for d in
            ['IMAGE_DIRECTORY_ENTRY_EXPORT','IMAGE_DIRECTORY_ENTRY_IMPORT']])
        exports={i.name.decode():i.address for i in pe.DIRECTORY_ENTRY_EXPORT.symbols}
        require(set(exports)=={'SKSEPlugin_Load','SKSEPlugin_Version'},'SKSE surface')
        deps=sorted(k.dll.decode().lower()for k in pe.DIRECTORY_ENTRY_IMPORT)
        data=pe.get_data(exports['SKSEPlugin_Version'],0x350)
        require(len(data)==0x350,'SKSE version descriptor')
        return dict(sha=sha(path.read_bytes()).upper(),imports=deps,version=sha(data),exports=sorted(exports))

def build(source):
    selected={}
    for stem,mod in [('po3_PhotoMode','Photo Mode'),('po3_FloatingSubtitles','Floating Subtitles')]:
        which=FLAVORS[stem]
        name=stem+'.dll'
        dest,units=plan(stem)
        require(all((dest/p).read_text('utf8')==v for p,v in units.items()),'source version')
        repo,commit=PROJECTS[stem]
        n=len(json.loads((BASE/f'{stem}-{commit}.json').read_bytes())['files'])
        target='out-'+which
        data=dict(original=inspect(source/mod/'SKSE/Plugins'/name),reference=inspect(OUT/'reference'/name),
                  trial=inspect(OUT/target/name))
        require(data['original']['sha']==EXPECTED[name]and len({d['version']for d in data.values()})==1,
                'original or SKSE identity')
        require(data['trial']['imports']==data['reference']['imports'],'new dependencies')
        selected[name]=dict(mod=mod,build=target,checked=n,repo=repo,commit=commit,
                            units={k:sha(v.encode()) for k,v in units.items()},**data)
    return selected

if __name__=='__main__':
    import argparse
    args=argparse.ArgumentParser()
    args.add_argument('mods',type=Path)
    source=args.parse_args().mods
    out=ROOT/'verification/resourcework'
    out.mkdir(parents=True,exist_ok=True)
    file=out/'build.json'
    spec=build(source)
    data=(json.dumps(spec,indent=2,sort_keys=True)+'\n').encode()
    if not file.exists():
        with file.open('xb')as f:f.write(data)
    require(data==file.read_bytes(),'unexpected prior build')
    print(sha(data).upper())
