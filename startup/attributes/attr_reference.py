"""Pin the unpacked image, decode the loose stream callers, optionally replay Phase 3 traces."""
import argparse
from bisect import bisect_right
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import re
from struct import unpack_from

from capstone import Cs, CS_ARCH_X86, CS_MODE_64
from startup.dispatch.analyze import intervals
from startup.stacks.native_coverage import decode, LIB_SHA
from startup.stacks.report import Functions
from startup.suite.compare_trials import load, require
from startup.suite.file_study import EVENT, wall

VERIFY = Path(__file__).resolve().parents[2]/'verification'
ENTRIES = {70164: 0xD171C0, 69981: 0xD0F8E0, 69982: 0xD0FB00, 443429: 0xD10070,
           69987: 0xD100F0, 69988: 0xD101F0, 70026: 0xD11360, 70049: 0xD126B0,
           69839: 0xD0A100, 69914: 0xD0CB30, 69915: 0xD0CC10, 69916: 0xD0CCF0}


def reference(image, library):
    pin = load(VERIFY/'ghidraConnection/connection.json')['reference']
    require(sha256(image.read_bytes()).hexdigest() == pin, 'Unpacked image mismatch')
    data = library.read_bytes()
    require(sha256(data).hexdigest().upper() == LIB_SHA, 'Library mismatch')
    symbols = decode(data)
    fn = Functions(image)
    pe = fn.pe
    base = pe.OPTIONAL_HEADER.ImageBase
    pe.parse_data_directories(directories=[1])
    imports = {i.address-base: i.name for m in pe.DIRECTORY_ENTRY_IMPORT for i in m.imports}
    cs = Cs(CS_ARCH_X86, CS_MODE_64)
    entries, code = {}, {}
    for ident, start in ENTRIES.items():
        require(symbols[ident] == start == fn.resolve(start), 'Entry mismatch')
        blob = pe.get_data(start, fn.ranges[start]-start)
        entries[ident] = dict(start=hex(start), end=hex(fn.ranges[start]), sha256=sha256(blob).hexdigest().upper())
        code.update({i.address: (i.mnemonic, i.op_str) for i in cs.disasm(blob, start)})
    direct = {70164: [], 69981: [], 69982: [], 443429: []}
    targets = {symbols[i]: i for i in direct}
    for section in pe.sections:
        if section.Name.rstrip(b'\0') != b'.text':
            continue
        blob = section.get_data()
        for match in re.finditer(b'[\xe8\xe9]', blob):
            j = match.start()
            if j+5 > len(blob):
                continue
            pc = section.VirtualAddress+j
            dest = pc+5+unpack_from('<i', blob, j+1)[0]
            if dest in targets:
                require(code.get(pc) == ('call', hex(dest)), 'Unexpected branch')
                direct[targets[dest]].append(hex(pc))
    require(direct == {70164: ['0xd0f987', '0xd0fbad', '0xd10087'], 69981: ['0xd101c9'],
                       69982: ['0xd102d3', '0xd11386'], 443429: []}, 'Caller drift')
    tables = {}
    for ident, name, slots in [(237009, 'LocationTree', {3: 69916}), (237015, 'GlobalPaths', {3: 69915}),
                               (237007, 'GlobalLocations', {3: 69914}),
                               (188191, 'LooseFileLocation', {3: 69987, 4: 69988}),
                               (237052, 'LooseFileStream', {11: 70026})]:
        table = symbols[ident]
        locator = pe.get_qword_at_rva(table-8)-base
        rtti = pe.get_string_at_rva(pe.get_dword_at_rva(locator+12)+16)
        require(name.encode() in rtti and b'BSResource' in rtti and all(
            pe.get_qword_at_rva(table+8*k)-base == symbols[v] for k, v in slots.items()), 'RTTI mismatch')
        tables[name] = dict(id=ident, rva=hex(table), slots=slots)
    for ret, name in [(0xD171D6, b'GetFileAttributesExA'), (0xD0F943, b'strcat_s'),
                      (0xD0F95B, b'strcat_s'), (0xD0F973, b'strcat_s')]:
        slot = ret+unpack_from('<i', pe.get_data(ret-4, 4))[0]
        require(code[ret-6][0] == 'call' and imports[slot] == name, 'Import mismatch')
    expected = {0xD171CE: ('xor', 'edx, edx'), 0xD171D6: ('test', 'eax, eax'), 0xD171D8: ('je', '0xd17201'),
                0xD171DF: ('jne', '0xd17201'), 0xD171F6: ('mov', 'qword ptr [rbx], rax'),
                0xD17201: ('xor', 'al, al'), 0xD0F990: ('mov', 'eax, 1'), 0xD0FBC6: ('mov', 'eax, 1')}
    require(all(code[pc] == inst for pc, inst in expected.items()), 'Result or failure branch drift')
    virtual = (0xD0CD34, 0xD0CD61, 0xD0CC96, 0xD0CCBE, 0xD0CBA1)
    require(all(code[pc] == ('call', 'qword ptr [rax + 0x18]') for pc in virtual)
            and 0xD0A26E+unpack_from('<i', pe.get_data(0xD0A26A, 4))[0] == symbols[237009]+24
            and code[0xD0CBB3] == ('jne', '0xd0cb83'), 'Location traversal changed')
    return dict(image=pin, library=LIB_SHA, entries=entries, tables=tables, direct=direct,
                caller_sha256=sha256(pe.get_data(0xD0F97D, 0x1D)).hexdigest().upper(),
                traversal={hex(a): ' '.join(i) for a, i in code.items()
                           if 0xD0CB6D <= a <= 0xD0CBB3 or a in virtual or a == 0xD0A268},
                wrapper={hex(a): ' '.join(i).strip() for a, i in code.items() if fn.resolve(a) == ENTRIES[70164]})


