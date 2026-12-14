// SPDX-License-Identifier: GPL-3.0-or-later
#pragma once
#include <Windows.h>
#include <array>
#include <atomic>
#include <cstdint>
#include <string_view>
#include <string>

namespace startup::budget {
using U=std::uint64_t;
enum class Kind:unsigned {
    Open,DirOpen,Create,DirCreate,Info,Attributes,FullAttributes,Listing,FindFirst,
    WinAttributes,Profile,FullPath,LoadModule,AnsiAttributes,AnsiExtended,WideExtended
};
enum class Route:unsigned { unknown,elsewhere,root,branch,shortcut,multiple,inGame,mappedRoot,mappedBranch,mappedOther,bypass };
enum class Outcome:unsigned { notTested,success,missingName,missingPath,other };
struct Preserve {
    const DWORD old=::GetLastError();
    ~Preserve(){::SetLastError(old);}
};
constexpr char fold(char c) noexcept {return c>='A'&&c<='Z'?char(c+32):c;}
constexpr Route classify(std::string_view prefix,std::string_view file) noexcept {
    if(prefix.empty()||file.size()<=prefix.size()||prefix.back()!='\\')return Route::elsewhere;
    for(size_t i=0;i<prefix.size();++i)if(fold(file[i])!=fold(prefix[i]))return Route::elsewhere;
    return file.find('\\',prefix.size())==file.npos?Route::root:Route::branch;
}
constexpr Route resolved(std::string_view prefix,std::string_view file,bool redirected) noexcept {
    const auto route=classify(prefix,file);
    if(redirected)return route==Route::root?Route::mappedRoot:
        route==Route::branch?Route::mappedBranch:Route::mappedOther;
    if(route==Route::elsewhere && prefix.size()>6 && file.size()>prefix.size()-5){
        const auto parent=prefix.substr(0,prefix.size()-5);
        for(size_t i=0;i<parent.size();++i)
            if(fold(file[i])!=fold(parent[i]))return route;
        return Route::inGame;
    }
    return route;
}
constexpr bool narrow(Kind k) noexcept {return k==Kind::AnsiAttributes || k==Kind::AnsiExtended;}
constexpr bool paired(Kind k,Kind a) noexcept {
    return (k==Kind::WinAttributes && a==Kind::AnsiAttributes) ||
           (k==Kind::WideExtended && a==Kind::AnsiExtended);
}
struct Row {
    std::atomic<U> key{},calls{},ticks{},direct{},timed{};
};
inline constexpr unsigned capacity=65536;
struct Meter {
    std::array<Row,capacity> table{};
    std::atomic<unsigned> phase{},writers{},lost{};
    std::atomic<DWORD> main{},loader{};
    std::string prefix;
    U freq{};
    bool begin(std::wstring_view base) {
        Preserve keep;
        LARGE_INTEGER f{};
        if(main.load()||base.empty()||!::QueryPerformanceFrequency(&f)||f.QuadPart<=0)return false;
        if(base.size()>32767||base.find(L'\0')!=base.npos)return false;
        freq=U(f.QuadPart);
        const int bytes=WideCharToMultiByte(CP_UTF8,WC_ERR_INVALID_CHARS,base.data(),int(base.size()),
                                             nullptr,0,nullptr,nullptr);
        if(bytes<=0)return false;
        prefix.resize(size_t(bytes));
        if(WideCharToMultiByte(CP_UTF8,WC_ERR_INVALID_CHARS,base.data(),int(base.size()),
                               prefix.data(),bytes,nullptr,nullptr)!=bytes)return false;
        prefix+="\\Data\\";
        main.store(::GetCurrentThreadId());
        phase.store(1);
        return true;
    }
    void signal(unsigned n) noexcept {
        if(!phase.load())return;
        if(n==3)loader.store(GetCurrentThreadId());
        phase.store(n);
    }
    static constexpr U code(DWORD thread,unsigned phase,Kind k,Route r,Outcome o) noexcept {
        return U(thread)<<32|U(phase)<<24|U(k)<<16|U(r)<<8|U(o);
    }
    void add(U key,U time,U native,bool measured) noexcept {
        writers.fetch_add(1);
        if(phase.load()){
            auto pos=unsigned(((key^(key>>32))*0x9e3779b97f4a7c15ull)>>48);
            for(unsigned n=0;n<capacity;++n){
                auto& v=table[(pos+n)&(capacity-1)];
                U cur=v.key.load(std::memory_order_relaxed);
                if(!cur&&v.key.compare_exchange_strong(cur,key))cur=key;
                if(cur==key){
                    v.calls.fetch_add(1,std::memory_order_relaxed);
                    v.ticks.fetch_add(time,std::memory_order_relaxed);
                    v.direct.fetch_add(native,std::memory_order_relaxed);
                    v.timed.fetch_add(measured?1:0,std::memory_order_relaxed);
                    writers.fetch_sub(1);
                    return;
                }
            }
            ++lost;
        }
        writers.fetch_sub(1);
    }
    void stop() noexcept {
        phase.store(0);
        while(writers.load())::SwitchToThread();
    }
};
inline Meter meter;
inline U tick() noexcept {LARGE_INTEGER n{};::QueryPerformanceCounter(&n);return U(n.QuadPart);}

struct Scope;
inline thread_local Scope* current{};
struct Scope {
    Scope* outer{};
    unsigned phase{},depth{};
    U start{},realStart{},native{};
    bool counted{};
    Kind kind;
    Route route{Route::unknown};
    Outcome result{Outcome::notTested};
    explicit Scope(Kind k) noexcept:kind(k) {
        const auto stage=meter.phase.load(std::memory_order_relaxed);
        if(!stage)return;
        Preserve save;
        outer=current;
        current=this;
        phase=stage;
        if(!outer)start=tick();
    }
    void nt(LONG status) noexcept {
        if(!phase||outer)return;
        const DWORD code=DWORD(status);
        result=status>=0?Outcome::success:
            code==0xc0000034u?Outcome::missingName:
            code==0xc000003au?Outcome::missingPath:Outcome::other;
    }
    void win(bool ok) noexcept {
        if(!phase||outer)return;
        auto e=GetLastError();
        result=ok?Outcome::success:e==ERROR_FILE_NOT_FOUND?Outcome::missingName:
            e==ERROR_PATH_NOT_FOUND?Outcome::missingPath:Outcome::other;
    }
    Scope* owner() noexcept {
        if(!outer)return this;
        if(!outer->outer&&paired(kind,outer->kind))return outer;
        return nullptr;
    }
    void mark(Route r) noexcept {
        if(auto* shell=owner())
            shell->route=shell->route==Route::unknown?r:Route::multiple;
    }
    void note(std::string_view path,bool shortcut) noexcept {
        mark(shortcut?Route::shortcut:resolved(meter.prefix,path,false));
    }
    ~Scope(){
        if(!phase)return;
        current=outer;
        if(outer)return;
        Preserve save;
        const auto elapsed=tick()-start;
        if(depth||native>elapsed){++meter.lost;return;}
        meter.add(Meter::code(::GetCurrentThreadId(),phase,kind,route,result),elapsed,native,counted);
    }
    Scope(const Scope&)=delete;
    Scope& operator=(const Scope&)=delete;
};
inline void recordTarget(std::string_view path) noexcept {
    if(current)current->mark(resolved(meter.prefix,path,true));
}
inline void bypassed() noexcept {
    if(current)current->mark(Route::bypass);
}
inline void observe(std::string_view file,bool shortcut) noexcept {
    if(current)current->note(file,shortcut);
}
// A delegates to W. Only time the W operation after live path resolution.
// Do not fold any lower-level nested NT calls into the outer totals again.
inline Scope* selected() noexcept {
    return current && !narrow(current->kind)?current->owner():nullptr;
}
inline void realBegin() noexcept {
    auto* p=selected();
    if(!p||p->depth++)return;
    Preserve save;
    p->realStart=tick();
}
inline void realEnd() noexcept {
    auto* p=selected();
    if(!p||!p->depth||--p->depth)return;
    Preserve save;
    p->native+=tick()-p->realStart;
    p->counted=true;
}
template<class T> inline void emit(T& log,DWORD pid){
    meter.stop();
    const auto main=meter.main.load(),loader=meter.loader.load();
    U kept{},other{},otherTicks{};
    unsigned lines{};
    for(auto& row:meter.table){
        auto key=row.key.load();
        if(!key)continue;
        const auto tid=DWORD(key>>32);
        if(tid!=main&&tid!=loader){
            other+=row.calls.load();otherTicks+=row.ticks.load();
            continue;
        }
        ++lines;kept+=row.calls.load();
        log->info("IOSTAGE1 {} {} {} {} {} {} {} {} {} {}",pid,tid,
             (key>>24)&255,(key>>16)&255,(key>>8)&255,key&255,
             row.calls.load(),row.ticks.load(),row.timed.load(),row.direct.load());
    }
    log->info("IOEND1 {} {} {} {} {} {} {} {} {}",pid,main,loader,meter.freq,lines,kept,
              other,otherTicks,meter.lost.load());
}
} // namespace startup::budget
