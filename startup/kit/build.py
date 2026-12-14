"""Build a local, hash-pinned personal kit from archived validated payloads only."""
from __future__ import annotations
from pathlib import Path
import json
import re
import sys
from zipfile import ZipFile,ZipInfo,ZIP_DEFLATED
from io import BytesIO

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
sys.path.insert(0,str(ROOT))
from startup.kit.manage import require,digest,sha,json_load,write_once,VFS,Kit
PRIVATE=ROOT/'.local'
VER=ROOT/'verification'
DIST=ROOT/'dist'
CORE={'AsyncShaderStartup.dll','AsyncShaderStartup.ini',
      'FasterSaveAndStartupLoading.dll','FasterSaveAndStartupLoading.ini',
      'SkyrimLoadTrace.dll','SkyrimChildWalk.dll','SkyrimChildWalk.fast'}
BLOCKED=('SkyrimStartupPair.off','SkyrimStartupProfile.dll','SkyrimStartupShaders.audit',
         'SkyrimChildWalk.audit','SkyrimStartupForms.audit','KID-Startup.audit',
         'OARStartup.reference','OARStartup.fastHash','OARStartup.workers','SkyrimStartupPixels.audit',
         'SkyrimStartupLoose.dll','SkyrimSpellAudit.dll','SkyrimStartupPaths.dll',
         'SkyrimStartupBulk.dll','SkyrimStartupCensus.dll','SkyrimStartupTraffic.dll')


def manifest():
    trial=PRIVATE/'referenceTrial'
    base=json_load(VER/'reference/comparison.json')
    wait=json_load(VER/'wait/comparison.json')
    orig=json_load(trial/'before.json')
    assert_ok=base['restoration']['restored']
    require(assert_ok['lease_released'] and assert_ok['control']==orig['control'],'reference verification')
    require([x['label'] for x in base['runs']]==['A1','B1','B2','B3','B4','A2'],'run order')
    require(base['plugins']==orig['plugins'] and len(orig['plugins'])==19,'unexpected suite')
    require(base['vfs']=={k:v['sha'] for k,v in orig['B'].items()},'mismatched vfs')
    require(wait['vfs']==base['vfs'] and len(wait['plugins'])==20,'wait payload')
    require(all(wait['plugins'].get(k)==v for k,v in base['plugins'].items()),'different common clients')
    s=json_load(VER/'shaders/package.json')
    deps={'CompassNavigationOverhaul.dll':s['stock']['compass'],'po3_KeywordItemDistributor.dll':s['stock']['kid'],
          'OpenAnimationReplacer.dll':s['stock']['oar'],'SkyPatcher.dll':s['sky_patcher'],
          'CommunityShaders.dll':s['community_shaders'],'wheeler.dll':json_load(VER/'pixels/caller-check.json')['module'],
          'Modex.dll':'F8DC4AF473B89131EECBDBE1FF19E33149B22FF73FCBB035FE5BBCE0DD4BD712',
          'LoadAccel.dll':json_load(VER/'data/comparison.json')['builds']['base']}
    extra={k:v for k,v in wait['plugins'].items() if k not in base['plugins']}
    marker=PRIVATE/'waitTrial/held/B3-SkyrimStartupWait.fast'
    require(sha(marker)==sha(PRIVATE/'waitTrial/held/B5-SkyrimStartupWait.fast')==sha(PRIVATE/'waitTrial/mode-fast'),'wait marker')
    extra['SkyrimStartupWait.fast']=sha(marker)
    require(set(extra)=={'SkyrimStartupWait.dll','SkyrimStartupWait.fast'},'unexpected optional client')
    photos=trial/'held/mode-9-fast'
    require(sha(photos)==sha(trial/'mode-fast'),'pixel marker proof')
    baseline={**base['vfs'],**base['plugins'],'SkyrimStartupPixels.fast':sha(photos)}
    files={}
    info={}
    for name,h in {**baseline,**extra}.items():
        p=trial/'candidate'/name
        if name=='SkyrimStartupPixels.fast':p=photos
        if name in extra:p=marker if name.endswith('.fast') else PRIVATE/'waitTrial/candidate'/name
        require(sha(p)==h,'changed archive '+name)
        layer='vfs' if name in VFS else 'wait' if name in extra else 'core' if name in CORE else 'tested'
        info[name]=dict(sha=h,layer=layer)
        files['payload/'+name]=p.read_bytes()
    require(not set(info)&set(BLOCKED) and len(info)==26 and CORE<=set(info),'unexpected file set')
    ac=files['payload/FasterSaveAndStartupLoading.ini']
    require(re.search(rb'(?ms)^\[EnableParentIndex\]\s*[^[]*?^Enabled=0\s*$',ac),'parent conflict')
    meta=dict(schema=1,runtime=orig['control']['SkyrimSE.exe'],mo2=orig['control']['ModOrganizer.exe'],
              prior={k:v['sha'] for k,v in orig['A'].items()},payload=info,dependencies=deps,blocked=sorted(BLOCKED),
              required={'versionlib-1-6-1170-0.bin':'C4093C569A3C83B26587F4B9EA4C55DE9AE6E73B84A2AF9FB3FBD30E2FE0D452'},
              loader={'skse64_loader.exe':'1B13E68ED7B7D8C5D7CBDBDA063E2CDB5FE610906B9F1CA205B0BEDA4F24E285',
               'skse64_1_6_1170.dll':'E73AE8E69E2E2445CC42F6826EC3D6E2616FCB0D19169F00062863118B420E62'})
    return meta,files


