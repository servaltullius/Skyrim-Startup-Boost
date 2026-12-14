#pragma once
#include "Hints.h"
#include <Windows.h>
#include <chrono>
#include <filesystem>
#include <mutex>
#include <thread>

namespace startup::inflate {
using Time=std::chrono::steady_clock;
namespace fs=std::filesystem;
struct Handle {
    HANDLE value;
    explicit Handle(const fs::path& p) : value(CreateFileW(p.c_str(),GENERIC_READ,
        FILE_SHARE_READ|FILE_SHARE_WRITE|FILE_SHARE_DELETE,nullptr,OPEN_EXISTING,
        FILE_FLAG_SEQUENTIAL_SCAN|FILE_FLAG_OPEN_REPARSE_POINT,nullptr)){}
    Handle(const Handle&)=delete;
    ~Handle(){if(value!=INVALID_HANDLE_VALUE)CloseHandle(value);}
    U32 length() const noexcept {
        BY_HANDLE_FILE_INFORMATION info{};
        if(value==INVALID_HANDLE_VALUE || GetFileType(value)!=FILE_TYPE_DISK ||
           !GetFileInformationByHandle(value,&info) ||
           info.dwFileAttributes&(FILE_ATTRIBUTE_REPARSE_POINT|FILE_ATTRIBUTE_DIRECTORY) ||
           info.nFileSizeHigh || info.nFileSizeLow>=(512u<<20))return 0;
        return info.nFileSizeLow;
    }
    bool read(unsigned char* dst,U32 bytes,const std::atomic_bool& stop) const noexcept {
        while(bytes && !stop.load(std::memory_order_relaxed)) {
            DWORD n{},ask=std::min(bytes,4u<<20);
            if(!ReadFile(value,dst,ask,&n,nullptr)||n!=ask)return false;
            dst+=n;
            bytes-=n;
        }
        return bytes==0;
    }
};

inline Count micros(Time::time_point t) noexcept {
    return static_cast<Count>(std::chrono::duration_cast<std::chrono::microseconds>(Time::now()-t).count());
}
inline bool plugin(const fs::path& file) {
    auto e=file.extension().wstring();
    for(auto& c:e)if(c>=L'A'&&c<=L'Z')c+=L'a'-L'A';
    return e==L".esp"||e==L".esl"||e==L".esm";
}
struct WorkReport {
    Count files{},bytes{},skipped{},us{};
    Summary summary{};
    U32 error{};
};
class Worker {
    // The game owns none of this data. Stop never waits for filesystem I/O.
    std::atomic<std::shared_ptr<const Index>> ready;
    std::mutex gate;
    WorkReport report{};
    std::atomic_bool stopped{};
public:
    Hints hints;
    std::shared_ptr<const Index> take() noexcept {return ready.load(std::memory_order_acquire);}
    WorkReport close() {
        std::unique_lock hold(gate);
        stopped.store(true);
        auto old=ready.exchange(nullptr);
        auto result=report;
        hold.unlock();
        old.reset();
        return result;
    }
    bool readHints(const fs::path& path) {
        Handle f(path);
        if(f.length()!=Hints::byteSize)return false;
        auto raw=std::make_unique_for_overwrite<unsigned char[]>(Hints::byteSize);
        return f.read(raw.get(),Hints::byteSize,stopped)&&hints.load({raw.get(),Hints::byteSize});
    }
    static bool room() noexcept {
        MEMORYSTATUSEX m{};
        m.dwLength=sizeof m;
        if(!GlobalMemoryStatusEx(&m))return false;
        return m.ullAvailPhys>=(4ull<<30)&&m.ullAvailPageFile>=(3ull<<30);
    }
    void start(fs::path folder) {
        std::thread([this,base=std::move(folder)]{
            auto t0=Time::now();
            WorkReport r{};
            std::shared_ptr<Index> data;
            try {
                if(!room())r.error=1;
                else{
                    data=std::make_shared<Index>(768ull<<20);
                    auto stop=[&]{return stopped.load(std::memory_order_relaxed);};
                    for(const auto& entry:fs::directory_iterator(base)) {
                        if(stop())return;
                        if(!plugin(entry.path()))continue;
                        if(++r.files>8192 || r.bytes>=(4ull<<30)){r.error=2;break;}
                        if(r.files%128==1 && !room()){r.error=3;break;}
                        Handle file(entry.path());
                        auto n=file.length();
                        if(n<42){++r.skipped;continue;}
                        auto bytes=std::make_unique_for_overwrite<unsigned char[]>(n);
                        if(!file.read(bytes.get(),n,stopped)){++r.skipped;continue;}
                        r.bytes+=n;
                        if(!data->append({bytes.get(),n},stop,hints))++r.skipped;
                    }
                    r.summary=data->summary();
                }
            }catch(...){r.error=4;}
            r.us=micros(t0);
            std::scoped_lock hold(gate);
            if(stopped.load())return;
            report=r;
            if(!r.error&&r.summary.expanded)ready.store(std::move(data),std::memory_order_release);
        }).detach();
    }
};
} // namespace startup::inflate
