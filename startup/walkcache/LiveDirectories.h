#pragma once
#include <Windows.h>
#include <algorithm>
#include <array>
#include <atomic>
#include <condition_variable>
#include <deque>
#include <memory>
#include <mutex>
#include <optional>
#include <string>
#include <thread>
#include <vector>
#include <cstring>
#include "AnimationRead.h"

namespace startup::suite::LiveWalk {
    // Only a directory returned by the current parent search can become a
    // job. No prior run, index, user path or presumed physical winner.
    constexpr DWORD unchanged=0x287341de;
    struct Row {
        WIN32_FIND_DATAA value{};
        DWORD error{};
    };
    // The game and CRDW pass over everything that is neither this nor a folder.
    inline bool file(const WIN32_FIND_DATAA& row) noexcept {
        return !(row.dwFileAttributes&FILE_ATTRIBUTE_DIRECTORY) &&
            (row.dwFileAttributes&(FILE_ATTRIBUTE_ARCHIVE|FILE_ATTRIBUTE_NORMAL));
    }
    inline bool same(const WIN32_FIND_DATAA& a,const WIN32_FIND_DATAA& b) noexcept {
        return a.dwFileAttributes==b.dwFileAttributes && a.nFileSizeHigh==b.nFileSizeHigh &&
               a.nFileSizeLow==b.nFileSizeLow && !std::strcmp(a.cFileName,b.cFileName);
    }
    // What GetFileAttributesExA says about a file. The size in the row of a folder can be old: NTFS
    // corrects it only under the name through which a file with several names was changed.
    class Size {
        enum State : unsigned char { open, taken, known };
        std::atomic<State> state{open};
        WIN32_FILE_ATTRIBUTE_DATA data;
        DWORD error;
    public:
        // True for one caller only: the worker that asks ahead, or the game, which then asks for itself.
        bool take() noexcept {
            auto expected=open;
            return state.compare_exchange_strong(expected,taken,std::memory_order_relaxed);
        }
        void ask(const char* path) noexcept {
            SetLastError(unchanged);
            if (!GetFileAttributesExA(path,GetFileExInfoStandard,&data)) return;
            error=GetLastError();
            state.store(known,std::memory_order_release);
        }
        bool ready() const noexcept { return state.load(std::memory_order_acquire)==known; }
        bool same(const WIN32_FILE_ATTRIBUTE_DATA& other) const noexcept {
            return data.dwFileAttributes==other.dwFileAttributes && data.nFileSizeHigh==other.nFileSizeHigh &&
                   data.nFileSizeLow==other.nFileSizeLow;
        }
        DWORD answer(WIN32_FILE_ATTRIBUTE_DATA& out,DWORD prior) const noexcept {
            out=data;
            return error==unchanged?prior:error;
        }
    };
    struct Job {
        Job(std::string query,bool asksSizes):path(std::move(query)),wantsSizes(asksSizes) {}
        Job(const Job&)=delete;
        Job& operator=(const Job&)=delete;
        std::string path;
        const bool wantsSizes;
        std::atomic_bool passed{};  // The game is through with the folder.
        HANDLE handle{INVALID_HANDLE_VALUE};
        std::vector<Row> rows;
        std::unique_ptr<Size[]> sizes;  // One for each row, or none.
        std::vector<std::shared_ptr<Job>> children;
        bool claimed{},prepared{},valid{},background{};
        bool close() noexcept {
            if (handle==INVALID_HANDLE_VALUE) return true;
            auto h=handle;
            handle=INVALID_HANDLE_VALUE;
            return FindClose(h)!=FALSE;
        }
        ~Job(){close();}
        void scan() {
            if (path.size()>=MAX_PATH || !path.ends_with("\\*")) return;
            Row r;
            SetLastError(unchanged);
            handle=FindFirstFileA(path.c_str(),&r.value);
            r.error=GetLastError();
            if (handle==INVALID_HANDLE_VALUE) return;
            for (;;) {
                if (rows.size()>=65536 || (r.value.dwFileAttributes & FILE_ATTRIBUTE_REPARSE_POINT) ||
                    !std::memchr(r.value.cFileName,0,MAX_PATH)) return;
                rows.push_back(r);
                if (r.value.dwFileAttributes & FILE_ATTRIBUTE_DIRECTORY) {
                    const std::string_view name(r.value.cFileName);
                    if (name!="." && name!="..") {
                        if (name.empty() || name.find_first_of("\\/:*?")!=name.npos) return;
                        auto query=path.substr(0,path.size()-2)+r.value.cFileName+"\\\\*";
                        if (query.size()>=MAX_PATH) return;
                        children.push_back(std::make_shared<Job>(std::move(query),wantsSizes));
                    }
                }
                r={};
                SetLastError(unchanged);
                const auto ok=FindNextFileA(handle,&r.value);
                r.error=GetLastError();
                if (!ok) {
                    if (r.error!=ERROR_NO_MORE_FILES) return;
                    if (wantsSizes) sizes=std::make_unique<Size[]>(rows.size());
                    valid=true;
                    return;
                }
            }
        }
        // The path of a row, as the game puts it together. False if it does not fit.
        bool join(std::size_t row,char (&out)[MAX_PATH]) const noexcept {
            const auto folder=path.size()-2;  // Without the \* at the end.
            const auto name=rows[row].value.cFileName;
            const auto length=std::strlen(name)+1;
            if (folder+length>MAX_PATH) return false;
            std::memcpy(out,path.data(),folder);
            std::memcpy(out+folder,name,length);
            return true;
        }
        static constexpr std::size_t block=64;
        void askSizes(std::size_t from) noexcept {
            char name[MAX_PATH];
            for (auto i=from;i<rows.size() && i<from+block && !passed.load(std::memory_order_relaxed);++i)
                if (file(rows[i].value) && join(i,name) && sizes[i].take()) sizes[i].ask(name);
        }
    };

