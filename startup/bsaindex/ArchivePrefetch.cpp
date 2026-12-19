#include "PCH.h"
#include "ArchivePages.h"
#include "../suite/SuiteModules.h"
#include <chrono>
#include <ShlObj.h>
#include <winioctl.h>
#include <atomic>
#include <array>
#include <set>
#include <string>

namespace startup::suite::ArchivePrefetch {
    namespace {
        using namespace startup::archive;
        struct Progress {
            std::size_t listed{}, matched{}, parsed{}, tablePages{}, hints{}, failed{};
            ULONGLONG ms{};
            std::size_t embedded{}, entries{}, embeddedHints{}, embeddedTables{};
            PageReads reads{};
            ULONG priority{};
            std::chrono::steady_clock::duration readTime{};
            bool cancelled{}, error{}, complete{}, limited{};
        };
        std::atomic_bool submitted{}, cancelled{}, done{};
        // Like started, initialized once before the worker is submitted.
        bool requestReads{}, includeEmbedded{};
        Progress result{};
        ULONGLONG started{};
        bool stop() {
            return cancelled.load(std::memory_order_relaxed) || GetTickCount64()-started>=20000;
        }
        struct Handle {
            HANDLE h{};
            explicit Handle(HANDLE x): h(x) {}
            Handle(const Handle&)=delete;
            explicit operator bool() const { return h && h!=INVALID_HANDLE_VALUE; }
            ~Handle() { if (*this) CloseHandle(h); }
        };
        struct Search {
            HANDLE h;
            ~Search() { if (h!=INVALID_HANDLE_VALUE) FindClose(h); }
        };
        struct Mapping {
            void* data;
            ~Mapping(){ if (data) UnmapViewOfFile(data); }
        };
        constexpr DWORD share=FILE_SHARE_READ|FILE_SHARE_WRITE|FILE_SHARE_DELETE;
        constexpr DWORD skip=FILE_ATTRIBUTE_DIRECTORY|FILE_ATTRIBUTE_OFFLINE|FILE_ATTRIBUTE_REPARSE_POINT|
                             FILE_ATTRIBUTE_RECALL_ON_DATA_ACCESS|FILE_ATTRIBUTE_RECALL_ON_OPEN;
        struct Device { DWORD serial{}; bool checked{}, solid{}; };
        using Devices=std::array<Device,26>;
        bool localSSD(HANDLE file, DWORD serial, Devices& devices) {
            wchar_t name[2048]{};
            const auto n=GetFinalPathNameByHandleW(file,name,static_cast<DWORD>(std::size(name)),FILE_NAME_OPENED);
            if (name[4]>=L'a' && name[4]<=L'z') name[4]-=L'a'-L'A';
            if (n<7 || n>=std::size(name) || std::wstring_view(name,4)!=L"\\\\?\\" ||
                name[4] < L'A' || name[4] > L'Z' || name[5]!=L':' || name[6]!=L'\\') return false;
            auto& state=devices[name[4]-L'A'];
            if (state.checked) return state.solid && serial==state.serial;
            state.checked=true;
            wchar_t root[]=L"A:\\", path[]=L"\\\\.\\A:";
            root[0]=path[4]=name[4];
            // Reject a virtual path that names a drive other than the
            // volume behind this open file (including nested mount points).
            if (GetDriveTypeW(root)!=DRIVE_FIXED ||
                !GetVolumeInformationW(root,nullptr,0,&state.serial,nullptr,nullptr,nullptr,0)) return false;
            Handle drive(CreateFileW(path,0,share,nullptr,OPEN_EXISTING,0,nullptr));
            STORAGE_PROPERTY_QUERY q{};
            q.PropertyId=StorageDeviceSeekPenaltyProperty;
            q.QueryType=PropertyStandardQuery;
            DEVICE_SEEK_PENALTY_DESCRIPTOR desc{};
            DWORD used{};
            if (!drive || !DeviceIoControl(drive.h,IOCTL_STORAGE_QUERY_PROPERTY,&q,sizeof(q),&desc,
                sizeof(desc),&used,nullptr) || used<sizeof(desc) || desc.Size<sizeof(desc) ||
                desc.IncursSeekPenalty) return false;
            state.solid=true;
            return serial==state.serial;
        }

