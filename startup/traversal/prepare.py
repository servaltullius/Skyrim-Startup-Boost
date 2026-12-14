"""Construct an isolated, instrumented copy of the pinned ParallelUSVFS source."""
from pathlib import Path
import subprocess
import sys
import hashlib
import pefile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT))
from startup.scan.prepare import instrument, edit

SOURCE = ROOT / '.local/audit8/ParallelUSVFS'
WORK = ROOT / '.local/traversal17'
REVISION = 'a9296aa996a5cc5df1db85a11a99d13b268a2172'
REFERENCE = '4467c93690048f09eef1db68d005c082c011a238268ccb8ffce756fe33aa343b'


def scoped(s, signature, metric):
    if s.count(signature) != 1:
        raise ValueError(signature)
    start = s.index('\n{', s.index(signature)) + 2
    return s[:start] + '\n  StartupCost::Scope startupTiming(' + metric + ');' + s[start:]


def counts(s):
    s = edit(s, '  m_virtual = VirtualEntryReader(matches, snapshot->statDirtyEpoch);',
             '  m_virtual = VirtualEntryReader(matches);')
    s = s.replace('m_sources.emplace_back(sourcePath);','m_sources.emplace_back( sourcePath );',1)
    native = '    const NTSTATUS result = NtQueryDirectoryFile(\n        source,'
    s = edit(s, native, native.replace('NTSTATUS', 'auto'))
    s = instrument(s, 17)
    s = edit(s, native.replace('NTSTATUS', 'auto'),native)
    s = edit(s, '  m_virtual = VirtualEntryReader(matches);',
             '  m_virtual = VirtualEntryReader(matches, snapshot->statDirtyEpoch);')
    s = edit(s, 'm_sources.emplace_back( sourcePath );',
             '''m_sources.emplace_back(sourcePath);
      if(auto* g=ScanStats::selected()) ++g->v[ScanStats::sources];''')
    s = scoped(s, 'NTSTATUS queryDirectory(const DirectoryQuery& query)', 'StartupCost::listing')
    s = scoped(s, 'RegularSource openRegularSource(HANDLE', 'StartupCost::regular_open')
    s = scoped(s, 'OpenedDirectory openScanDirectory(const', 'StartupCost::mapped_open')
    check = 'context->redirectionTable().physicalWriteStatEpoch() == 0;'
    s = edit(s, check, check+'''
  StartupCost::add(StartupCost::folder_snapshot);
  StartupCost::add(allowCachedStat?StartupCost::ready_stat:StartupCost::disabled_stat);''')
    emit = '      const std::wstring_view name = entry.virtualName;'
    s = edit(s, emit,'      StartupCost::add(StartupCost::synthesized);\n'+emit)
    original = '    const size_t srcIdx = resolveSource(entry);'
    return edit(s, original, '''    StartupCost::add(StartupCost::read_record);
    StartupCost::add(!epochFresh ? StartupCost::expired :
        !canSynth ? StartupCost::no_layout :
        !entry.stat.isValid() ? StartupCost::bad_stat : StartupCost::dirty_target);
''' + original)


def transform(filename, s):
    inc = 'namespace ush = usvfs::shared;' if filename=='kernel32.cpp' else 'using usvfs::UnicodeString;'
    s = edit(s, inc, '#include "../Cost.h"\n' + inc)
    if filename=='directory_scan.cpp':
        return counts(s)
    if filename=='ntdll.cpp':
        s = scoped(s,'NTSTATUS WINAPI usvfs::hook_NtOpenFile(','''isInternalDirectoryIo() ? StartupCost::inner_open :
        ((OpenOptions & FILE_DIRECTORY_FILE) ? StartupCost::open_dir : StartupCost::open_other)''')
        s = scoped(s,'NTSTATUS WINAPI usvfs::hook_NtCreateFile(',
                   '(CreateOptions & FILE_DIRECTORY_FILE) ? StartupCost::create_dir : StartupCost::create_other')
        return scoped(s, 'NTSTATUS WINAPI usvfs::hook_NtClose(', 'StartupCost::close_file')
    return scoped(s, 'HANDLE WINAPI usvfs::hook_FindFirstFileExW(', 'StartupCost::first_file')


def symbols(dll):
    return {x.name.decode('ascii'): x.ordinal for x in
            pefile.PE(str(dll)).DIRECTORY_ENTRY_EXPORT.symbols}


def exports():
    reference = SOURCE / 'lib/usvfs_x64.dll'
    if hashlib.sha256(reference.read_bytes()).hexdigest() != REFERENCE:
        raise ValueError('Unverified reference DLL')
    spec = symbols(reference)
    for name in ('usvfsBeginStartupScanV1','usvfsEndStartupScanV1'):
        spec[name] = max(spec.values())+1
    return spec


def prepare():
    def git(*args):
        return subprocess.check_output(['git','-C',str(SOURCE),*args])
    if git('rev-parse', 'HEAD').decode().strip()!=REVISION or git('status', '--porcelain', '-uno'):
        raise ValueError('Need clean pinned ParallelUSVFS sources')
    def put(relative, data):
        target=WORK/relative
        if not target.resolve().is_relative_to(WORK.resolve()) or WORK.resolve().parent!=(ROOT/'.local').resolve():
            raise ValueError('Unexpected output path')
        if not target.exists() or target.read_bytes()!=data:
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(data)
    base='src/usvfs_dll/'
    spec=exports()
    put(base+'startup.def',('EXPORTS\n'+''.join('    '+n+' @'+str(i)+'\n' for n,i in spec.items())).encode())
    for rel in git('ls-files','-z').decode().strip('\0').split('\0'):
        original = SOURCE/rel
        if not original.resolve().is_relative_to(SOURCE.resolve()) or not original.is_file():
            raise ValueError('Unexpected source path '+rel)
        data=original.read_bytes()
        if rel in [base+'hooks/'+f+'.cpp' for f in ('directory_scan','ntdll','kernel32')]:
            data=transform(original.name,original.read_text(encoding='utf-8')).encode()
        if rel==base+'CMakeLists.txt':
            data+=b'\ntarget_sources(usvfs_dll PRIVATE startup.def)\n'
        put(rel, data)
    put(base+'Cost.h',(HERE/'Cost.h').read_bytes())
    put(base+'ScanStats.h',(HERE/'../scan/ScanStats.h').read_bytes())
    scan=(HERE/'../scan/ScanStats.inl').read_text(encoding='utf8')
    scan=edit(scan,'../ScanStats.h','ScanStats.h')
    scan=edit(scan,'owner.store(result.tid);','StartupCost::begin();\n    owner.store(result.tid);')
    scan=edit(scan,'owner.store(0);','owner.store(0);\n    StartupCost::finish();')
    put(base+'ScanStats.inl',scan.encode())


if __name__=='__main__':
    if sys.argv[1:]==['--verify']:
        dll=WORK/'lib/usvfs_x64.dll'
        if symbols(dll)!=exports():
            raise ValueError('Different dynamic API')
        print('Verified exports',len(symbols(dll)),hashlib.sha256(dll.read_bytes()).hexdigest().upper())
    elif not sys.argv[1:]:
        prepare()
    else:
        raise SystemExit('usage: prepare.py [--verify]')