def prior(root, traces, name, expected):
    folder = root/name/'B1'
    pid = load(folder/'session.json')['game_pid']
    obs = load(folder/'arrival.json')
    rows = intervals((folder/'logs/skse64.log').read_bytes(), obs, pid)
    starts = [wall(r['utc_ns']/1e9) for r in rows]
    ends = [a+round(r['observed_ms']*10000) for a, r in zip(starts, rows)]
    data = (traces/f'{pid}.bin').read_bytes()
    require(sha256(data).hexdigest() == expected['trace_sha256'], 'Trace mismatch')
    counts, listeners, prior_errors = Counter(), Counter(), {}
    previous = None
    for a, b, path, flags, tid, image, site, api, ext, error in EVENT.iter_unpack(data):
        if tid != obs['tid'] or a < starts[0] or image or site != 0xD171D6 or api != 2:
            continue
        key = (path, flags)
        if key in prior_errors and prior_errors[key] != error:
            counts['transitions'] += 1
        prior_errors[key] = error
        counts[f'error_{error}'] += 1
        if error in (2, 3):
            counts['misses'] += 1
            i = bisect_right(starts, a)-1
            listeners[rows[i]['plugin'] if b <= ends[i] else 'unassigned'] += 1
            if previous and previous[:2] == (key, error) and a-previous[2] <= 10000:
                counts['adjacent'] += 1
                counts['adjacent_ticks'] += b-a
        previous = key, error, b
    require(counts['misses'] == expected['missing_sites'][0]['calls'], 'Miss count drift')
    return dict(counts=counts, listener_windows=listeners)


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('image', type=Path)
    cli.add_argument('library', type=Path)
    cli.add_argument('--prior', type=Path, nargs=2, metavar=('LOCAL', 'TRACES'))
    args = cli.parse_args()
    result = reference(args.image, args.library)
    if args.prior:
        result['prior'] = {name: prior(*args.prior, name, row['files'])
                           for name, row in load(VERIFY/'suitePhase3/files.json').items()}
    print(json.dumps(result, indent=2))