        struct CaseLess {
            bool operator()(const std::wstring& a,const std::wstring& b) const {
                return CompareStringOrdinal(a.data(),int(a.size()),b.data(),int(b.size()),TRUE)==CSTR_LESS_THAN;
            }
        };
        using Names=std::set<std::wstring,CaseLess>;
        // Names are only a filter. Open only leaves independently enumerated
        // in the game's virtual Data directory, never a path from a list.
        void plugins(Names& names, const std::wstring& list, bool active) {
            Handle h(CreateFileW(list.c_str(),GENERIC_READ,share,nullptr,OPEN_EXISTING,FILE_FLAG_SEQUENTIAL_SCAN,nullptr));
            LARGE_INTEGER size{};
            if (!h || !GetFileSizeEx(h.h,&size) || size.QuadPart<=0 || size.QuadPart>2*1024*1024) return;
            std::string entries(std::size_t(size.QuadPart),'\0');
            DWORD count{};
            if (!ReadFile(h.h,entries.data(),DWORD(entries.size()),&count,nullptr) || count!=entries.size()) return;
            std::string_view text(entries);
            if (text.starts_with("\xef\xbb\xbf")) text.remove_prefix(3);
            while (!text.empty() && names.size()<16384 && !stop()) {
                const auto pos=text.find('\n');
                auto line=text.substr(0,pos);
                text.remove_prefix(pos==text.npos ? text.size() : pos+1);
                if (line.ends_with('\r')) line.remove_suffix(1);
                if (active) {
                    if (!line.starts_with('*')) continue;
                    line.remove_prefix(1);
                }
                if (line.empty() || line.size()>1024 || line[0]=='#' || line.find('\0')!=line.npos) continue;
                wchar_t buf[1024];
                const int n=MultiByteToWideChar(CP_UTF8,MB_ERR_INVALID_CHARS,line.data(),int(line.size()),buf,1024);
                if (n<=4 || (CompareStringOrdinal(buf+n-4,4,L".esm",4,TRUE)!=CSTR_EQUAL &&
                    CompareStringOrdinal(buf+n-4,4,L".esp",4,TRUE)!=CSTR_EQUAL &&
                    CompareStringOrdinal(buf+n-4,4,L".esl",4,TRUE)!=CSTR_EQUAL)) continue;
                std::wstring stem(buf,n-4);
                names.emplace(stem+L".bsa");
                names.emplace(stem+L" - Textures.bsa");
            }
        }

        void confirmReads(HANDLE file, std::span<const std::uint32_t> targets,
                          DWORD size, Progress& stats) {
            if (!requestReads || stats.reads.failed || stop()) return;
            MEMORYSTATUSEX memory{sizeof(memory)};
            if (!GlobalMemoryStatusEx(&memory) || memory.ullAvailPhys<(4ull<<30)) {
                stats.reads.failed=true;
                return;
            }
            std::array<std::uint8_t,page> scratch;
            const auto start=std::chrono::steady_clock::now();
            // Stop admitting reads independently of the remaining OS hints.
            // A synchronous read already in progress can overrun the deadline.
            const auto expired=[&] {
                const auto elapsed=stats.readTime+(std::chrono::steady_clock::now()-start);
                return !stats.reads.allow(static_cast<std::uint64_t>(
                    std::chrono::duration_cast<std::chrono::microseconds>(elapsed).count()));
            };
            stats.reads.confirm(targets,size,[&]{return stop() || expired();},
                                [&](std::uint64_t offset,std::size_t length) {
                LARGE_INTEGER to{};
                to.QuadPart=static_cast<LONGLONG>(offset);
                DWORD got{};
                if (!SetFilePointerEx(file,to,nullptr,FILE_BEGIN) ||
                    !ReadFile(file,scratch.data(),static_cast<DWORD>(length),&got,nullptr)) return DWORD{};
                return got;
            });
            stats.readTime+=std::chrono::steady_clock::now()-start;
            stats.reads.allow(static_cast<std::uint64_t>(
                std::chrono::duration_cast<std::chrono::microseconds>(stats.readTime).count()));
        }

