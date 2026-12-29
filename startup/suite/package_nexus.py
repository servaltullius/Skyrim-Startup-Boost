"""Create a local, reversible MO2 test package from a NexusTrial build."""
import argparse
from pathlib import Path

from startup.suite import package_suite as pkg
from startup.suite.nexus_sources import PINS, source_files, fingerprint

VERSION = '1.2.1.7-trial'


PIPELINE = '1.2.1.8-trial'
ORDERED = '1.2.1.9-trial'
BOOST = '1.2.1.10-test.1'
UNIVERSAL = '1.2.1.14-test.4'
TEST6 = '1.2.3.1-test.6'
TEST7 = '1.2.3.2-test.7'
RC1 = '1.2.3.3-rc.1'
RC2 = '1.2.3.4-rc.2'
RC3 = '1.2.3.5-rc.3'
RC4 = '1.2.3.6-rc.4'
RC8 = '1.2.3.8-rc.8'  # RC 5 to RC 7 ship the RC 4 core, and RC 9 ships this one.
RC10 = '1.2.3.9-rc.10'  # RC 11 ships this one too.
RC12 = '1.2.3.11-rc.12'
RC13 = '1.2.3.12-rc.13'
RC14 = '1.2.3.13-rc.14'
RC15 = '1.2.3.14-rc.15'
RC16 = '1.2.3.15-rc.16'
RCS = (RC1, RC2, RC3, RC4, RC8, RC10, RC12, RC13, RC14, RC15, RC16)
RC14_INI = '312D33091D19DE0288167A0C6A58C08B9F480B4115AC44A595CF663DBF290CE8'  # RC14.ini, the first change since Test 7. RC 15 and RC 16 ship it too.
TEST7_INI = '8CBC8B2402DB5076EA5D59B33D4C2A7888B60F72892D9985FE4D6F07F1C45D16'
TEST6_INI = '9DE97CDB021700D6136008A085FC3662B3A909550D86813ACEC521E3D616D733'
TEST6_LICENSE = 'D397CED2B9DB8F2493C47160192D3EAE874D2A8C6A43EAD95BCB4B7696BEAF76'
BUILDS = {
    RC16: '38065A55E31C3F6A39631064EF91985D523489DFD689C3D19775B2B96F15AC26',
    RC15: '65E51797F149A65B6BD1AF4D6BBF2CE0D21AB6BF0CA5C386E8898FF431F7794E',
    RC14: 'FA79998EC99E9C330966186423C6BA12B28F4FF6DE5011128856C1D59EB0B6E2',
    RC13: '4C49DF5A1C6D743C8A5611815E638971C586A98E1A5CB707BC218E7026890DDF',
    RC12: '21458C9D955D3F536C3DDB948D25369EF7874BCC8DA2CE486378405633690A7D',
    RC10: 'F1C39A5E4C7112F13EC9128510398F5F8F3633F92F4F45EE22D6FBC55CCB12FC',
    RC8: 'C4BFAA9B9AD0EA1EB75269AFAE1E2EC78DE8A2273C492F263090930E5833647A',
    RC4: '3F0164C0B5D8483DF49E72FA85A86EA00915664228DBB8C7676A4FE4B759E47A',
    RC3: 'D103C7D1A0AFCB936650173F8785D4BB005203C983BDE2D70405946DAC7A7DD9',
    RC2: '2DC5CF3C03EDBB05D88C81A92D141B889E926D7A1666536502EE53DADEA73DD9',
    RC1: 'B0C824538AD9D0E0FE14383CBA0110F782832529838511E194C7BB211D19A375',
    TEST7: '361717BF3B843CEA0E940FE033C4267BD3361A9F671CE3838148338597847FC1',
    TEST6: 'FC7523F30157D5C67AFD2513D8CAF2F9645AD7BA495B1B5FC0F97062D95CB24C',
    UNIVERSAL: '1D56DBFDF33C3142F87AC63F98A9DD285C7310CCDCC810F57C2E9F79498A0E53',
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
    if version in RCS:
        pkg.require(b'LoaderWindow1' not in dll, 'Unexpected experimental loader window')
    universal = version == UNIVERSAL
    target = dict(runtime=['1.5.97', '1.6.1170'], skse=['2.0.20', '2.2.8']) if universal else {}
    three_runtimes = version in (TEST7, *RCS)
    modern = version == TEST6 or three_runtimes
    config = 'RC14.ini' if version in (RC14, RC15, RC16) else 'Test6.ini' if modern else 'Universal.ini' if universal else 'NexusTrial.ini'
    expected = (pkg.SUITE/config).read_bytes()
    if three_runtimes:
        target = dict(runtime=['1.5.97', '1.6.1170', '1.7.104'], skse=['2.0.20', '2.2.8', '2.3.1'])
        expected = expected.replace(b'1.5.97 and 1.6.1170', b'1.5.97, 1.6.1170 and 1.7.104')
    pkg.require(ini==expected, 'Wrong trial configuration')
    pkg.require(pkg.digest(dll)==BUILDS[version]
                and pkg.digest(ini)==(RC14_INI if version in (RC14, RC15, RC16) else TEST7_INI if three_runtimes else TEST6_INI if version == TEST6 else
                   '147A008B171A45A58A49C24DD7CF5A8E07D7AE028A995C311AC5E79F95FBF23C' if universal else
                   '33D143D7422203973E3948CAD8BD0569EF831AB8B543BC8F5DD0CDBD38D5A493'),
                'Build differs from the pinned pair')
    template = pkg.notices(version)
    date = b'package was linked on 2026-12-15.'
    pkg.require(template.count(date) == 1, 'Link date marker drift')
    notices = template.replace(date, b'package was linked on 2026-12-17.' if universal else b'package was linked on 2026-12-16.')
    if version in (RC15, RC16):
        notices = template.replace(date, b'package was linked on 2026-12-29.')
    elif version == RC14:
        notices = template.replace(date, b'package was linked on 2026-12-27.')
    elif version == RC13:
        notices = template.replace(date, b'package was linked on 2026-12-26.')
    elif version == RC12:
        notices = template.replace(date, b'package was linked on 2026-12-25.')
    elif version == RC10:
        notices = template.replace(date, b'package was linked on 2026-12-24.')
    elif version == RC8:
        notices = template.replace(date, b'package was linked on 2026-12-23.')
    elif version in RCS:
        notices = template.replace(date, b'package was linked on 2026-12-21.')
    elif version == TEST7:
        notices = template.replace(date, b'package was linked on 2026-12-20.')
    elif version == TEST6:
        notices = template.replace(date, b'package was linked on 2026-12-19.')
    notices = notices.replace(b'startup/trace/build-msvc.ps1, startup/BuildRoot.ps1,',
                              b'startup/kid/KidLoops.asm, startup/trace/build-msvc.ps1, startup/BuildRoot.ps1,')
    for key, title in [('loader','FasterSaveAndStartupLoading '+('2.1.0' if version in (RC15, RC16) else '2.0.1')),
                       ('graphics','AsyncShaderStartup 1.0.3')]:
        files = source_files(key)
        pkg.require(fingerprint(files)==PINS[key], 'License or dependency drift')
        text = files['LICENSE.txt'].replace(b'\r\n',b'\n').replace(b'\n',b'\r\n')  # As in every released package.
        notices += b'\n'+title.encode()+b' (integrated modules)\n'+text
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
    if modern:
        readme = {TEST6: 'Test6.md', TEST7: 'Test7.md', RC1: 'RC1.md', RC2: 'RC2.md', RC3: 'RC3.md', RC4: 'RC4.md', RC8: 'RC8.md', RC10: 'RC10.md', RC12: 'RC12.md', RC13: 'RC13.md', RC14: 'RC14.md', RC15: 'RC15.md', RC16: 'RC16.md'}[version]
        document = (pkg.DOCS/readme).read_bytes()
        if three_runtimes:
            document = document.replace(b'\r\n', b'\n')
        entries[pkg.README_ENTRY] = pkg.check_document(document, 'README')
        extra = (pkg.LICENSE_DIR/'Test6-images-and-zlib.txt').read_bytes().replace(b'\r\n', b'\n')
        pkg.require(pkg.digest(extra) == TEST6_LICENSE, 'Test 6 notice drift')
        marker = b'startup/kid/KidLoops.asm,'
        pkg.require(notices.count(marker) == 1, 'Assembly notice drift')
        notices = notices.replace(marker, marker + b' startup/oar/NameScan.asm,')
        start = notices.index(b'None of it is included')
        end = notices.index(b'2. MinHook', start)
        notices = notices[:start] + (
            b'Download the source archive for tag v1.2.3.1-test.6 and\n'
            b'   Boost-Dependencies-1.2.3.1.zip from\n'
            b'   https://github.com/servaltullius/Skyrim-Startup-Boost/releases/tag/v1.2.3.1-test.6\n'
            b'   The dependencies include .local/test6/nanosvg (two headers)\n'
            b'   and .local/test6/zlib (inflate sources and headers for cellz.lib).\n'
            b'   Follow BUILD-BOOST.md and startup/suite/build-test6.ps1.\n'
            b'   Original suite code is GPL-3.0-or-later. Third-party components\n'
            b'   retain their own licenses.\n\n') + notices[end:] + b'\n' + extra
        if three_runtimes:
            notices = notices.replace(b'Download the source archive for tag v1.2.3.1-test.6 and',
                                      b'Use the accompanying Test 7 source and download')
            if version in RCS:
                notices = notices.replace(b'Test 7 source', f'Boost-{version}-Sources.zip'.encode('ascii'))
            notices = notices.replace(b'and startup/suite/build-test6.ps1.',
                                      b'and run startup/suite/build-test6.ps1 with -Runtime170104.')
            if version in (RC15, RC16):  # RC 15 has the first other dependencies since Test 6, and RC 16 uses the same.
                old = (b' and download\n   Boost-Dependencies-1.2.3.1.zip from\n'
                       b'   https://github.com/servaltullius/Skyrim-Startup-Boost/releases/tag/v1.2.3.1-test.6\n')
                pkg.require(notices.count(old) == 1, 'Dependency notice drift')
                notices = notices.replace(old, b' and\n   Boost-Dependencies-1.2.3.14.zip from\n'
                    b'   https://github.com/servaltullius/Skyrim-Startup-Boost/releases/tag/v1.2.3.14-rc.15\n')
        entries[pkg.NOTICES_ENTRY] = pkg.check_document(notices, 'notices')
    if version in (BOOST, UNIVERSAL):
        entries[pkg.README_ENTRY] = pkg.check_document((pkg.DOCS/('Universal.md' if universal else 'Boost.md')).read_bytes(),'README')
        start = notices.index(b'None of it is included')
        end = notices.index(b'2. MinHook',start)
        notices = notices[:start] + b"""The project code and dependencies are available from
   https://github.com/servaltullius/Skyrim-Startup-Boost/releases/tag/v1.2.1.10-test.1
   Download the tagged Source code and Boost-Dependencies-1.2.1.10.zip.
   See BUILD-BOOST.md for the inputs and adapters. Original suite code
   is GPL-3.0-or-later. Third-party components retain their own licenses.

""" + notices[end:]
        if universal:
            old = b'The project code and dependencies are available from'
            marker = b'Download the tagged Source code and Boost-Dependencies-1.2.1.10.zip.'
            pkg.require(notices.count(old) == notices.count(marker) == 1, 'Source notice drift')
            notices = notices.replace(old, b'Download Boost-Dependencies-1.2.1.10.zip from')
            notices = notices.replace(marker,
                b'Use the accompanying Boost-1.2.1.14-Sources.zip for the matching universal code.\n'
                b'   The older AE Test 1 tag alone does not include Test 4 changes.')
        entries[pkg.NOTICES_ENTRY] = pkg.check_document(notices,'notices')
    entries[pkg.MANIFEST_ENTRY] = pkg.manifest(entries,version,**target)
    body = pkg.write_zip(entries)
    checked = pkg.read_archive(body)
    pkg.check_manifest(checked,version,**target)
    pkg.require(checked==entries and pkg.write_zip(checked)==body, 'ZIP round trip')
    return body


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('folder',type=Path)
    mode=parser.add_mutually_exclusive_group()
    mode.add_argument("--pipeline",action="store_true")
    mode.add_argument("--ordered",action="store_true")
    mode.add_argument("--boost",action="store_true")
    mode.add_argument("--test6",action="store_true")
    mode.add_argument("--rc16",action="store_true")
    mode.add_argument("--rc15",action="store_true")
    mode.add_argument("--rc14",action="store_true")
    mode.add_argument("--rc13",action="store_true")
    mode.add_argument("--rc12",action="store_true")
    mode.add_argument("--rc10",action="store_true")
    mode.add_argument("--rc8",action="store_true")
    mode.add_argument("--rc4",action="store_true")
    mode.add_argument("--rc3",action="store_true")
    mode.add_argument("--rc2",action="store_true")
    mode.add_argument("--rc1",action="store_true")
    mode.add_argument("--test7",action="store_true")
    mode.add_argument("--universal",action="store_true")
    args = parser.parse_args()
    version = RC16 if args.rc16 else RC15 if args.rc15 else RC14 if args.rc14 else RC13 if args.rc13 else RC12 if args.rc12 else RC10 if args.rc10 else RC8 if args.rc8 else RC4 if args.rc4 else RC3 if args.rc3 else RC2 if args.rc2 else RC1 if args.rc1 else TEST7 if args.test7 else TEST6 if args.test6 else UNIVERSAL if args.universal else BOOST if args.boost else ORDERED if args.ordered else PIPELINE if args.pipeline else VERSION
    body = assemble(args.folder,version)
    path = pkg.DIST/pkg.archive_name(body,version)
    if args.universal or args.test6 or args.test7 or args.rc1 or args.rc2 or args.rc3 or args.rc4 or args.rc8 or args.rc10 or args.rc12 or args.rc13 or args.rc14 or args.rc15 or args.rc16:
        path = pkg.DIST / f'Skyrim-Startup-Boost-SKSE-{version}-MO2.zip'
    if args.boost:
        path = pkg.DIST / f'Skyrim-Startup-Boost-SKSE-AE1170-{BOOST}-MO2.zip'
    path.parent.mkdir(exist_ok=True,parents=True)
    if not path.exists():
        with path.open('xb') as stream:
            stream.write(body)
    pkg.require(path.read_bytes()==body,'Existing archive drift')
    print(path)
