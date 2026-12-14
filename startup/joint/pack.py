"""Make a local manual bundle from the exact files recovered after testing."""
from io import BytesIO
from zipfile import ZipFile, ZipInfo, ZIP_DEFLATED
from pathlib import Path
import json
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from joint.compare import ROOT, TRIAL, OUT, digest, expect, read, paired, references

FILES = {'trace':'SkyrimLoadTrace.dll', 'kid':'po3_KeywordItemDistributor.dll',
         'compass':'CompassNavigationOverhaul.dll', 'usvfs_hash':'usvfs_x64.dll'}
KID = 'KID-StartupIndex-0.1.0-AE1170-MO2-1EEEF028.zip'
KID_SHA = 'A758BEA887146E4EADB4571194550C51FF7BA81434B5183CD9D98D7A43DEDB59'
DIST = ROOT/'dist'


def archive(files):
    out = BytesIO()
    with ZipFile(out, 'w') as z:
        for k, v in sorted(files.items()):
            expect(not k.startswith('/') and '..' not in k.split('/') and '\\' not in k
                   and ':' not in k, 'Unsafe path')
            z.writestr(ZipInfo(k), v, compress_type=ZIP_DEFLATED)
    with ZipFile(BytesIO(out.getvalue())) as z:
        expect(z.testzip() is None and len(z.namelist()) == len(files)
               and all(z.read(k) == v for k, v in files.items()), 'Archive failed verification')
    return out.getvalue()


def pinned(name, sha):
    data = (DIST/name).read_bytes()
    expect(digest(data) == sha, 'Unexpected source package '+name)
    return ZipFile(BytesIO(data))


def recovered(runs):
    paired(runs)
    expect(all(references(runs)['earlier_kid_controls'].values()),
           'Unmatched KID totals or relative order')
    inputs = dict(FILES, trace='before.dll', usvfs_hash='tested.dll')
    binaries = {k:(TRIAL/name).read_bytes() for k, name in inputs.items()}
    for k, data in binaries.items():
        expect(all(digest(data) == r['session'][k] for r in runs[1:3]), 'Wrong '+k)
    expect((ROOT/'build/windows/x64/releasedbg/SkyrimLoadTraceSuite.dll').read_bytes()
           == binaries['trace'], 'Rebuilt SKSE client')
    checks = json.loads(read(OUT/'restoration.json'))
    expect(checks and all(row['matches_start'] for row in checks), 'Restoration incomplete')
    original = {row['file']:row['sha256'] for row in checks}
    for k in ('usvfs_hash', 'kid', 'compass'):
        expect(original[FILES[k]] == runs[0]['session'][k], 'Different reference '+k)
    return binaries


def files(runs):
    dlls = recovered(runs)
    plugin = 'SKSE/Plugins/'
    mod = {plugin+FILES[k]:dlls[k] for k in ('trace', 'kid', 'compass')}
    meta = {label:{k:r['session'][k] for k in FILES}
            for label,r in zip(('stock','suite'),runs[:2])}
    cno = json.loads(read(OUT.parent/'compass/package.json'))
    scan = json.loads(read(OUT.parent/'scan/package.json'))
    with pinned(cno['archive'], cno['sha256']) as z:
        expect(z.read(plugin+FILES['compass']) == dlls['compass'], 'Different CNO')
        mod.update({k:z.read(k) for k in z.namelist() if k.startswith('Docs/')})
    with pinned(KID, KID_SHA) as z:
        expect(z.read(plugin+FILES['kid']) == dlls['kid'], 'Different KID')
        mod['Docs/StartupSuite/KID-Startup-NOTICES.txt'] = z.read(plugin+'KID-Startup-NOTICES.txt')
    with pinned(scan['archive'], scan['sha256']) as z:
        expect(z.read('manual/usvfs_x64.dll') == dlls['usvfs_hash'], 'Different USVFS')
        outer = {k:z.read(k) for k in z.namelist() if k.startswith(('source/', 'licenses/'))
                 or k in ('LICENSE', 'manual/usvfs_x64.dll')}
    for k, v in outer.items():
        if k.startswith('licenses/skse/'):
            mod['Docs/StartupSuite/'+k] = v
    for rel in ('scan/ScanSession.h','scan/ScanTrial.cpp','scan/pack.py','trace/build-msvc.ps1',
                'trace/IniTrial.cpp','trace/IniMiss.h','trace/ini_compare.py',
                'compass/timing.py','compass/build.ps1','compass/dependencies.json',
                'compass/prepare.py','kid/build.ps1','kid/prepare.py','kid/StartupIndex.h',
                'kid/StartupPatterns.h','joint/compare.py','joint/pack.py'):
        outer['source/startup/'+rel] = (ROOT/'startup'/rel).read_bytes()
    for rel in ('test_joint.py','IniMiss.cpp','StartupPatterns.cpp'):
        outer['source/tests/'+rel] = (ROOT/'tests'/rel).read_bytes()
    for name, content in [('README.md',Path(__file__).with_name('README.md').read_bytes()),
                          ('manifest.json',(json.dumps(meta,indent=2)+'\n').encode())]:
        mod['Docs/StartupSuite/'+name] = outer[name] = content
    return mod, outer, meta


def write_once(path, data):
    if not path.exists():
        with path.open('xb') as f:
            f.write(data)
    expect(path.read_bytes() == data, 'Different file already exists '+str(path))


def build():
    report = json.loads(read(OUT/'comparison.json'))
    mod, outer, meta = files(report['runs'])
    prefix = 'Startup-Suite-AE1170-'+meta['suite']['trace'][:8]
    name = prefix+'-MO2.zip'
    outer[name] = archive(mod)
    manual = prefix+'-Manual.zip'
    combined = archive(outer)
    write_once(DIST/name, outer[name])
    write_once(DIST/manual, combined)
    meta.update(archive=manual, sha256=digest(combined), inner=name, inner_sha256=digest(outer[name]))
    (OUT/'package.json').write_text(json.dumps(meta, indent=2)+'\n', encoding='utf-8')
    print(manual, meta['sha256'], len(mod), len(outer))


if __name__ == '__main__':
    build()
