"""Create a local, reversible MO2 test package from a NexusTrial build."""
import argparse
from pathlib import Path

from startup.suite import package_suite as pkg
from startup.suite.nexus_sources import PINS, source_files, fingerprint

VERSION = '1.2.1.7-trial'


PIPELINE = '1.2.1.8-trial'
ORDERED = '1.2.1.9-trial'
BOOST = '1.2.1.10-test.1'
BUILDS = {
    BOOST: '5A714A4E33A947BFACB4FA367BF071CA6C632FACF40E8471DEAFB960C565EA2A',
    ORDERED: '6BD1A0BC1E09EEFF7BE454B5F0362845A4AF5C426E0DE7F5A4FE861B4D0BB005',
    VERSION: '636AB5F8F7C1A3C230425B17DBE2189EB3986C1FEA3745C2DF8C94A8DC250338',
    PIPELINE: '8FF66A44BA4B679F8B111A628C009882EA1C6F98DE2F5DDEDFB24E9FB31252E3',
}


def assemble(folder, version=VERSION):
    dll = (folder/'ActiveStartupSuite.dll').read_bytes()
    ini = (folder/'ActiveStartupSuite.ini').read_bytes()
    pkg.require(tuple(pkg.pe_exports(dll))==pkg.EXPORTS and not pkg.has_build_path(dll),
                'Unexpected exports or embedded build path')
    pkg.require(not pkg.forbidden_strings(dll) and not pkg.forbidden_strings(ini), 'Unexpected marker')
    pkg.require(ini==(pkg.SUITE/'NexusTrial.ini').read_bytes(), 'Wrong trial configuration')
    pkg.require(pkg.digest(dll)==BUILDS[version]
                and pkg.digest(ini)=='33D143D7422203973E3948CAD8BD0569EF831AB8B543BC8F5DD0CDBD38D5A493',
                'Build differs from the game-tested pair')
    notices = pkg.notices(version).replace(b'package was linked on 2026-12-15.',
                                           b'package was linked on 2026-12-16.')
    notices = notices.replace(b'startup/trace/build-msvc.ps1, startup/BuildRoot.ps1,',
                              b'startup/kid/KidLoops.asm, startup/trace/build-msvc.ps1, startup/BuildRoot.ps1,')
    for key, title in [('loader','FasterSaveAndStartupLoading 2.0.1'),
                       ('graphics','AsyncShaderStartup 1.0.3')]:
        files = source_files(key)
        pkg.require(fingerprint(files)==PINS[key], 'License or dependency drift')
        notices += b'\n'+title.encode()+b' (integrated modules)\n'+files['LICENSE.txt']
    entries = {pkg.DLL_ENTRY:dll, pkg.INI_ENTRY:ini,
               pkg.README_ENTRY:pkg.check_document((pkg.DOCS/'NexusTrial.md').read_bytes(),'README'),
               pkg.NOTICES_ENTRY:pkg.check_document(notices,'notices')}
    if version==ORDERED:
        entries[pkg.README_ENTRY] = pkg.check_document(
            entries[pkg.README_ENTRY].replace(b'1.2.1.7',b'1.2.1.9'),'README')
    if version==PIPELINE:
        entries[pkg.README_ENTRY] = pkg.check_document(
            entries[pkg.README_ENTRY].replace(b'1.2.1.7',b'1.2.1.8')+
            b'\nPipeline trial: early ESM prefetch and 4 ms idle wait. Revert to 1.2.1.7 to disable both.\n','README')
    if version == BOOST:
        entries[pkg.README_ENTRY] = pkg.check_document((pkg.DOCS/'Boost.md').read_bytes(),'README')
        start = notices.index(b'None of it is included')
        end = notices.index(b'2. MinHook',start)
        notices = notices[:start] + b"""The project code and dependencies are available from
   https://github.com/servaltullius/Skyrim-Startup-Boost/releases/tag/v1.2.1.10-test.1
   Download the tagged Source code and Boost-Dependencies-1.2.1.10.zip.
   See BUILD-BOOST.md for the inputs and adapters. Original suite code
   is GPL-3.0-or-later. Third-party components retain their own licenses.

""" + notices[end:]
        entries[pkg.NOTICES_ENTRY] = pkg.check_document(notices,'notices')
    entries[pkg.MANIFEST_ENTRY] = pkg.manifest(entries,version)
    body = pkg.write_zip(entries)
    checked = pkg.read_archive(body)
    pkg.check_manifest(checked,version)
    pkg.require(checked==entries and pkg.write_zip(checked)==body, 'ZIP round trip')
    return body


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('folder',type=Path)
    mode=parser.add_mutually_exclusive_group()
    mode.add_argument("--pipeline",action="store_true")
    mode.add_argument("--ordered",action="store_true")
    mode.add_argument("--boost",action="store_true")
    args = parser.parse_args()
    version = BOOST if args.boost else ORDERED if args.ordered else PIPELINE if args.pipeline else VERSION
    body = assemble(args.folder,version)
    path = pkg.DIST/pkg.archive_name(body,version)
    if args.boost:
        path = pkg.DIST / f'Skyrim-Startup-Boost-SKSE-AE1170-{BOOST}-MO2.zip'
    path.parent.mkdir(exist_ok=True,parents=True)
    if not path.exists():
        with path.open('xb') as stream:
            stream.write(body)
    pkg.require(path.read_bytes()==body,'Existing archive drift')
    print(path)
