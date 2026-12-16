"""Assemble the private all-on kit. Never deploy to a live instance here."""
import json
from io import BytesIO
from zipfile import ZipFile
from startup.usvfsOptional2p.package import EVIDENCE, ROOT, encode, render_manager, sha, verify
from startup.suite import package_suite as pkg
from startup.suite.package_nexus import BUILDS, ORDERED, assemble as build_core


def assemble(build):
    def read(path):
        return json.loads(path.read_text(encoding='utf8'))

    record = read(EVIDENCE/'package.json')
    launcher = read(EVIDENCE.parents[1]/'mo2native/refresh-always.json')
    core = build_core(build/'nexus6/SkyrimStartup/native/windows/x64/releasedbg',ORDERED)
    pkg.require((build/'dist'/pkg.archive_name(core,ORDERED)).read_bytes()==core,'Core archive drift')
    files = pkg.read_archive(core)
    pkg.check_manifest(files,ORDERED)
    pkg.require(sha(files[pkg.DLL_ENTRY])==BUILDS[ORDERED]
                and files[pkg.INI_ENTRY]==(pkg.SUITE/'NexusTrial.ini').read_bytes(), 'Suite drift')
    body = (build/'dist_opt'/record['archive']).read_bytes()
    pkg.require(sha(body)==record['sha256'], 'Optional archive drift')
    pins = read(EVIDENCE/'identity.json')
    with ZipFile(BytesIO(body)) as archive:
        entries = {'manual/'+n:archive.read('manual/'+n) for n in pins}
    exe = 'ModOrganizer.exe'
    entries['manual/'+exe] = (build/'moAlways/build/modorganizer'/exe).read_bytes()
    pins[exe] = dict(stock=dict(sha256=launcher['stock_sha256']),
                     candidate=dict(sha256=launcher['built_sha256']))
    for name, pair in pins.items():
        pkg.require(sha(entries['manual/'+name])==pair['candidate']['sha256'], 'Drift: '+name)
    entries['Manage.ps1'] = render_manager(pins).replace(b'USVFS-backup-alpha9',b'Startup-backup-252-alpha9')
    entries['Manage.ps1'] = entries['Manage.ps1'].replace(b'#requires -Version 7.0',b'#requires -Version 5.1')
    entries['Setup.ps1'] = (pkg.SUITE/'Setup.ps1').read_bytes()
    entries['Start.cmd'] = (b'@echo off\r\nsetlocal\r\n'
                            b'powershell.exe -NoProfile -STA -File "%~dp0Setup.ps1"\r\n'
                            b'if errorlevel 1 pause\r\n')
    entries['README.md'] = (pkg.SUITE/'docs/Personal.md').read_bytes()
    entries['README-EN.md'] = (pkg.SUITE/'docs/Setup.en.md').read_bytes()
    entries['Install-in-MO2.zip'] = core
    entries['SHA256SUMS'] = ''.join(f'{sha(v)}  {k}\n' for k,v in sorted(entries.items())).encode()
    data = encode(entries)
    verify(data,entries)
    return data


if __name__=='__main__':
    build = ROOT.parent
    data = assemble(build)
    dest = build/'personal'/f'Startup-All-Local-{sha(data)[:10]}.zip'
    dest.parent.mkdir(exist_ok=True)
    if not dest.exists():
        with dest.open('xb') as f:
            f.write(data)
    pkg.require(data==dest.read_bytes(), 'Archive drift')
    print(dest)
