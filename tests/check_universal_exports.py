import ctypes as c
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from startup.suite import package_nexus as nexus

def check(dll, runtimes, version):
    lib = c.WinDLL(str(Path(dll).resolve()))
    metadata = (c.c_uint32 * (0x350//4)).in_dll(lib, 'SKSEPlugin_Version')
    assert metadata[1] == version
    assert metadata[0x30c//4:0x34c//4] == runtimes + [0]*(16-len(runtimes))
    if 0x01070680 in runtimes:
        # Address Library V5 support, still explicitly version-locked.
        assert metadata[0x304//4] & 2 and metadata[0x308//4] == 0
    query = lib.SKSEPlugin_Query
    query.restype = c.c_bool
    load = lib.SKSEPlugin_Load
    load.restype = c.c_bool
    assert not query(None, None) and not load(None)
    for rv in (0x01050610, 0x01064920, 0x01070680, 0x01070681, 0x01070630,
               0x010649B0, 0x01062800, 0x010400F0, 0):
        for editor in (0, 1):
            proxy = (c.c_uint32 * 32)(0, rv, 0, editor)
            info = (c.c_uint32 * 8)()
            accept = rv in runtimes and not editor
            assert query(proxy, info) == accept
            if accept:
                assert info[4] == version
            else:
                assert not load(proxy)
    print('PASS metadata, SKSE Query, foreign runtime and editor refusal', Path(dll).name)

def packed(name):
    """SKSE keeps four bits for the last number, so 1.2.4.0 follows 1.2.3.15."""
    major, minor, patch, build = map(int, name.split('-')[0].split('.'))
    assert build < 16, name
    return major << 24 | minor << 16 | patch << 4 | build

if __name__ == '__main__':
    three = [0x01050610, 0x01064920, 0x01070680]
    releases = {'--rc' + name.rsplit('.', 1)[1]: packed(name) for name in nexus.RCS}
    releases['--latest'] = packed(nexus.RCS[-1])
    if sys.argv[1] in releases:
        check(sys.argv[2], three, releases[sys.argv[1]])
    elif sys.argv[1] == '--runtime7':
        check(sys.argv[2], three, 0x01020032)
        check(sys.argv[3], [0x01050610, 0x01064920], 0x01020031)
    elif sys.argv[1].startswith('--'):
        sys.exit(f'Unknown option {sys.argv[1]}. Known: --runtime7 ' + ' '.join(releases))
    else:
        check(sys.argv[1], [0x01050610, 0x01064920], 0x0102001E)
        check(sys.argv[2], [0x01064920], 0x0102001A)
