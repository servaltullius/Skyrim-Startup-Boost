#pragma once
#include <Windows.h>
#include <algorithm>
#include <array>
#include <atomic>
#include <condition_variable>
#include <cstdint>
#include <deque>
#include <memory>
#include <mutex>
#include <string>
#include <string_view>

namespace startup::suite::LiveWalk {
    // Read hints only. OAR still opens, maps and hashes its own inputs. Never
    // cache names or data across launches, nor resolve a physical mod folder.
    class AnimationRead {
        struct Request {std::string path; DWORD bytes;};
        std::mutex mutex;
        std::condition_variable changed;
        std::deque<Request> requests;
        bool sealed{};
        const ULONGLONG start=GetTickCount64();
        std::uint64_t remaining{};
        std::size_t queued{};
        std::atomic<unsigned> active{},done{};
        std::atomic<std::uint64_t> bytes{},elapsed{};
        std::atomic<bool> cancelled{};
        bool expired() const noexcept {
            return cancelled || GetTickCount64()-start>=22000;
        }
        bool read(const Request& item,void* buffer) const noexcept {
            const auto file=CreateFileA(item.path.c_str(),GENERIC_READ,
                FILE_SHARE_READ|FILE_SHARE_WRITE|FILE_SHARE_DELETE,nullptr,OPEN_EXISTING,
                FILE_FLAG_OPEN_REPARSE_POINT,nullptr);
            if (file==INVALID_HANDLE_VALUE) return false;
            auto left=item.bytes;
            while (left && !expired()) {
                DWORD amount{};
                const auto chunk=left<65536?left:65536u;
                if (!ReadFile(file,buffer,chunk,&amount,nullptr) || amount!=chunk) break;
                left-=chunk;
            }
            CloseHandle(file);
            return !left;
        }
        void run() noexcept {
            try {
                std::array<char,65536> buffer;
                while (!expired()) {
                    Request item;
                    {
                        std::unique_lock guard(mutex);
                        changed.wait(guard,[&]{return sealed || !requests.empty() || cancelled;});
                        if (requests.empty() || cancelled) break;
                        item=std::move(requests.front());
                        requests.pop_front();
                    }
                    if (read(item,buffer.data())) {
                        done.fetch_add(1);
                        bytes.fetch_add(item.bytes);
                    }
                }
            } catch (...) {}
            if (active.fetch_sub(1)==1) elapsed=GetTickCount64()-start;
        }
        using Ptr=std::shared_ptr<AnimationRead>;
        static DWORD WINAPI worker(void* value) noexcept {
            std::unique_ptr<Ptr> keep(static_cast<Ptr*>(value));
            (*keep)->run();
            return 0;
        }
    public:
        static Ptr launch() noexcept {
            MEMORYSTATUSEX memory{sizeof(MEMORYSTATUSEX)};
            if (!GlobalMemoryStatusEx(&memory) || memory.ullAvailPhys<(6ull<<30)) return {};
            Ptr work;
            try {
                work=std::make_shared<AnimationRead>();
                work->remaining=(std::min)(memory.ullAvailPhys/6,2ull<<30);
                for (int i=0;i<3;++i) {
                    auto keep=new Ptr(work);
                    ++work->active;
                    if (auto handle=CreateThread(nullptr,0,worker,keep,0,nullptr)) CloseHandle(handle);
                    else {--work->active;delete keep;}
                }
            } catch (...) {}
            return work && work->active?work:Ptr{};
        }
        static bool folder(std::string_view query) noexcept {
            if (!query.ends_with("\\*") || query.size()>=MAX_PATH) return false;
            unsigned depth{};
            bool found{};
            for (auto offset=query.size()-2;offset;) {
                const auto end=offset;
                while (offset && query[offset-1]!='\\') --offset;
                auto part=query.substr(offset,end-offset);
                if (!part.empty()) {
                    if (part.size()>=9 && !_strnicmp(part.data()+part.size()-9,".mohidden",9)) return false;
                    if (depth>=2 && ((part.size()==21 && !_strnicmp(part.data(),"OpenAnimationReplacer",21)) ||
                        (part.size()==24 && !_strnicmp(part.data(),"DynamicAnimationReplacer",24)))) found=true;
                    ++depth;
                }
                if (offset) --offset;
            }
            return found;
        }
        template<class Rows>
        void submit(const std::string& query,const Rows& rows) noexcept {
            if (expired() || !folder(query)) return;
            try {
                for (const auto& row:rows) {
                    const auto& f=row.value;
                    const std::string_view name(f.cFileName);
                    if (name.size()<=4 || _stricmp(f.cFileName+name.size()-4,".hkx") ||
                        name.find_first_of("\\/:*?")!=name.npos || query.size()+name.size()>=MAX_PATH ||
                        (f.dwFileAttributes&(FILE_ATTRIBUTE_DIRECTORY|FILE_ATTRIBUTE_REPARSE_POINT|
                            FILE_ATTRIBUTE_OFFLINE|FILE_ATTRIBUTE_ENCRYPTED|FILE_ATTRIBUTE_RECALL_ON_DATA_ACCESS|
                            FILE_ATTRIBUTE_RECALL_ON_OPEN)) || f.nFileSizeHigh || !f.nFileSizeLow ||
                        f.nFileSizeLow>8u*1024*1024) continue;
                    auto path=query.substr(0,query.size()-1)+f.cFileName;
                    {
                        std::scoped_lock guard(mutex);
                        if (sealed || queued>=49152 || expired()) return;
                        if (remaining<f.nFileSizeLow) continue;
                        requests.push_back({std::move(path),f.nFileSizeLow});
                        remaining-=f.nFileSizeLow;
                        ++queued;
                    }
                    changed.notify_one();
                }
            } catch (...) {}
        }
        void seal() noexcept {
            {
                std::scoped_lock guard(mutex);
                sealed=true;
            }
            changed.notify_all();
        }
        struct Stats {std::size_t queued,done;std::uint64_t bytes,ms;unsigned pending;};
        Stats stats() {
            std::scoped_lock guard(mutex);
            return {queued,done.load(),bytes.load(),elapsed.load(),active.load()};
        }
        void cancel() noexcept {cancelled=true;seal();}
    };
}
