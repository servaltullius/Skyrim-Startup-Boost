"""Strict comparison with the four installed alpha.9 files (pefile)."""
import hashlib
import json
from pathlib import Path
import sys

import pefile

STOCK = {
    'usvfs_proxy_x64.exe': '996622D4DEA22E8CD9EA0437B63942BB70D2567FACCC9ED47462ABDD2D929E94',
    'usvfs_proxy_x86.exe': '7393C8F90C9F492A4E249CB5A5BFBD8EA5AC83AB24435C8C0EB3CC8D2C0EDBA3',
    'usvfs_x64.dll': '46A8E02B9CBD61467B7838EA742AD8D8BA048CBAF50F03CAF867665A20790CC1',
    'usvfs_x86.dll': '39A60B09340E10A68E9AE57F68C0715AAF356B72B2F13D0618D9F311CE633060'
}
BASE = '0.5.7.2-pr99-alpha.9'
VERSION = BASE + '-opt.2b'
PIN = '5f803d57295c6e485ca094e225b4bc03ab18d48a'


def sha(data):
    return hashlib.sha256(data).hexdigest().upper()


def inspect(data, name, version):
    pe = pefile.PE(data=data, fast_load=True)
    pe.parse_data_directories(directories=[0, 2])
    machine = pe.FILE_HEADER.Machine
    if machine != (0x8664 if 'x64' in name else 0x14c) or pe.is_dll() != name.endswith('.dll'):
        raise ValueError(name + ' wrong machine/type')
    exports = sorted((s.ordinal, s.name.decode('ascii') if s.name else None)
                     for s in getattr(getattr(pe, 'DIRECTORY_ENTRY_EXPORT', None), 'symbols', []))
    if len(exports) != (132 if name.endswith('.dll') else 0):
        raise ValueError(name + ' export count')
    versions = [table.entries[b'FileVersion'].decode() for block in pe.FileInfo for entry in block
                for table in getattr(entry, 'StringTable', [])]
    if versions != [version]:
        raise ValueError((name, versions))
    return exports, dict(sha256=sha(data), machine=hex(machine), version=version, count=len(exports),
                         exports_sha256=sha(json.dumps(exports).encode()))


def compare(original, candidate):
    result = {}
    for name, expected in STOCK.items():
        old = (original/name).read_bytes()
        if sha(old) != expected:
            raise ValueError(name + ' stock drift')
        before, stock = inspect(old, name, BASE)
        after, new = inspect((candidate/name).read_bytes(), name, VERSION)
        if before != after:
            raise ValueError(name + ' ordinal or name drift')
        result[name] = dict(stock=stock, candidate=new)
    return result


if __name__ == '__main__':
    report = compare(Path(sys.argv[1]), Path(sys.argv[2]))
    Path(sys.argv[3]).write_text(json.dumps(report, indent=2)+'\n', encoding='utf8')
    print('PASS all export names and ordinals')
