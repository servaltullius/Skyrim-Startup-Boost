import ctypes as c
import sys
from pathlib import Path

def check(dll, runtimes, version):
    lib = c.WinDLL(str(Path(dll).resolve()))
    metadata = (c.c_uint32 * (0x350//4)).in_dll(lib, 'SKSEPlugin_Version')
    assert metadata[1] == version
    assert metadata[0x30c//4:0x34c//4] == runtimes + [0]*(16-len(runtimes))
    query = lib.SKSEPlugin_Query
    query.restype = c.c_bool
    load = lib.SKSEPlugin_Load
    load.restype = c.c_bool
    assert not query(None, None) and not load(None)
    for rv, editor in [(0x01050610,0),(0x01064920,0),(0x01062800,0),(0x01050610,1),(0x01064920,1),(0,0)]:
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
    check(sys.argv[1], [0x01050610, 0x01064920], 0x0102001C)
    check(sys.argv[2], [0x01064920], 0x0102001A)