    // Bound the live lookahead. The consumer can claim a queued job
    // immediately even when every worker has reached the limit.
    class Team {
        std::mutex lock;
        std::condition_variable ready,changed;
        std::deque<std::shared_ptr<Job>> pending;
        // Blocks of files whose sizes nobody asked for yet. They come first, in the order of the game.
        struct Block {std::shared_ptr<Job> job; std::size_t from;};
        std::deque<Block> blocks;
        std::vector<std::thread> pool;
        std::size_t ahead{},rows{},jobs{};
        bool stopping{};
        void complete(const std::shared_ptr<Job>& shared) noexcept {
            auto& job=*shared;
            try {job.scan();} catch (...) {job.valid=false;}
            if (job.valid && hints) hints->submit(job.path,job.rows);
            {
                std::scoped_lock guard(lock);
                if (job.valid && jobs+job.children.size()<=65536) {
                    try {
                        // Favour grandchildren of the most recent search.
                        for (auto it=job.children.rbegin();it!=job.children.rend();++it)
                            pending.push_front(*it);
                        jobs+=job.children.size();
                        if (job.sizes) for (std::size_t i=0;i<job.rows.size();i+=Job::block) blocks.push_back({shared,i});
                    } catch (...) {job.valid=false;}
                } else job.valid=false;
                if (job.background) rows+=job.rows.size();
                job.prepared=true;
            }
            ready.notify_all();
            changed.notify_all();
        }
        void worker() noexcept {
            for (;;) {
                std::shared_ptr<Job> job;
                Block files{};
                {
                    std::unique_lock guard(lock);
                    changed.wait(guard,[&]{return stopping || !blocks.empty() || (!pending.empty() && ahead<768 && rows<32768);});
                    if (stopping) return;
                    if (!blocks.empty()) {
                        files=std::move(blocks.front());
                        blocks.pop_front();
                        guard.unlock();
                        files.job->askSizes(files.from);
                        continue;
                    }
                    job=std::move(pending.front());
                    pending.pop_front();
                    if (job->claimed) continue;
                    job->claimed=job->background=true;
                    ++ahead;
                }
                complete(job);
            }
        }
    public:
        std::shared_ptr<AnimationRead> hints;
        void start(unsigned n) {
            for (unsigned i=0;i<n;++i) pool.emplace_back([this]{worker();});
        }
        void finish() noexcept {
            {
                std::scoped_lock guard(lock);
                stopping=true;
            }
            changed.notify_all();
            for (auto& t:pool) if (t.joinable()) t.join();
            if (hints) hints->seal();
            pending.clear();
            blocks.clear();
        }
        ~Team(){finish();}
        bool take(const std::shared_ptr<Job>& shared) {
            auto& job=*shared;
            {
                std::unique_lock guard(lock);
                if (stopping) return false;
                if (job.claimed) {
                    ready.wait(guard,[&]{return job.prepared;});
                    if (job.background) {
                        --ahead;
                        rows-=job.rows.size();
                        changed.notify_one();
                    }
                    return job.valid;
                }
                job.claimed=true;
            }
            complete(shared);
            return job.valid;
        }
    };

