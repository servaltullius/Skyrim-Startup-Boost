"""Rebuild a private tree from the measured v49 recipe. No live file is patched."""
from pathlib import Path
from hashlib import sha256
import sys

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
sys.path[:0]=[str(ROOT),str(HERE.parent/'ahead')]
from startup.catalog import integrated
from startup.traversal.prepare import edit

WORK=ROOT/'.local/scratch73'


def install():
    if WORK.exists():
        raise ValueError('separate build directory required')
    integrated.WORK=WORK
    integrated.make()
    folder=WORK/'src/usvfs_dll'
    (folder/'Storage.h').write_bytes((HERE/'Storage.h').read_bytes())
    rt=folder/'fast_runtime.h'
    if sha256(rt.read_bytes()).hexdigest()!='9a3c3e88638c363ca8e5f700daf70edc48de16a1deabc0d82778c442a9e2e5cc':
        raise ValueError('canonicalizer drift')
    s=edit(rt.read_text('utf-8'),'''inline bool fastCanonicalizePathW(const wchar_t* inPath, std::wstring& outW,
                                  std::string& outUtf8)''','''inline bool fastCanonicalizePathW(const wchar_t* inPath, std::wstring& outW,
                                  std::string& outUtf8, std::wstring* reusable = nullptr)''')
    s=edit(s,'''  const wchar_t* p = inPath;
  std::wstring joined;''','''  const wchar_t* p = inPath;
  std::wstring emptyJoin;
  auto& joined = reusable ? *reusable : emptyJoin;
  joined.clear();''')
    rt.write_text(s,encoding='utf-8')
    header=folder/'maptracker.h'
    s=edit(header.read_text('utf-8'),'#include "fast_runtime.h"','#include "fast_runtime.h"\n#include "Storage.h"')
    s=edit(s,'''  RedirectionTree::NodePtrT m_FileNode;

public:
  RerouteW() = default;''','''  RedirectionTree::NodePtrT m_FileNode;
  ::startup::pathscratch::Slot* m_slot{};

  void releaseStorage() noexcept {
    if (m_slot) {
      const DWORD saved = GetLastError();
      ::startup::pathscratch::paths.put(m_slot, m_Buffer, m_RealPath, m_RealPathUtf8);
      SetLastError(saved);
    }
  }

public:
  RerouteW() = default;
  ~RerouteW() { releaseStorage(); }''')
    s=edit(s,'m_FileNode(std::move(reference.m_FileNode))',
           'm_FileNode(std::move(reference.m_FileNode)), m_slot(std::exchange(reference.m_slot, nullptr))')
    s=edit(s,'''  RerouteW& operator=(RerouteW&& reference)
  {
    m_Buffer''','''  RerouteW& operator=(RerouteW&& reference)
  {
    if (&reference == this) return *this;
    releaseStorage();
    m_slot = std::exchange(reference.m_slot, nullptr);
    m_Buffer''')
    s=edit(s,'''      bool usedFast =
          !isFastRuntimeDisabled() &&
          fastCanonicalizePathW(inPath, result.m_RealPath, result.m_RealPathUtf8);''','''      namespace scratch = ::startup::pathscratch;
      const auto mode = scratch::paths.mode();
      if (mode != scratch::Mode::off && !inverse && !isFastRuntimeDisabled()) {
        result.m_slot = scratch::paths.take(GetCurrentThreadId(), result.m_Buffer,
          result.m_RealPath, result.m_RealPathUtf8);
      }
      auto* slot = result.m_slot;
      bool usedFast = !isFastRuntimeDisabled() &&
          fastCanonicalizePathW(inPath, result.m_RealPath, result.m_RealPathUtf8,
                                slot ? &slot->joined : nullptr);
      if (slot) {
        auto n = slot->claims.load(std::memory_order_relaxed);
        if (!usedFast) slot->fallback.fetch_add(1,std::memory_order_relaxed);
        if (!slot->joined.empty()) slot->relative.fetch_add(1,std::memory_order_relaxed);
        if (mode == scratch::Mode::compare || n <= 2 || (n & 127u) == 1) {
          const auto saved = GetLastError();
          std::wstring nativeW;
          std::string nativeUtf8;
          const bool reference = fastCanonicalizePathW(inPath, nativeW, nativeUtf8);
          slot->checked.fetch_add(1,std::memory_order_relaxed);
          if (reference != usedFast || nativeW != result.m_RealPath ||
              nativeUtf8 != result.m_RealPathUtf8) {
            scratch::paths.fail(*slot);
          }
          // A comparison always continues with the reference strings.
          usedFast = reference;
          result.m_RealPath = nativeW;
          result.m_RealPathUtf8 = nativeUtf8;
          SetLastError(saved);
        } else slot->stored.fetch_add(1,std::memory_order_relaxed);
      }''')
    s=edit(s,'''      result.m_Buffer = k32DeleteTracker.lookup(result.m_RealPath);
      bool found      = !result.m_Buffer.empty();
      if (found) {''','''      auto deleted = k32DeleteTracker.lookup(result.m_RealPath);
      if (!deleted.empty()) result.m_Buffer = std::move(deleted);
      bool found      = !result.m_Buffer.empty();
      if (found) {''')
    header.write_text(s,encoding='utf-8')
    report=folder/'Report.inl'
    s=edit(report.read_text('utf-8'),'namespace startup::catalog {',r'''#include "Storage.h"
namespace startup::catalog {
inline unsigned storageMode = 0;
inline void beginStorage() {
    auto file=[](LPCWSTR path) {
        const auto attr = GetFileAttributesW(path);
        if(attr==INVALID_FILE_ATTRIBUTES){
            auto e=GetLastError();
            return e==ERROR_FILE_NOT_FOUND || e==ERROR_PATH_NOT_FOUND?0:-1;
        }
        return attr&(FILE_ATTRIBUTE_DIRECTORY|FILE_ATTRIBUTE_REPARSE_POINT)?-1:1;
    };
    auto audit=file(L"Data\\SKSE\\Plugins\\SkyrimStartupStorage.audit");
    auto fast=file(L"Data\\SKSE\\Plugins\\SkyrimStartupStorage.fast");
    storageMode=audit==1 && fast==0?1u:audit==0 && fast==1?2u:0u;
    pathscratch::paths.begin(static_cast<pathscratch::Mode>(storageMode));
}''')
    s=edit(s,'            running().store(session);','            beginStorage();\n            running().store(session);')
    s=edit(s,'''    const auto pid=::GetCurrentProcessId();''','''    const auto pid=::GetCurrentProcessId();
    const auto x=pathscratch::paths.stop();
    log->info("STARTUPSTORE1 {} {} {} {} {} {} {} {} {} {}",
        pid, storageMode, x.claims, x.warm, x.checked, x.different,
        x.stored, x.fallback, x.relative, x.busy);''')
    report.write_text(s,encoding='utf-8')


if __name__=='__main__':
    if sys.argv[1:]==['--verify']:
        integrated.WORK=WORK
        integrated.verify()
    elif not sys.argv[1:]:install()
    else:raise ValueError('arguments')
