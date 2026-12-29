import ctypes as c
import sys
from pathlib import Path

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

if __name__ == '__main__':
    if sys.argv[1] == '--rc16':
        check(sys.argv[2], [0x01050610, 0x01064920, 0x01070680], 0x0102003F)
    elif sys.argv[1] == '--rc15':
        check(sys.argv[2], [0x01050610, 0x01064920, 0x01070680], 0x0102003E)
    elif sys.argv[1] == '--rc14':
        check(sys.argv[2], [0x01050610, 0x01064920, 0x01070680], 0x0102003D)
    elif sys.argv[1] == '--rc13':
        check(sys.argv[2], [0x01050610, 0x01064920, 0x01070680], 0x0102003C)
    elif sys.argv[1] == '--rc12':
        check(sys.argv[2], [0x01050610, 0x01064920, 0x01070680], 0x0102003B)
    elif sys.argv[1] == '--rc10':
        check(sys.argv[2], [0x01050610, 0x01064920, 0x01070680], 0x01020039)
    elif sys.argv[1] == '--rc8':
        check(sys.argv[2], [0x01050610, 0x01064920, 0x01070680], 0x01020038)
    elif sys.argv[1] == '--rc4':
        check(sys.argv[2], [0x01050610, 0x01064920, 0x01070680], 0x01020036)
    elif sys.argv[1] == '--rc3':
        check(sys.argv[2], [0x01050610, 0x01064920, 0x01070680], 0x01020035)
    elif sys.argv[1] == '--rc2':
        check(sys.argv[2], [0x01050610, 0x01064920, 0x01070680], 0x01020034)
    elif sys.argv[1] == '--rc1':
        check(sys.argv[2], [0x01050610, 0x01064920, 0x01070680], 0x01020033)
    elif sys.argv[1] == '--runtime7':
        check(sys.argv[2], [0x01050610, 0x01064920, 0x01070680], 0x01020032)
        check(sys.argv[3], [0x01050610, 0x01064920], 0x01020031)
    else:
        check(sys.argv[1], [0x01050610, 0x01064920], 0x0102001E)
        check(sys.argv[2], [0x01064920], 0x0102001A)
