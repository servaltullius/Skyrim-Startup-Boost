"""Local manual bundle. Never publish cache contents, diagnostics or test saves."""
from pathlib import Path
import json
import sys
from io import BytesIO
from zipfile import ZipFile

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent))
from shaders.compare import compare,read,expect,digest,ROOT,OUT,TRIAL,DLL,CS
from joint.pack import pinned,archive,write_once,DIST


def collect(report):
    checks=json.loads(read(OUT/'restoration.json'))
    expect(len(checks)>=23 and all(x['matches_start'] for x in checks),'Restoration incomplete')
    expect(any(x['file']=='CommunityShaders.dll' and x['sha256']==CS for x in checks),'CS not restored')
    prev=json.loads(read(OUT.parent/'perf/package.json'))
    with pinned(prev['archive'],prev['sha256']) as z:
        outer={n:z.read(n) for n in z.namelist() if n!=prev['inner']}
        inner=z.read(prev['inner'])
        expect(digest(inner)==prev['inner_sha256'],'Different MO2 archive')
    with ZipFile(BytesIO(inner)) as z:
        mod={n:z.read(n) for n in z.namelist()}
    entry='SKSE/Plugins/'+DLL
    expect(entry not in mod,'Client already present')
    mod[entry]=(TRIAL/'testedshaders.dll').read_bytes()
    expect(mod[entry]==(ROOT/'build/windows/x64/releasedbg'/DLL).read_bytes(),'Rebuilt cache client')
    meta=json.loads(outer['manifest.json'])
    expect(prev['suite']==meta['suite'],'Previous suite changed')
    meta['parent_sha256']=prev['sha256']
    meta['stock'].update(shaders='absent')
    meta['community_shaders']=CS
    meta['suite']['shaders']=digest(mod[entry])
    for r in report['runs']:
        if not r['session']['label'].startswith('fast'):
            continue
        expect(all(r['session'][k]==v for k,v in meta['suite'].items()),'Untested runtime inputs')
    for path in ('startup/shaders/StartupShaders.cpp','startup/shaders/BlobStore.h','startup/shaders/compare.py',
                 'startup/shaders/package.py','tests/test_shader_cache.py','tests/ShaderStore.cpp','tests/ShaderInputs.cpp','tests/shader_inputs.py',
                 'startup/trace/build-msvc.ps1','src/PCH.h'):
        outer['source/'+path]=(ROOT/path).read_bytes()
    for k,data in [('README.md',(HERE/'README.md').read_bytes()),
                   ('manifest.json',(json.dumps(meta,indent=2)+'\n').encode())]:
        outer[k]=mod['Docs/StartupSuite/'+k]=data
    expected={'SKSE/Plugins/'+n+'.dll' for n in
        ('SkyrimLoadTrace','OpenAnimationReplacer','CompassNavigationOverhaul','po3_KeywordItemDistributor')}
    expect({k for k in mod if k.lower().endswith('.dll')}==expected|{entry},'Extra runtime DLL')
    expect(not any(n.endswith(('.bin','.audit','.log','.ess')) for n in mod),'Unexpected local data')
    return outer,mod,meta


def build():
    data=compare()
    expect(data==json.loads(read(OUT/'comparison.json')),'Different run evidence')
    expect(min(data['seconds']['cs_init']['pairs'])>0 and
           min(data['seconds']['d3d_to_input']['pairs'])>0,'No repeated graphics improvement')
    outer,mod,meta=collect(data)
    prefix='Startup-Shaders-AE1170-'+meta['suite']['shaders'][:8]
    manual=prefix+'-Manual.zip'
    inner=prefix+'-MO2.zip'
    outer[inner]=archive(mod)
    complete=archive(outer)
    write_once(DIST/inner,outer[inner])
    write_once(DIST/manual,complete)
    meta.update(archive=manual,sha256=digest(complete),inner=inner,inner_sha256=digest(outer[inner]))
    (OUT/'package.json').write_text(json.dumps(meta,indent=2)+'\n',encoding='utf-8')
    print(manual,len(complete),meta['sha256'],len(outer),len(mod))


if __name__=='__main__':
    build()