        bool archiveFile(const std::wstring& path, Progress& stats, Devices& devices) {
            Handle file(CreateFileW(path.c_str(),GENERIC_READ,share,nullptr,OPEN_EXISTING,
                                    FILE_FLAG_OPEN_REPARSE_POINT,nullptr));
            BY_HANDLE_FILE_INFORMATION before{},after{};
            if (!file || !GetFileInformationByHandle(file.h,&before) || (before.dwFileAttributes&skip) ||
                before.nFileSizeHigh || before.nFileSizeLow<headerBytes ||
                !localSSD(file.h,before.dwVolumeSerialNumber,devices) || stop()) return false;
            const auto size=before.nFileSizeLow;
            std::vector<std::uint8_t> b(headerBytes);
            DWORD got{};
            if (!ReadFile(file.h,b.data(),DWORD(b.size()),&got,nullptr) || got!=b.size()) return false;
            const auto info=Table::parse(b,size,includeEmbedded);
            if (!info.end) return false;
            if (pages(info.end)>pageLimit-stats.tablePages-stats.hints) {
                stats.limited=true;
                return false;
            }
            stats.tablePages+=pages(info.end);
            b.resize(info.end);
            for (std::size_t pos=headerBytes;pos<b.size();) {
                const auto bytes=DWORD((std::min)(b.size()-pos,std::size_t(1024*1024)));
                if (stop() || !ReadFile(file.h,b.data()+pos,bytes,&got,nullptr) || got!=bytes) return false;
                pos+=got;
            }
            std::vector<std::uint32_t> targets;
            if (!compressedPages(b,size,targets,stop,includeEmbedded) || !GetFileInformationByHandle(file.h,&after) ||
                before.dwVolumeSerialNumber!=after.dwVolumeSerialNumber ||
                before.nFileIndexHigh!=after.nFileIndexHigh || before.nFileIndexLow!=after.nFileIndexLow ||
                size!=after.nFileSizeLow || after.nFileSizeHigh ||
                CompareFileTime(&before.ftLastWriteTime,&after.ftLastWriteTime)!=0) return false;
            ++stats.parsed;
            if (info.embedded) {
                ++stats.embedded;
                stats.entries+=info.entries;
                stats.embeddedTables+=pages(info.end);
            }
            if (targets.empty() || stop()) return true;
            Handle mapping(CreateFileMappingW(file.h,nullptr,PAGE_READONLY,0,0,nullptr));
            if (!mapping) return false;
            Mapping view{MapViewOfFile(mapping.h,FILE_MAP_READ,0,0,size)};
            if (!view.data) return false;
            std::array<WIN32_MEMORY_RANGE_ENTRY,512> batch{};
            for (std::size_t i=0;i<targets.size() && !stop();) {
                const auto count=(std::min)({targets.size()-i,batch.size(),pageLimit-stats.tablePages-stats.hints});
                if (!count) { stats.limited=true; break; }
                for (std::size_t j=0; j<count; ++j) {
                    const auto off=page*targets[i+j];
                    batch[j]={static_cast<std::uint8_t*>(view.data)+off,(std::min)(page,size-off)};
                }
                stats.hints+=count;
                if (!PrefetchVirtualMemory(GetCurrentProcess(),count,batch.data(),0)) return false;
                if (info.embedded) stats.embeddedHints+=count;
                confirmReads(file.h,std::span(targets).subspan(i,count),size,stats);
                i+=count;
            }
            return true;
        }