    struct Frame {
        std::shared_ptr<Job> job;
        HANDLE handle{};
        std::size_t index{},child{};
        bool checked{},ended{};
    };
    struct Walk {
        std::array<Frame,128> stack{};
        std::array<std::string,8> roots;
        Team team;
        std::size_t depth{},opens{},ends{},files{},items{},used{},checked{},parallel{},different{},failed{},fallback{};
        struct {std::size_t used,checked,late;} sizes{};  // Late are the ones that no worker had asked for yet.
        std::uint64_t sequence{14695981039346656037ull};
        unsigned mask{};
        bool audit{};
        bool game{};  // The game itself walks. It asks for the size of each file, which CRDW does not.
        decltype(&GetFileAttributesExA) attributes{};  // Asks for a size. Null if the game does not ask through here.
        void init(const std::string& base,bool all) {
            audit=all;
            unsigned i{};
            for (auto root:{"TEXTURES","MESHES","INTERFACE","MUSIC","SOUND","SCRIPTS","GRASS","STRINGS"})
                roots[i++]=base+"data\\"+root+"\\\\*";
            team.start(5);
        }
        void mix(std::string_view value) noexcept {
            for (char c:value) sequence=(sequence^static_cast<unsigned char>(c))*1099511628211ull;
            sequence*=1099511628211ull;
        }
        void observe(const WIN32_FIND_DATAA& row) noexcept {
            ++items;
            if (file(row)) ++files;
            mix(row.cFileName);
            for (auto v:{row.dwFileAttributes,row.nFileSizeHigh,row.nFileSizeLow})
                sequence=(sequence^v)*1099511628211ull;
        }
        bool root(const char* path) const noexcept {
            return path && std::ranges::find(roots,std::string_view{path})!=roots.end();
        }
        bool holds(HANDLE h) const noexcept { return depth && stack[depth-1].handle==h; }
        std::shared_ptr<Job> get(const char* path) {
            if (!depth) {
                for (unsigned i=0;i<roots.size();++i) if (roots[i]==path && !(mask&(1u<<i))) {
                    mask|=1u<<i;
                    return std::make_shared<Job>(path,game && attributes);
                }
                return {};
            }
            auto& parent=stack[depth-1];
            auto& children=parent.job->children;
            if (parent.child==children.size() || children[parent.child]->path!=path) return {};
            return std::move(children[parent.child++]);
        }
        HANDLE first(const char* path,WIN32_FIND_DATAA* out,DWORD prior) noexcept {
            try {
                if (!failed && !different && path && out && depth<stack.size()) {
                    auto job=get(path);
                    if (job && team.take(job)) {
                        auto& row=job->rows.front();
                        const bool check=audit || depth==0 || opens%128==0;
                        HANDLE h=job->handle;
                        auto last=row.error==unchanged?prior:row.error;
                        if (check) {
                            SetLastError(prior);
                            h=FindFirstFileA(path,out);
                            last=GetLastError();
                            if (h==INVALID_HANDLE_VALUE || !same(row.value,*out)) ++different;
                            if (!job->close()) ++failed;
                            if (h==INVALID_HANDLE_VALUE) {SetLastError(last);return h;}
                            ++checked;
                        } else {
                            *out=row.value;
                            ++used;
                        }
                        ++opens;
                        if (job->background) ++parallel;
                        mix(path);
                        observe(*out);
                        stack[depth++]={std::move(job),h,1,0,check,false};
                        SetLastError(last);
                        return h;
                    }
                }
            } catch (...) {}
            // A folder that is open already goes on with the names that were read with it.
            // An unsupported subtree is enumerated by the real handle only.
            // The parent consumed that child in get(). Keep other roots
            // eligible, but never resume after a bad comparison/close.
            ++fallback;
            SetLastError(prior);
            return FindFirstFileA(path,out);
        }
        BOOL next(HANDLE h,WIN32_FIND_DATAA* out,DWORD prior) noexcept {
            if (!holds(h) || !out) {
                SetLastError(prior);
                return FindNextFileA(h,out);
            }
            auto& frame=stack[depth-1];
            auto& data=frame.job->rows;
            const auto more=frame.index<data.size();
            BOOL ok=more?TRUE:FALSE;
            DWORD error=ERROR_NO_MORE_FILES;
            if (frame.checked) {
                SetLastError(prior);
                ok=FindNextFileA(h,out);
                error=GetLastError();
                if (more!=bool(ok) || (ok && more && !same(data[frame.index].value,*out)) ||
                    (!ok && error!=ERROR_NO_MORE_FILES)) ++different;
            } else if (more) {
                auto& item=data[frame.index];
                *out=item.value;
                error=item.error==unchanged?prior:item.error;
            }
            if (ok) {
                ++frame.index;
                observe(*out);
            } else frame.ended=true;
            SetLastError(error);
            return ok;
        }
        BOOL close(HANDLE h,DWORD prior) noexcept {
            if (holds(h)) {
                auto& frame=stack[--depth];
                if (!frame.ended || frame.child!=frame.job->children.size()) ++failed;
                if (!frame.checked) frame.job->handle=INVALID_HANDLE_VALUE;
                frame.job->passed.store(true,std::memory_order_relaxed);
                frame={};
                ++ends;
            }
            SetLastError(prior);
            const auto result=FindClose(h);
            if (!result) ++failed;
            return result;
        }
        // Answers for the file that the search returned last. Nothing if Windows has to be asked.
        std::optional<BOOL> size(const char* path,WIN32_FILE_ATTRIBUTE_DATA* out,DWORD prior) noexcept {
            if (!depth || failed || different || !path || !out) return {};
            auto& frame=stack[depth-1];
            const auto row=frame.index-1;
            char name[MAX_PATH];
            if (!frame.job->sizes || frame.ended || !file(frame.job->rows[row].value) ||
                !frame.job->join(row,name) || std::strcmp(name,path)) return {};
            auto& known=frame.job->sizes[row];
            if (!known.ready()) {
                known.take();
                ++sizes.late;
                return {};
            }
            if (audit || (sizes.used+sizes.checked)%1024==0) {
                SetLastError(prior);
                const auto ok=attributes(path,GetFileExInfoStandard,out);
                const auto last=GetLastError();
                if (ok && known.same(*out)) ++sizes.checked;
                else ++different;
                SetLastError(last);
                return ok;
            }
            ++sizes.used;
            SetLastError(known.answer(*out,prior));
            return TRUE;
        }
    };
}
