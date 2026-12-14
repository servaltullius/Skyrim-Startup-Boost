"""Build the verified USVFS feature set with link-time optimization, separately."""
from pathlib import Path
import argparse
import hashlib
import sys
import pefile

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from startup.branches import prepare as reference

LOCAL = ROOT / '.local'
WORK = LOCAL / 'whole93'
BASE = LOCAL / 'branches89'


def sources(folder):
    return {str(f.relative_to(folder)): hashlib.sha256(f.read_bytes()).hexdigest()
            for sub in ('src', 'include', 'cmake') for f in (folder/sub).rglob('*') if f.is_file()}


def identical():
    data = sources(BASE)
    if not data or data != sources(WORK) or (BASE/'CMakeLists.txt').read_bytes() != (WORK/'CMakeLists.txt').read_bytes():
        raise ValueError('USVFS source mismatch')
    return len(data)


def metadata(file):
    with pefile.PE(str(file), fast_load=True) as pe:
        pe.parse_data_directories(directories=[0, 1, 13])
        return {'machine': pe.FILE_HEADER.Machine, 'characteristics': pe.OPTIONAL_HEADER.DllCharacteristics,
                'subsystem': pe.OPTIONAL_HEADER.Subsystem,
                'dependencies': sorted(entry.dll.decode('ascii').lower()
                                       for table in ('DIRECTORY_ENTRY_IMPORT', 'DIRECTORY_ENTRY_DELAY_IMPORT')
                                       for entry in getattr(pe, table, [])),
                'exports': {e.name: e.ordinal for e in pe.DIRECTORY_ENTRY_EXPORT.symbols}}


def verify():
    n = identical()
    reference.scratch.integrated.WORK = WORK
    reference.scratch.integrated.verify()
    before = metadata(BASE/'lib/usvfs_x64.dll')
    after = metadata(WORK/'lib/usvfs_x64.dll')
    for k, v in before.items():
        if v != after[k]:
            raise ValueError('USVFS binary mismatch in ' + k)
    rules = (LOCAL/'build93/build.ninja').read_text(encoding='utf8')
    for need in ('/GL', '/LTCG', '/Ob3', '/Gw', '/Zc:inline'):
        if need not in rules:
            raise ValueError('missing compiler option ' + need)
    print('source files', n, 'exports', len(before['exports']), 'imports', len(before['dependencies']))


if __name__ == '__main__':
    p = argparse.ArgumentParser()
    p.add_argument('--verify', action='store_true')
    if p.parse_args().verify:
        verify()
    else:
        reference.WORK = WORK
        reference.build()
        print('source files', identical())
