"""Rebuild the local manual bundle from the pinned Batch archive and tested OAR."""
from io import BytesIO
from pathlib import Path
from zipfile import ZipFile
import sys
import json

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent))
from joint.pack import archive, pinned, write_once, DIST
from perf.compare import TRIAL, OUT, ROOT, expect, read, compare, digest
from perf.discovery import make_sources, SRC, OUT as BUILD

CLIENT='SKSE/Plugins/OpenAnimationReplacer.dll'
PREFIX='Docs/StartupSuite/'


def collect(report):
    checks=json.loads(read(OUT/'restoration.json'))
    expect(len(checks)>=21 and all(row['matches_start'] for row in checks),'Incomplete restoration')
    previous=json.loads(read(OUT.parent/'batch/package.json'))
    with pinned(previous['archive'],previous['sha256']) as z:
        outer={n:z.read(n) for n in z.namelist() if n!=previous['inner']}
        buf=z.read(previous['inner'])
        expect(digest(buf)==previous['inner_sha256'],'Different Batch mod')
    with ZipFile(BytesIO(buf)) as inner:
        mod={n:inner.read(n) for n in inner.namelist()}
    data=(TRIAL/'finishedDiscovery.dll').read_bytes()
    expect(data==(BUILD/'src/OpenAnimationReplacerDiscovery.dll').read_bytes(),'Rebuilt DLL')
    expect(digest(mod[CLIENT])==previous['suite']['oar'],'Wrong Batch OAR')
    meta=json.loads(outer['manifest.json'])
    expect(meta['suite']==previous['suite'],'Different inputs')
    meta['suite']['oar']=digest(data)
    meta['parent_sha256']=previous['sha256']
    for run in report['runs'][1:3]:
        expect(all(run['session'][k]==v for k,v in meta['suite'].items()),'Wrong client set')
    files=make_sources(*(outer['source/oar/src/'+n].decode('utf-8').replace('\r\n','\n')
                         for n in ('main.cpp','Parsing.cpp')),False)
    for path,body in files.items():
        expect(body.encode()==(SRC/path.replace('.cpp','Discovery.cpp')).read_bytes(),
               'Unmatched source '+path)
        outer['source/oar/src/'+path]=body.encode()
    for path in ('startup/perf/StartupDiscovery.inl','startup/perf/discovery.patch','startup/perf/discovery.py',
                 'startup/perf/compare.py','startup/perf/package.py','startup/perf/analyze.py',
                 'startup/batch/report.py','tests/test_perf.py','tests/Discovery.cpp'):
        outer['source/'+path]=(ROOT/path).read_bytes()
    mod[CLIENT]=data
    for path,body in [('README.md',(HERE/'README.md').read_bytes()),
                      ('manifest.json',(json.dumps(meta,indent=2)+'\n').encode())]:
        outer[path]=mod[PREFIX+path]=body
    expect({n for n in mod if n.lower().endswith('.dll')}==
           {'SKSE/Plugins/'+s+'.dll' for s in ('OpenAnimationReplacer','SkyrimLoadTrace',
                                             'CompassNavigationOverhaul','po3_KeywordItemDistributor')},
           'Extra runtime DLL')
    expect({n for n in outer if n.lower().endswith('.dll')}=={'manual/usvfs_x64.dll'},'Extra manual DLL')
    return outer,mod,meta


def build():
    report=compare()
    expect(report==json.loads(read(OUT/'comparison.json')),'Trial report mismatch')
    expect(report['seconds']['mo_to_menu']['saved']>0 and
           min(report['seconds']['oar_initial']['pairs'])>0,'Unproven improvement')
    outer,mod,meta=collect(report)
    prefix='Startup-Discovery-AE1170-'+meta['suite']['oar'][:8]
    inner=prefix+'-MO2.zip'
    manual=prefix+'-Manual.zip'
    outer[inner]=archive(mod)
    data=archive(outer)
    write_once(DIST/inner,outer[inner])
    write_once(DIST/manual,data)
    meta.update(archive=manual,sha256=digest(data),inner=inner,inner_sha256=digest(outer[inner]))
    (OUT/'package.json').write_text(json.dumps(meta,indent=2)+'\n',encoding='utf-8')
    print(manual,len(data),meta['sha256'],len(outer),len(mod))


if __name__=='__main__':
    build()
