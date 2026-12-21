"""Prepare the public Windows fixtures in the disposable CI source archive."""
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from startup.mo2native.prepare import original
from startup.shareddirs import prepare

LOCAL = ROOT / '.local'


def crlf(data):
    return data.replace(b'\r\n', b'\n').replace(b'\n', b'\r\n')


def prepare_sources():
    # The existing checks pin bytes from a Windows checkout.
    mo2 = LOCAL / 'moBuild138/out/modorganizer_super/modorganizer/src'
    for name in ('envfs.h', 'envfs.cpp', 'directoryrefresher.cpp'):
        path = mo2 / name
        path.write_bytes(crlf(path.read_bytes()))
        original(mo2, name)  # verify the pinned MO2 2.5.2 digest

    inventory = ROOT / 'startup/walkcache/Inventory.cpp'
    data = inventory.read_bytes()
    try:
        inventory.write_bytes(crlf(data))
        # catalog() checks its own source pin before generating the header.
        (LOCAL / 'Catalog.inl').write_text(prepare.catalog(), encoding='utf-8')
    finally:
        inventory.write_bytes(data)


def build_fixtures():
    for source, output in (
        ('startup/walkcache/Inventory.cpp', 'Inventory63.exe'),
        ('tests/SharedDirs.cpp', 'SharedDirs-104b.exe'),
        ('tests/DirWatch.cpp', 'DirWatch-104b.exe'),
        ('tests/WatchLifecycle.cpp', 'WatchLifecycle-104b.exe'),
        ('tests/DirExport.cpp', 'DirExport-104.dll'),
    ):
        # Compare the same catalog format, including file attributes, on both sides.
        flags = (['/DINCLUDE_CATALOG_ATTRIBUTES'] if output == 'Inventory63.exe'
                 else ['/DNOMINMAX', '/DWIN32_LEAN_AND_MEAN'])
        if output.endswith('.dll'):
            flags.append('/LD')
        subprocess.run(['cl.exe', '/nologo', '/std:c++20', '/EHsc', '/utf-8', '/MD', '/Od',
                        '/I.', '/I../startup/shareddirs', f'/Fe:{output}', *flags, ROOT / source],
                       cwd=LOCAL, check=True)


if __name__ == '__main__':
    if (ROOT / '.git').exists():
        sys.exit('Use a disposable source archive, as in the CI workflow.')
    prepare_sources()
    build_fixtures()
