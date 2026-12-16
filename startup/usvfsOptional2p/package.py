"""Build and verify a source-inclusive optional archive against local build inputs."""
import argparse
from io import BytesIO
import json
from pathlib import Path
import subprocess
from zipfile import ZipFile, ZipInfo, ZIP_DEFLATED

from startup.usvfsOptional2p.identity import PIN, STOCK, VERSION, compare, sha

HERE = Path(__file__).resolve().parent
EVIDENCE = HERE.parents[1]/'verification/usvfsOptional2p/revision1'
ROOT = Path('G:/skyrim-build/SkyrimStartup/usvfsOptional2p1')
CHANGED = ('include/usvfs/usvfs_version.h', 'src/shared/directory_tree.h',
           'src/shared/tree_container.h', 'src/usvfs_dll/usvfs.cpp')
NOTICES = {'asmjit','boost','cppformat','googletest','qt','spdlog','udis86'}


def render_manager(report):
    manager = (HERE/'Manage.ps1.in').read_text(encoding='ascii')
    for token, key in [('@STOCK@','stock'),('@TRIAL@','candidate')]:
        table = "\n".join(f"    '{n}' = '{report[n][key]['sha256']}'" for n in sorted(report))
        if manager.count(token)!=1:
            raise ValueError('Missing manager pins')
        manager = manager.replace(token,table)
    return manager.encode('ascii')


def inputs(root):
    src = root/'src'

    def git(*args):
        return subprocess.check_output(['git', '-C', src, *args])

    if git('rev-parse', 'HEAD').decode().strip() != PIN:
        raise ValueError('Wrong upstream revision')
    if git('diff', 'HEAD', '--', *CHANGED) != (HERE/'optional.patch').read_bytes():
        raise ValueError('Source differs from reviewed patch')
    if git('diff','--name-only','HEAD').decode().splitlines() != sorted(CHANGED):
        raise ValueError('Unexpected changed paths')
    if git('ls-files', '--others', '--exclude-standard'):
        raise ValueError('Untracked source files')
    for arch in ('x86', 'x64'):
        cache = (root/arch/'CMakeCache.txt').read_text(encoding='utf8')
        if 'OPTIONAL_QA' in cache or 'OPTIONAL_STOCK' in cache:
            raise ValueError('QA build excluded from packaging')
    if {p.name for p in (root/'candidate').iterdir()} != set(STOCK):
        raise ValueError('Expected exactly four release binaries')
    report = compare(root/'installed', root/'candidate')
    if report != json.loads((EVIDENCE/'identity.json').read_text()):
        raise ValueError('Unexpected tested binaries')
    files = {}
    for name in STOCK:
        body = (root/'candidate'/name).read_bytes()
        if body != (src/('lib' if name.endswith('.dll') else 'bin')/name).read_bytes():
            raise ValueError('Build output drift')
        files['manual/'+name] = body
    # Read every tracked upstream file, excluding development build outputs.
    with ZipFile(BytesIO(git('archive','--format=zip',PIN))) as archive:
        for info in archive.infolist():
            if not info.is_dir():
                name = info.filename
                files['source/src/'+name] = (src/name).read_bytes() if name in CHANGED else archive.read(info)
    files['source/build.ps1'] = (HERE/'build.ps1').read_bytes()
    for arch in ('x86','x64'):
        triplet = 'triplets/'+arch+'-windows-static-md.cmake'
        files['source/'+triplet] = (HERE/triplet).read_bytes()
    files['source/optional.patch'] = (HERE/'optional.patch').read_bytes()
    files['README.md'] = (HERE/'README.md').read_bytes()
    files['Manage.ps1'] = render_manager(report)
    files['LICENSE'] = files['source/src/LICENSE']
    if b'END OF TERMS AND CONDITIONS' not in files['LICENSE']:
        raise ValueError('Incomplete license')
    for name in NOTICES:
        path = f'licenses/{name}.txt'
        files[path] = files['source/src/'+path]
    for arch in ('x86','x64'):
        packages = root/arch/'vcpkg_installed'
        required = {'libudis86','asmjit','spdlog','boost-filesystem','boost-interprocess'}
        for path in packages.glob('*/share/*/copyright'):
            if path.parts[-4] == arch+'-windows-static-md':
                required.discard(path.parent.name)
            files[f'licenses/vcpkg/{arch}/'+path.relative_to(packages).as_posix()] = path.read_bytes()
        if required:
            raise ValueError(('Missing dependency notices', arch, sorted(required)))
    for name, content in files.items():
        if name.lower().endswith(('.exe','.dll','.pdb')) and not name.startswith('manual/'):
            raise ValueError(name)
        if not content and name.startswith('licenses/'):
            raise ValueError('Empty notice')
    files['SHA256SUMS'] = ''.join(f'{sha(v)}  {k}\n' for k,v in sorted(files.items())).encode()
    return files


def encode(files):
    data = BytesIO()
    with ZipFile(data, 'w') as archive:
        for name, value in sorted(files.items()):
            info = ZipInfo(name, (2026,12,16,0,0,0))
            info.create_system = 0
            info.external_attr = 32
            archive.writestr(info, value, compress_type=ZIP_DEFLATED, compresslevel=6)
    return data.getvalue()


def verify(data, expected):
    with ZipFile(BytesIO(data)) as archive:
        if archive.namelist() != sorted(expected) or archive.comment:
            raise ValueError('Unexpected archive layout')
        for item in archive.infolist():
            if (item.extra or item.comment or item.external_attr != 32 or item.create_system != 0
                    or archive.read(item) != expected[item.filename]):
                raise ValueError('Member drift: '+item.filename)
    return dict(version=VERSION, upstream=PIN, sha256=sha(data), size=len(data),
                members=len(expected), copyrights=sum(k.endswith('/copyright') for k in expected),
                sources=sum(k.startswith('source/src/') for k in expected),
                binaries={k:sha(v) for k,v in expected.items() if k.startswith('manual/')})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root',type=Path,default=ROOT)
    modes = parser.add_subparsers(dest='action',required=True)
    modes.add_parser('build')
    modes.add_parser('verify').add_argument('archive',type=Path)
    args = parser.parse_args()
    files = inputs(args.root)
    if args.action == 'build':
        raw = encode(files)
        verify(raw,files)
        dest = args.root.parent/'dist_opt'/f'USVFS-Optional-{VERSION}-{sha(raw)[:10]}.zip'
        dest.parent.mkdir(exist_ok=True)
        if not dest.exists():
            with dest.open('xb') as f:
                f.write(raw)
    else:
        dest = args.archive
    report = verify(dest.read_bytes(),files)
    if dest.name != f"USVFS-Optional-{VERSION}-{report['sha256'][:10]}.zip":
        raise ValueError('Filename digest mismatch')
    print(json.dumps(dict(archive=dest.name, **report),indent=2))


if __name__ == '__main__':
    main()