        void scan(Progress& stats) {
            Names names{L"Update.bsa",L"Dawnguard.bsa",L"HearthFires.bsa",L"Dragonborn.bsa"};
            wchar_t local[MAX_PATH]{};
            if (SUCCEEDED(SHGetFolderPathW(nullptr,CSIDL_LOCAL_APPDATA,nullptr,SHGFP_TYPE_CURRENT,local)))
                plugins(names,std::wstring(local)+L"\\Skyrim Special Edition\\plugins.txt",true);
            std::wstring game(32768,L'\0');
            const auto length=GetModuleFileNameW(nullptr,game.data(),DWORD(game.size()));
            if (!length || length>=game.size()) { stats.error=true; return; }
            game.resize(length);
            const auto slash=game.rfind(L'\\');
            if (slash==game.npos) { stats.error=true; return; }
            game.resize(slash+1);
            plugins(names,game+L"Skyrim.ccc",false);
            const auto data=game+L"Data\\";
            Devices devices{};
            WIN32_FIND_DATAW item{};
            if (stop()) return;
            Search search{FindFirstFileExW((data+L"*.bsa").c_str(),FindExInfoBasic,&item,FindExSearchNameMatch,nullptr,0)};
            if (search.h==INVALID_HANDLE_VALUE) { stats.error=true; return; }
            do {
                if (stop() || stats.limited || stats.hints+stats.tablePages>=pageLimit || stats.listed>=16384)
                    return;
                ++stats.listed;
                std::wstring leaf(item.cFileName);
                if (item.dwFileAttributes&skip || leaf.find_first_of(L"\\/:")!=leaf.npos ||
                    (!names.contains(leaf) && !leaf.starts_with(L"Skyrim - "))) continue;
                ++stats.matched;
                if (!archiveFile(data+leaf,stats,devices)) ++stats.failed;
            } while (FindNextFileW(search.h,&item));
            if (GetLastError()!=ERROR_NO_MORE_FILES) stats.error=true;
            stats.complete=!stats.limited && !stats.error && !stop();
        }
        void CALLBACK worker(PTP_CALLBACK_INSTANCE instance, void* context) noexcept {
            // No game objects, logging or handles are shared with the main thread.
            FreeLibraryWhenCallbackReturns(instance,static_cast<HMODULE>(context));
            Progress stats{};
            if (requestReads) {
                MEMORY_PRIORITY_INFORMATION info{};
                if (GetThreadInformation(GetCurrentThread(),ThreadMemoryPriority,&info,sizeof(info)))
                    stats.priority=info.MemoryPriority;
                if (stats.priority!=MEMORY_PRIORITY_NORMAL) stats.reads.failed=true;
            }
            try { scan(stats); } catch (...) { stats.error=true; }
            stats.cancelled=stop();
            stats.ms=GetTickCount64()-started;
            result=stats;
            done.store(true,std::memory_order_release);
        }
    }

    void start() {
        if (!GetModuleHandleW(L"PGLite.dll") || submitted.exchange(true)) return;
        MEMORYSTATUSEX memory{sizeof(memory)};
        SYSTEM_INFO sys{};
        GetSystemInfo(&sys);
        HMODULE self{};
        if (sys.dwPageSize!=page || !GlobalMemoryStatusEx(&memory) || memory.ullAvailPhys<(4ull<<30) ||
            !GetModuleHandleExW(GET_MODULE_HANDLE_EX_FLAG_FROM_ADDRESS,reinterpret_cast<LPCWSTR>(&worker),&self)) {
            SKSE::log::info("BSA_PREFETCH skipped=environment");
            return;
        }
        requestReads=settings().readArchivePages;
        includeEmbedded=settings().embeddedHeaders;
        started=GetTickCount64();
        if (!TrySubmitThreadpoolCallback(worker,self,nullptr)) {
            FreeLibrary(self);
            SKSE::log::warn("BSA_PREFETCH skipped=queue");
            return;
        }
        SKSE::log::info("BSA_PREFETCH submitted=1");
    }
    void cancel() { cancelled.store(true,std::memory_order_relaxed); }
    void finish() {
        cancel();
        if (!started) return;
        if (!done.load(std::memory_order_acquire)) {
            SKSE::log::warn("BSA_PREFETCH pending_at_menu=1");
            return;
        }
        if (includeEmbedded) SKSE::log::info("BSA_EMBEDDED archives={} entries={} hints={} tables={}",
            result.embedded,result.entries,result.embeddedHints,result.embeddedTables);
        if (requestReads) SKSE::log::info("BSA_READ pages={} bytes={} us={} priority={} failed={}",
            result.reads.count,result.reads.bytes,
            std::chrono::duration_cast<std::chrono::microseconds>(result.readTime).count(),result.priority,result.reads.failed);
        SKSE::log::info("BSA_RESULT visible={} matched={} parsed={} skipped={} tables={} hints={} ms={} cancelled={} error={} complete={}",
            result.listed,result.matched,result.parsed,result.failed,result.tablePages,result.hints,result.ms,
            result.cancelled,result.error,result.complete && !result.cancelled && !result.error);
    }
}
