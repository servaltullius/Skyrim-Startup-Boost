"""Validate installed alpha.9, public ABI and the VS 2022 + app-local runtime floor."""
import json
from pathlib import Path
import sys
import pefile

from startup.usvfsOptional.identity import BASE, PIN, STOCK, sha, inspect

ORIGINAL_2P = BASE + '-opt.2p'
VERSION = ORIGINAL_2P + '.1'
REDIST = Path('C:/Program Files/Microsoft Visual Studio/2022/Community/VC/Redist/MSVC/14.44.35112')
TOOLS = Path('G:/TAKEALOOK/TOOLS')


def symbols(pe):
    pe.parse_data_directories(directories=[1, 13])
    result = set()
    for table in ('DIRECTORY_ENTRY_IMPORT', 'DIRECTORY_ENTRY_DELAY_IMPORT'):
        for lib in getattr(pe, table, []):
            dll = lib.dll.decode('ascii').lower()
            if dll.startswith(('msvc','vcruntime','concrt','api-ms-win-crt','ucrt','vccorlib')):
                for entry in lib.imports:
                    result.add((dll, entry.name.decode('ascii') if entry.name else '#'+str(entry.ordinal)))
    if ('msvcp140.dll' not in dict(result) or 'vcruntime140.dll' not in dict(result)):
        raise ValueError('Missing runtime imports')
    return result


def runtime(path, arch):
    data = path.read_bytes()
    pe = pefile.PE(data=data, fast_load=True)
    pe.parse_data_directories(directories=[0, 2])
    info = pe.VS_FIXEDFILEINFO[0]
    version = [n for w in (info.FileVersionMS, info.FileVersionLS) for n in (w>>16, w&65535)]
    if version[:2] != [14,44] or pe.FILE_HEADER.Machine != (0x8664 if arch=='x64' else 0x14c):
        raise ValueError('Wrong runtime: '+str(path))
    return ({s.name.decode('ascii') for s in pe.DIRECTORY_ENTRY_EXPORT.symbols if s.name},
            dict(version='.'.join(map(str,version)),sha256=sha(data)))


def linker(pe):
    return pe.OPTIONAL_HEADER.MajorLinkerVersion, pe.OPTIONAL_HEADER.MinorLinkerVersion


def check_imports(old, new, arch):
    # Require a subset of all installed imports, including the OS-provided UCRT.
    added = new - old
    if added:
        raise ValueError('Unexpected CRT/STL imports: '+str(sorted(added)))
    checks = {}
    paths = {'v143':REDIST/arch/'Microsoft.VC143.CRT'}
    if arch == 'x64':
        paths.update({k:TOOLS/k for k in ('PG Patcher','SSE-AT')})
    for provider, path in paths.items():
        checks[provider] = {}
        for dll in sorted({d for d,_ in new if not d.startswith(('api-ms-win-crt','ucrt'))}):
            exports, meta = runtime(path/dll,arch)
            required = {name for d,name in new if d==dll}
            if required - exports:
                raise ValueError((provider,dll,sorted(required - exports)))
            checks[provider][dll] = dict(meta, checked=len(required), missing=0)
    return dict(added=sorted(map(list,added)), removed=sorted(map(list,old-new)), checked=checks)


def compare(original, candidate):
    result = {}
    for name, expected in STOCK.items():
        stock = (original/name).read_bytes()
        if sha(stock) != expected:
            raise ValueError(name+' stock drift')
        rows, imports, exports = {}, [], []
        for key,data,version in [('stock',stock,BASE),('candidate',(candidate/name).read_bytes(),VERSION)]:
            export, row = inspect(data,name,version)
            pe = pefile.PE(data=data, fast_load=True)
            if linker(pe) != (14,44):
                raise ValueError(name+' linker drift: '+str(linker(pe)))
            subsystem = pe.OPTIONAL_HEADER.Subsystem
            if imports and subsystem != rows['stock']['subsystem']:
                raise ValueError(name+' subsystem drift')
            required = symbols(pe)
            imports.append(required)
            exports.append(export)
            rows[key] = dict(row,subsystem=subsystem,linker='14.44',imports_sha256=sha(json.dumps(sorted(required)).encode()),
                             imports={d:sum(x==d for x,_ in required) for d in sorted(dict(required))})
        if exports[0] != exports[1]:
            raise ValueError(name+' export drift')
        rows['runtime'] = check_imports(*imports,'x64' if 'x64' in name else 'x86')
        result[name] = rows
    return result


if __name__ == '__main__':
    report = compare(Path(sys.argv[1]),Path(sys.argv[2]))
    Path(sys.argv[3]).write_text(json.dumps(report,indent=2)+'\n',encoding='utf8')
    print('PASS linker 14.44, CRT/STL symbols, exports and ordinals')
