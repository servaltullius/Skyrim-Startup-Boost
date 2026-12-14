"""Package only our x64 build, its exact sources, build instructions and licenses."""
import argparse
import hashlib
import json
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo
import pefile

from prepare import HERE, SOURCE, PIN, git

ROOT = HERE.parents[1]
REPORT = ROOT / 'verification/mo2'
DLL = SOURCE / 'lib/usvfs_x64.dll'
BASE = '46A8E02B9CBD61467B7838EA742AD8D8BA048CBAF50F03CAF867665A20790CC1'


def digest(data):
    return hashlib.sha256(data).hexdigest().upper()


def interface(path):
    with pefile.PE(str(path), fast_load=True) as pe:
        pe.parse_data_directories(directories=[0, 1])
        if pe.FILE_HEADER.Machine != 0x8664:
            raise ValueError('Expected x64')
        exports = {(item.ordinal, item.name) for item in pe.DIRECTORY_ENTRY_EXPORT.symbols}
        imports = {item.dll.lower() for item in pe.DIRECTORY_ENTRY_IMPORT}
        return exports, imports


def package(original):
    if git('rev-parse', 'HEAD').strip() != PIN or digest(original.read_bytes()) != BASE:
        raise ValueError('Check the source revision and installed alpha.9')
    exports, imports = interface(original)
    if (exports, imports) != interface(DLL):
        raise ValueError('Export list or set of imported DLLs differs')
    binary_hash = digest(DLL.read_bytes())
    archive = ROOT / 'dist' / f'USVFS-Tree-tkl.1-x64-manual-{binary_hash[:8]}.zip'
    sources = {f'source/usvfs/{rel}': SOURCE/rel for rel in git('ls-files', '-z').split('\0') if rel}
    sources['source/usvfs/src/shared/stock_tree_container.h'] = SOURCE / 'src/shared/stock_tree_container.h'
    files = {**sources, 'manual/usvfs_x64.dll': DLL, 'LICENSE': SOURCE / 'LICENSE',
             'README.md': HERE / 'README.md'}
    for name in ('build.ps1', 'prepare.py', 'inventory.py', 'replay.py', 'Replay.cpp', 'package.py'):
        files['source/startup/mo2/' + name] = HERE / name
    share = ROOT / '.local/vfsBuild/vcpkg_installed/x64-windows-static-md/share'
    for path in share.glob('*/copyright'):
        files['licenses/' + path.parent.name + '/copyright'] = path
    if not any(p.startswith('licenses/') for p in files):
        raise ValueError('Missing vcpkg licenses')
    archive.parent.mkdir(exist_ok=True)
    def check():
        with ZipFile(archive) as z:
            if z.testzip() or sorted(z.namelist()) != sorted(files):
                raise ValueError('Wrong package entries')
            for key, file in files.items():
                if z.read(key) != file.read_bytes():
                    raise ValueError(f'Package mismatch at {key}')
    if not archive.exists():
        with ZipFile(archive, 'x', compression=ZIP_DEFLATED) as z:
            for key, file in sorted(files.items()):
                if not file.resolve().is_relative_to(ROOT) or '..' in Path(key).parts:
                    raise ValueError(key)
                info = ZipInfo(key, (2026,12,12,0,0,0))
                z.writestr(info, file.read_bytes(), compress_type=ZIP_DEFLATED)
    check()
    report = dict(archive=archive.name, sha256=digest(archive.read_bytes()), x64=binary_hash,
                  original=BASE, upstream=PIN, same_named_and_ordinal_exports=len(exports),
                  same_imported_dll_set=True, sources=len(sources), entries=len(files),
                  crc_and_bytes_checked=True)
    (REPORT/'package.json').write_text(json.dumps(report, indent=2)+'\n', encoding='utf8')
    print(report)


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('original', type=Path)
    package(cli.parse_args().original)
