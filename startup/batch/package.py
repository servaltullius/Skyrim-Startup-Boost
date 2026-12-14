"""Package exactly the tested clients. Do not place either audit client in the mod."""
from pathlib import Path
from io import BytesIO
from zipfile import ZipFile
from subprocess import check_output
import json
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parents[0]))
from batch.report import TRIAL, OUT, ROOT, LABELS, compare, digest, expect, read
from joint.pack import archive, pinned, write_once, DIST

OAR = 'OpenAnimationReplacer.dll'
SRC = ROOT/'.local/oar'
BUILD = ROOT/'.local/oarOut'
PREFIX = 'SKSE/Plugins/'
REV = 'db3cf0b552c273fb9140a6ecca296e5e88717dfa'


def git(folder,*args):
    return check_output(['git','-C',str(folder),*args])


def inputs():
    common=SRC/'extern/CommonLibSSE'
    vr=common/'extern/openvr'
    expect((SRC/'src/StartupBatch.h').read_bytes()==(HERE/'StartupBatch.h').read_bytes(),
           'Unexpected header')
    delta=git(SRC,'diff','--no-ext-diff','--binary','--','src')
    expect(delta==(HERE/'oar.patch').read_bytes(),'Unexpected OAR source diff')
    entries={}
    for folder,prefix,commit in ((SRC,'',REV),
            (common,'extern/CommonLibSSE/','539d4ce50969e8d23f4d507a7bc3dd955a4de93f'),
            (vr,'extern/CommonLibSSE/extern/openvr/','ebdea152f8aac77e9a6db29682b81d762159df7e')):
        expect(git(folder,'rev-parse','HEAD').decode().strip()==commit,'Different upstream')
        if folder!=SRC:
            expect(not git(folder,'diff','HEAD','--name-only'),'Changed dependency')
        for n in git(folder,'ls-files','-z').decode().split('\0'):
            if not n or not (folder/n).is_file():
                continue
            if folder==vr and not (n.startswith('headers/') or n=='LICENSE'):
                continue
            if folder==common and '/' in n and n.split('/')[0] not in ('src','include','cmake'):
                continue
            if n.startswith('.github/'):
                continue
            entries['source/oar/'+prefix+n]=(folder/n).read_bytes()
    entries['source/oar/src/StartupBatch.h']=(HERE/'StartupBatch.h').read_bytes()
    for name in ('oar.patch','StartupBatch.h','build.ps1','audit.py','report.py','package.py'):
        entries['source/startup/batch/'+name]=(HERE/name).read_bytes()
    for rel in ('startup/trace/SpellCheck.cpp','startup/trace/spell_check.py','startup/trace/metrics.py',
                'startup/trace/build-msvc.ps1','tests/test_batch.py','tests/OARBatch.cpp'):
        entries['source/'+rel]=(ROOT/rel).read_bytes()
    return entries


def notices():
    names={'COPYING':SRC/'COPYING','EXCEPTIONS':SRC/'EXCEPTIONS',
           'CommonLibSSE.txt':SRC/'extern/CommonLibSSE/LICENSE',
           'OpenVR.txt':SRC/'extern/CommonLibSSE/extern/openvr/LICENSE'}
    for f in (BUILD/'vcpkg_installed/x64-windows-static-md/share').glob('*/copyright'):
        names[f.parent.name+'.txt']=f
    expect(len(names)>15,'Missing notices')
    return {'Docs/OARBatch/licenses/'+k:v.read_bytes() for k,v in names.items()}


def prepare(report):
    prev=json.loads(read(OUT.parent/'joint/package.json'))
    sar=json.loads(read(OUT.parent/'io/package.json'))
    with pinned(prev['archive'],prev['sha256']) as base:
        outer={k:base.read(k) for k in base.namelist() if k not in ('README.md','manifest.json',prev['inner'])}
        buf=base.read(prev['inner'])
        expect(digest(buf)==prev['inner_sha256'],'Different nested archive')
        with ZipFile(BytesIO(buf)) as z:
            mod={k:z.read(k) for k in z.namelist() if k not in
                 ('Docs/StartupSuite/README.md','Docs/StartupSuite/manifest.json')}
    checks=json.loads(read(OUT/'restoration.json'))
    expect(len(checks)>=21 and all(r['matches_start'] for r in checks),'Restoration evidence missing')
    original={r['file']:r['sha256'] for r in checks}
    data=(TRIAL/OAR).read_bytes()
    rules=(TRIAL/'verified-sky/spell/SpellAbsorptionRework/SpellAbsorptionRework.ini').read_bytes()
    expect(data==(BUILD/'src'/OAR).read_bytes(),'Measured OAR DLL changed')
    expect(digest((TRIAL/'shadow-oar.dll').read_bytes())==report['shadow_dll']!=digest(data),
           'Wrong shadow DLL')
    with pinned(sar['archive'],sar['sha256']) as tested:
        expect(tested.read(sar['entry'])==rules,'Unexpected override')
    mod[PREFIX+OAR]=data
    mod[sar['entry']]=rules
    mod.update(notices())
    meta={k:prev[k] for k in ('stock','suite')}
    meta['stock'].update(oar=original[OAR],sar=original['SpellAbsorptionRework.ini'])
    meta['suite'].update(oar=digest(data),sar=digest(rules))
    meta.update(upstream=REV,sky_patcher=original['SkyPatcher.dll'])
    for r in report['runs'][1:3]:
        expect(all(r['session'][k]==v for k,v in meta['suite'].items()),'Unverified build')
    expect({k for k in mod if k.startswith(PREFIX)}=={PREFIX+n for n in
           ('SkyrimLoadTrace.dll','CompassNavigationOverhaul.dll','po3_KeywordItemDistributor.dll',
            OAR)}|{sar['entry']},'Unexpected runtime content')
    outer.update(inputs())
    for k,b in [('README.md',(HERE/'README.md').read_bytes()),
                ('manifest.json',(json.dumps(meta,indent=2)+'\n').encode())]:
        outer[k]=mod['Docs/StartupSuite/'+k]=b
    return outer,mod,meta


def build():
    report=compare([TRIAL/n for n in LABELS])
    expect(report==json.loads(read(OUT/'comparison.json')),'Different run evidence')
    outer,mod,meta=prepare(report)
    prefix='Startup-Batch-AE1170-'+meta['suite']['oar'][:8]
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
