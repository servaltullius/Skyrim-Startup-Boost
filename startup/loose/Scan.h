#pragma once
#include "List.h"
#include <Windows.h>
#include <atomic>
#include <condition_variable>
#include <mutex>
#include <deque>

namespace startup::loose {

struct Search {
    HANDLE handle;
    Search(const Search&)=delete;
    Search& operator=(const Search&)=delete;
    explicit Search(HANDLE h):handle(h){}
    ~Search(){if(handle!=INVALID_HANDLE_VALUE)FindClose(handle);}
};
enum class Result : unsigned {
    ok, invalidRequest, nonRelative, tooLong, wrongRoot, open, fileName, link, error, resource,
    limit, directoryChange, noPool
};

struct Scan {
    std::string prefix;
    Directory tree;
    std::atomic<unsigned> dirs{},files{},parallel{};
    std::atomic<Result> failure{Result::ok};

    Scan(std::string p,std::string path):prefix(std::move(p)),tree(std::move(path)){}
    Scan(const Scan&)=delete;
    Scan& operator=(const Scan&)=delete;

    Result run(unsigned extra) {
        if (!root(prefix) || !root(tree.path)) return Result::nonRelative;
        char cwd[MAX_PATH]{}, after[MAX_PATH]{};
        auto n=GetCurrentDirectoryA(MAX_PATH,cwd);
        if(!n || n>=MAX_PATH) return Result::directoryChange;
        auto start=prefix+tree.path;
        if(start.size()+2>=MAX_PATH) return Result::tooLong;
        WIN32_FILE_ATTRIBUTE_DATA a{};
        if(!GetFileAttributesExA(start.c_str(),GetFileExInfoStandard,&a) ||
           !(a.dwFileAttributes&FILE_ATTRIBUTE_DIRECTORY)) return Result::wrongRoot;
        if(a.dwFileAttributes&FILE_ATTRIBUTE_REPARSE_POINT) return Result::link;
        pending.push_back(&tree);
        const auto job=CreateThreadpoolWork(work,this,nullptr);
        if(!job) return Result::noPool;
        for(unsigned i=0;i<extra;++i)SubmitThreadpoolWork(job);
        collect(false);
        WaitForThreadpoolWorkCallbacks(job,TRUE);
        CloseThreadpoolWork(job);
        if(GetCurrentDirectoryA(MAX_PATH,after)!=n || std::string_view(after)!=cwd)
            return Result::directoryChange;
        return failure.load();
    }

private:
    std::deque<Directory*> pending;
    std::mutex lock;
    std::condition_variable changed;
    unsigned active{};

    static void CALLBACK work(PTP_CALLBACK_INSTANCE,void* user,PTP_WORK) noexcept {
        static_cast<Scan*>(user)->collect(true);
    }
    Result enumerate(Directory& folder,std::vector<Directory*>& children) {
        auto pattern=prefix+folder.path+"\\*";
        if(pattern.size()>=MAX_PATH) return Result::tooLong;
        WIN32_FIND_DATAA value{};
        Search current(FindFirstFileA(pattern.c_str(),&value));
        if(current.handle==INVALID_HANDLE_VALUE) return Result::open;
        for(;;) {
            const auto attr=value.dwFileAttributes;
            const auto length=strnlen_s(value.cFileName,MAX_PATH);
            if(!length || length>=MAX_PATH) return Result::fileName;
            std::string_view leaf(value.cFileName,length);
            if((attr&FILE_ATTRIBUTE_DIRECTORY) && leaf!="." && leaf!="..") {
                if(attr&FILE_ATTRIBUTE_REPARSE_POINT) return Result::link;
                if(leaf.find_first_of("*?:/\\")!=leaf.npos) return Result::fileName;
                auto child=folder.path+value.cFileName+"\\";
                if(prefix.size()+child.size()+2>=MAX_PATH) return Result::tooLong;
                children.push_back(folder.subdir(std::move(child)));
            } else if(attr&(FILE_ATTRIBUTE_ARCHIVE|FILE_ATTRIBUTE_NORMAL)) {
                if(prefix.size()+folder.path.size()+length>=MAX_PATH) return Result::tooLong;
                if(files.fetch_add(1,std::memory_order_relaxed)>=2000000u) return Result::limit;
                folder.file(folder.path+value.cFileName);
            }
            if (!FindNextFileA(current.handle,&value))
                return GetLastError()==ERROR_NO_MORE_FILES?Result::ok:Result::error;
        }
    }

    void collect(bool background) noexcept {
        try {
            std::vector<Directory*> children;
            for (;;) {
                Directory* job=nullptr;
                {
                    std::unique_lock guard(lock);
                    changed.wait(guard,[this]{return !pending.empty() || !active || failure!=Result::ok;});
                    if(pending.empty() || failure!=Result::ok) return;
                    job=pending.front();
                    pending.pop_front();
                    ++active;
                }
                if(background) parallel.fetch_add(1,std::memory_order_relaxed);
                children.clear();
                const auto status=dirs.fetch_add(1,std::memory_order_relaxed)>=100000u
                    ? Result::limit:enumerate(*job,children);
                {
                    std::lock_guard guard(lock);
                    if(status!=Result::ok && failure==Result::ok) failure=status;
                    if(failure==Result::ok) pending.insert(pending.end(),children.begin(),children.end());
                    --active;
                }
                changed.notify_all();
            }
        } catch (...) {
            std::lock_guard guard(lock);
            failure=Result::resource;
            changed.notify_all();
        }
    }
};
} // namespace startup::loose
