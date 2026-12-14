"""Add a read-only inventory export to a private copy of the v89 USVFS build."""
from pathlib import Path
import hashlib
import sys

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
sys.path.insert(0,str(ROOT))
from startup.branches import prepare as branches
from startup.traversal import prepare as base
from startup.traversal.prepare import edit

WORK=ROOT/'.local/dirshare104b'
PINS={'bulk_scan.h':'879226881C35663B7518115C3A78C3628C2AB93C3E143C11B06AF488FFC94FE0',
      'mo2_252_accel.cpp':'3281E08F93D87279D2302672B0A1FF9EEFB2F2985D73821D392A667F8BF2CE91',
      'Inventory.cpp':'5376B8810A6FADECB11BDA6C08F59D998FE2069ACF5A50E2231D5DDCAFBE752A'}


def pinned(path):
    if hashlib.sha256(path.read_bytes()).hexdigest().upper()!=PINS[path.name]:
        raise ValueError('unexpected file '+path.name)
    return path.read_text('utf8')


def catalog():
    # Keep the original serializer, profile parser, physical path and thread pool.
    s=pinned(HERE.parent/'walkcache/Inventory.cpp')
    s=s[s.index('#include <Windows.h>'):s.index('        std::cout<<')]
    s=edit(s,'namespace {','''#define INCLUDE_CATALOG_ATTRIBUTES
namespace startup::inventory {
using Dir=::usvfs::bulk::ScannedDir;
struct Result {
    std::uint64_t files,dirs,enabled,reused;
    std::array<unsigned char,32> stamp;
};
static_assert(sizeof(Result)==64);''')
    s=edit(s,'    std::uint64_t size{};','    std::uint64_t size{};\n    const Dir* source{};')
    s=edit(s,'void scan(','#include "Collect.inl"\nvoid scan(')
    s=edit(s,'unsigned depth=0) {','unsigned depth,const Dir* cached) {')
    s=edit(s,'    WIN32_FIND_DATAW data{};','''    if(cached){
        collect(*cached,level,groups,items);
    }else{
    WIN32_FIND_DATAW data{};''')
    s=edit(s,'    std::sort(items.begin()', '    }\n    std::sort(items.begin()')
    s=edit(s,'next,out,d,groups,depth+1);','next,out,d,groups,depth+1,entry.source);')
    s=edit(s,'} // namespace\n\nint wmain(int argc,wchar_t** argv) {\n    try{\n        const auto start=Clock::now();',
           'template<class Lookup>\nResult build(int argc,LPCWSTR const* argv,const Lookup& lookup) {')
    s=edit(s,'        std::atomic_bool failed{};','        std::atomic_bool failed{};\n        std::atomic_size_t reused{};')
    s=edit(s,'                    scan(base,Level::Base,scratch,digests[i],groups);',
           '''                    const Dir* source=i>0 && i+1<bases.size()?lookup(base):nullptr;
                    if(source)reused.fetch_add(1,std::memory_order_relaxed);
                    scan(base,Level::Base,scratch,digests[i],groups,0,source);''')
    return s+'''        return {files,dirs,bases.size()-2,reused.load(),stamp};
}
} // namespace startup::inventory
#undef INCLUDE_CATALOG_ATTRIBUTES
'''


def scan_header(s):
    s=edit(s,'  bool hasInverseFiles = false;','  bool hasInverseFiles = false;\n  bool inventoryOk = true;')
    for match in ('if (depth >= kMaxScanDepth) {','if (cycle) {',
                  'if (skipDirFast(nameU8, skipDirs)) {','if (skipSuffixFast(nameU8, skipSuffixes)) {'):
        s=edit(s,match,match+'\n    out.inventoryOk = false;')
    return edit(s,'    return depth > 0;', '    out.inventoryOk = false;\n    return depth > 0;')


def accel(s):
    s=edit(s,'namespace usvfs::mo2accel\n{','#include "inventory104/Watch.h"\n#include "inventory104/Catalog.inl"\n\nnamespace usvfs::mo2accel\n{')
    s=edit(s,'void runMo2BackgroundPreScan(','#include "inventory104/Snapshot.inl"\n\nvoid runMo2BackgroundPreScan(')
    s=edit(s,'  struct LocalScannedMod\n','  directoryWatch.begin(modsDir);\n  struct LocalScannedMod\n')
    s=edit(s,'    ::SetEvent(g_mo2PreScanDoneEvent);\n  }\n  return 0;', '''    ::SetEvent(g_mo2PreScanDoneEvent);
  }
  if (g_mo2PreScanReady.load(std::memory_order_acquire)) {
    ::startup::dirs::Watch::retain(snapshotAvailable);
    if (!g_processDetaching.load(std::memory_order_acquire) &&
        !g_mo2PreScanConsumed.load(std::memory_order_acquire)) {
      ::AcquireSRWLockExclusive(&g_preScanSrwLock);
      directoryWatch.reset();
      ::ReleaseSRWLockExclusive(&g_preScanSrwLock);
    }
  }
  return 0;''')
    s=edit(s,'  local.swap(g_mo2PreScannedMods);','  directoryWatch.reset();\n  local.swap(g_mo2PreScannedMods);')
    return edit(s,'}  // namespace usvfs::mo2accel','''extern "C" DWORD WINAPI usvfsStartupInventoryV1(
    DWORD argc,LPCWSTR const* argv,DWORD bytes,void* result) noexcept {
  return snapshotInventory(argc,argv,bytes,result);
}
}  // namespace usvfs::mo2accel''')


def build():
    if WORK.exists() or WORK.is_symlink():raise ValueError('need new target')
    branches.WORK=WORK
    branches.build()
    folder=WORK/'src/usvfs_dll'
    for name,patch in [('bulk_scan.h',scan_header),('mo2_252_accel.cpp',accel)]:
        path=folder/name
        path.write_text(patch(pinned(path)),encoding='utf8')
    own=folder/'inventory104'
    own.mkdir()
    (own/'Catalog.inl').write_text(catalog(),encoding='utf8')
    for name in ('Watch.h','Collect.inl','Snapshot.inl'):
        (own/name).write_bytes((HERE/name).read_bytes())
    spec=folder/'startup.def'
    with spec.open('a',encoding='ascii') as f:f.write('\n    usvfsStartupInventoryV1 @119\n')


def verify():
    dll=WORK/'lib/usvfs_x64.dll'
    if base.symbols(dll)!={**base.exports(),'usvfsStartupBulkV1':117,'usvfsStartupViewV2':118,
                           'usvfsStartupInventoryV1':119}:
        raise ValueError('interface')
    print(hashlib.sha256(dll.read_bytes()).hexdigest().upper())


if __name__=='__main__':
    if sys.argv[1:]==['--verify']:verify()
    elif not sys.argv[1:]:build()
    else:raise ValueError('usage')
