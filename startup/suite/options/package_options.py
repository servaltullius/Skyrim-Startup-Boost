"""Assemble the three offline manager packages from prepared inputs."""
import argparse
import io
from pathlib import Path
import zipfile

from startup.suite import package_suite as pkg
from startup.suite.options import package_universal
from startup.suite.package_nexus import BOOST

OPTIONS = Path(__file__).parent
KINDS = ('Full', 'USVFS', 'MO2')
DEPENDENCIES = (('MO2', 'MO2-Refresh-Sources-B431433C54.zip'),
                ('USVFS', 'USVFS-2P.1-Sources-CDA6FB205B.zip'))
MANAGER_DOCS = ('Boost.cs', 'build_options.py', 'qa.ps1', 'package_options.py')


def assemble(kind, managers, sources, docs, core_name, core, *, test5=False):
    files = {
        'BoostManager.exe': (managers / kind / 'BoostManager.exe').read_bytes(),
        'README.md': (docs / 'Options.md').read_bytes(),
        'Docs/NOTICE.md': (sources / 'NOTICE.md').read_bytes(),
        'Docs/LICENSE.txt': Path('LICENSE').read_bytes(),
        'Docs/Manager/Pins.cs': (managers / kind / 'Pins.cs').read_bytes(),
    }
    if kind == 'Full':
        files[core_name] = core
    for dep, tag in DEPENDENCIES:
        if kind in ('Full', dep):
            files[f'Docs/{dep}-LICENSE.txt'] = (sources / f'{dep}-LICENSE.txt').read_bytes()
            with zipfile.ZipFile(sources / tag) as archive:
                for name in archive.namelist():
                    if name.startswith(('licenses/', 'notices/')) and not name.endswith('/'):
                        files[f'Docs/{dep}/{name}'] = archive.read(name)
    for name in MANAGER_DOCS + (('originals.json', 'package_universal.py') if test5 else ()):
        files[f'Docs/Manager/{name}'] = (docs / name).read_bytes()
    files['SHA256.txt'] = ''.join(pkg.digest(b) + '  ' + n + '\n' for n, b in sorted(files.items())).encode()
    pkg.require(len(set(n.lower() for n in files)) == len(files), 'Duplicate ZIP path')
    for name, body in files.items():
        pkg.require(not Path(name).is_absolute() and '..' not in Path(name).parts
                    and not name.lower().endswith(('.pdb', '.dll', '.bat', '.cmd', '.lnk')), name)
        for encoding in ('ascii', 'utf-16le'):
            prefix = 'c:' + chr(92) + 'users' + chr(92)
            pkg.require(prefix.encode(encoding) not in body.lower().replace(
                (prefix + '[username]').encode(encoding), b''), name)
    archive = pkg.write_zip(files)
    with zipfile.ZipFile(io.BytesIO(archive)) as z:
        pkg.require(z.testzip() is None and {n: z.read(n) for n in z.namelist()} == files,
                    'Option ZIP mismatch')
    return archive, len(files), max(map(len, files))


def package(managers, out, sources, core_path, *, test5=False):
    core = core_path.read_bytes()
    if test5:
        package_universal.check_core(core)
    else:
        pkg.require(pkg.digest(core) ==
                    'A892B0E49D00F6A8B1AA65116C8776BF75159AA80522AE3BF298E9EF3233F695',
                    'Unverified Test 1 core')
        pkg.check_manifest(pkg.read_archive(core), BOOST)
    out.mkdir(parents=True, exist_ok=True)
    for kind in KINDS:
        archive, entries, longest = assemble(kind, managers, sources, OPTIONS if test5 else managers,
                                             core_path.name, core, test5=test5)
        name = f'Boost-{kind}-Test{5 if test5 else 1}.zip'
        (out / name).write_bytes(archive)
        print(name, entries, longest, pkg.digest(archive))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('managers', type=Path, help='folder containing the three manager builds')
    parser.add_argument('--test5-core', type=Path, help='verified Test 4 universal MO2 ZIP for Test 5')
    parser.add_argument('--sources', type=Path, help='existing option source and license folder')
    parser.add_argument('--out', type=Path, help='output folder for the three ZIPs')
    args = parser.parse_args()
    if args.test5_core and not (args.sources and args.out):
        parser.error('--test5-core requires --sources and --out')
    core = args.test5_core or args.managers.parents[1] / 'dist' / f'Skyrim-Startup-Boost-SKSE-AE1170-{BOOST}-MO2.zip'
    package(args.managers, args.out or args.managers, args.sources or args.managers / 'sources',
            core, test5=args.test5_core is not None)
