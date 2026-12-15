"""Cross-check the unpacked AE 1170 loop and two archived 1.2.0.15 request streams offline."""
import argparse
from collections import Counter
from functools import reduce
from hashlib import sha256
import json
from pathlib import Path
import re
from struct import unpack_from

from startup.stacks.native_coverage import LIB_SHA, decode
from startup.stacks.report import Functions
from startup.suite.compare_trials import load, require
from startup.walkcache.compare_overlap import SEARCH, Request

VERIFICATION = Path(__file__).resolve().parents[2]/'verification'


def reference(image, library):
    pin = load(VERIFICATION/'ghidraConnection/connection.json')['reference']
    require(sha256(image.read_bytes()).hexdigest() == pin, 'Expected the unpacked reference')
    data = library.read_bytes()
    require(sha256(data).hexdigest().upper() == LIB_SHA, 'Address Library mismatch')
    symbols = decode(data)
    functions = Functions(image)
    pe = functions.pe
    pe.parse_data_directories(directories=[1])
    entries = {13958: 0x1C6D40, 13753: 0x1B96E0, 36553: 0x642BD0, 36601: 0x648CD0, 52125: 0x942CB0}
    require(all(symbols[k] == v and v in functions.ranges for k, v in entries.items()), 'Entry mismatch')
    sections = [(s.VirtualAddress, s.get_data()) for s in pe.sections if s.Name.rstrip(b'\0') == b'.text']

    def calls(target):
        return [m.start()+base for base, code in sections for m in re.finditer(b'\xe8', code) if m.start()+5 <= len(code)
                and m.start()+base+5+unpack_from('<i', code, m.start()+1)[0] == target]

    require(calls(entries[13958]) == [0x1B984F] and calls(entries[13753]) == [0x642F11, 0x6492FC, 0x942CFF],
            'Direct references changed')
    require([functions.resolve(x) for x in calls(entries[13753])] == [entries[k] for k in (36553, 36601, 52125)],
            'Caller boundary mismatch')
    iat = {x.address-pe.OPTIONAL_HEADER.ImageBase: x.name for mod in pe.DIRECTORY_ENTRY_IMPORT for x in mod.imports}
    for ret, name in ((0x1C6DB7, b'FindFirstFileA'), (0x1C6DC6, b'FindClose')):
        require(iat[ret+unpack_from('<i', pe.get_data(ret-4, 4))[0]] == name, 'Import mismatch')
    return dict(image=pin, library=LIB_SHA, entries={k: hex(v) for k, v in entries.items()},
                loop_sha256=sha256(pe.get_data(0x1C6D40, 0xD9)).hexdigest().upper(),
                caller_sha256=sha256(pe.get_data(0x1B984F, 13)).hexdigest().upper(),
                direct_calls={k: list(map(hex, calls(entries[k]))) for k in (13958, 13753)})


def fingerprint(items):
    return reduce(lambda h, n: ((h ^ n)*1099511628211) & (2**64-1), items, 14695981039346656037)


def prior(folder, run):
    archive = load(VERIFICATION/'suitePhase3/overlap.json')[run]
    end = archive['end']
    data = (folder/f"Overlap15-{end['begin']}.bin").read_bytes()
    require(sha256(data).hexdigest() == archive['trace_sha256'], 'Changed prior trace')
    rows = [Request(*r) for r in SEARCH.iter_unpack(data[:end['files']*SEARCH.size])]
    require(all(x.error == 2 and x.cwd == 1 and x.tid == end['loader'] for x in rows), 'Changed search')
    counts = Counter(x.raw for x in rows)
    return dict(digest=fingerprint(x.raw for x in rows), calls=len(rows), distinct=len(counts),
                adjacent=sum(a.raw == b.raw for a, b in zip(rows, rows[1:])),
                base_master_count=counts[fingerprint(b'Skyrim.esm')], peak=max(counts.values()))


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    for field in ('image', 'library', 'traces'):
        cli.add_argument(field, type=Path)
    args = cli.parse_args()
    result = reference(args.image, args.library)
    result['prior'] = {run: prior(args.traces, run) for run in ('Run2', 'Run3')}
    print(json.dumps(result, indent=2))