def pack(*,accelerated=False,placed=False,joint=False,unified=False,compiled=False,branches=False,pages=False):
    if pages:branches=True
    if branches:compiled=True
    if compiled:unified=True
    if unified:joint=True
    if joint:placed=True
    if placed:accelerated=True
    meta,files=manifest()
    if accelerated:
        if pages:
            from startup.kit.pages import supplement,guide
        elif branches:
            from startup.kit.branches import supplement,guide
        elif compiled:
            from startup.kit.compiled import supplement,guide
        elif unified:
            from startup.kit.unified import supplement,guide
        elif joint:
            from startup.kit.combined import supplement,guide
        elif placed:
            from startup.kit.placed import supplement,guide
        else:
            from startup.kit.accelerated import supplement,guide
        meta,files=supplement(meta,files)
    if unified:
        from startup.meta.build_paired import require_matching_vfs
        with ZipFile(BytesIO(files['StartupCatalog.zip'])) as paired:
            require(paired.testzip() is None and len(paired.namelist())==len(set(paired.namelist())),
                    'invalid or duplicate add-on entries')
            require_matching_vfs(files['payload/usvfs_x64.dll'],{k:paired.read(k) for k in paired.namelist()})
    m=(json.dumps(meta,sort_keys=True,indent=2)+'\n').encode('utf8')
    pin=digest(m)
    files['manifest.json']=m
    script=(HERE/'manage.py').read_text('utf8')
    require(script.count('REPLACE_WITH_MANIFEST_DIGEST')==1,'pin')
    files['manage.py']=script.replace('REPLACE_WITH_MANIFEST_DIGEST',pin).encode('utf8')
    for p in ['README.md','검사.cmd','적용.cmd','확인.cmd','복원.cmd']:
        files[p]=(HERE/p).read_bytes()
    if accelerated:
        files['README.md']=guide(files['README.md'])
        for p in ('검사.cmd','적용.cmd'):
            require(files[p].count(b'--photos')==2,'script selection')
            files[p]=files[p].replace(b'--photos',b'--photos --wait')
    for directory,names in [('audit8/ParallelUSVFS',['LICENSE']),('audit8/AsyncShaderStartup',['LICENSE']),
        ('audit8/FasterSaveAndStartupLoading',['LICENSE']),('LoadAccel',['LICENSE','THIRD-PARTY-NOTICES.txt']),
        ('oar',['COPYING','EXCEPTIONS']),('kid',['LICENSE']),('study22/build-modex',['EXCEPTIONS.txt','LICENSE-GPL','LICENSE-MIT'])]:
        for f in names:
            files[f'licenses/{Path(directory).name}/{f}']=(PRIVATE/directory/f).read_bytes()
    prev=json_load(VER/'shaders/package.json')
    require(sha(DIST/prev['archive'])==prev['sha256'],'source notice archive')
    with ZipFile(DIST/prev['archive']) as z:
        for k in z.namelist():
            if k.startswith('licenses/'):files[k]=z.read(k)
    with ZipFile(DIST/'CNO-2.2.0-Startup-Test-76EBF2A1-MO2.zip') as z:
        require(digest(z.read('SKSE/Plugins/CompassNavigationOverhaul.dll'))==meta['payload']['CompassNavigationOverhaul.dll']['sha'],'CNO')
        for f in z.namelist():
            if f.endswith('-LICENSE.txt'):files['licenses/CNO/'+Path(f).name]=z.read(f)
    # Local use only. No stock DLL, game resource, profile, log, save or cache.
    for k,buf in files.items():
        require('..' not in Path(k).parts and not k.startswith(('/','\\')) and ':' not in k,'unsafe member')
        require(not k.lower().endswith(('.exe','.dll')) or k.startswith('payload/'),'extra binary')
    stream=BytesIO()
    with ZipFile(stream,'w',ZIP_DEFLATED) as z:
        for k,buf in sorted(files.items()):
            member=ZipInfo(k,(2026,12,13,0,0,0))
            member.compress_type=ZIP_DEFLATED
            member.create_system=0
            z.writestr(member,buf)
    blob=stream.getvalue()
    h=digest(blob)
    title='Personal-97' if pages else 'Personal-89' if branches else 'Personal-85' if compiled else 'Personal-76' if unified else 'Personal-69' if joint else 'Personal-60' if placed else 'Personal-49' if accelerated else 'Personal'
    path=DIST/f'SkyrimStartup-AE1170-{title}-{h[:10]}.zip'
    with ZipFile(BytesIO(blob)) as z:
        require(z.testzip() is None and set(z.namelist())==set(files),'zip failure')
        for k,b in files.items():require(z.read(k)==b,k)
    if not path.exists():write_once(path,blob)
    require(sha(path)==h,'existing package differs')
    result=dict(archive=path.name,size=path.stat().st_size,sha256=h,manifest=pin)
    report=VER/('referencePages/package.json' if pages else 'physicalBranches/package.json' if branches else 'compilerLocal/package.json' if compiled else 'unified/package.json' if unified else 'jointLoad/package.json' if joint else 'placement/package.json' if placed else 'integrated/package.json' if accelerated else 'kit/package.json')
    report.write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')
    print(result)
    return path


if __name__=='__main__':
    if sys.argv[1:]==['--list']:
        print(len(manifest()[0]['payload']))
    elif sys.argv[1:]==['--accelerated']:pack(accelerated=True)
    elif sys.argv[1:]==['--placed']:pack(placed=True)
    elif sys.argv[1:]==['--joint']:pack(joint=True)
    elif sys.argv[1:]==['--unified']:pack(unified=True)
    elif sys.argv[1:]==['--compiled']:pack(compiled=True)
    elif sys.argv[1:]==['--branches']:pack(branches=True)
    elif sys.argv[1:]==['--pages']:pack(pages=True)
    elif not sys.argv[1:]:pack()
    else:raise SystemExit('invalid argument')
