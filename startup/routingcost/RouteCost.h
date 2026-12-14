// SPDX-License-Identifier: GPL-3.0-or-later
#pragma once
// Diagnostic build only. Record class totals, never filenames, handles, or identifiers.
#include "FileClasses.h"
#include <cwchar>
#include <memory>
#include <string>

namespace startup::route_cost {
namespace fc=::startup::fileclasses;
using U=fc::U;
using Text=std::wstring_view;
enum class Shape:unsigned { other,root,data,gameBranch,dataBranch,plugins,strings,duplicateData,mods };
enum class Api:unsigned { fast,slow,attributeEx,attribute };
enum class Status:unsigned { ok,missing,parent,other };

constexpr bool same(Text a,Text b) noexcept {
    if(a.size()!=b.size())return false;
    for(std::size_t i=0;i<a.size();++i){
        auto lower=[](wchar_t c){return c>=L'A'&&c<=L'Z'?wchar_t(c+32):c;};
        if(lower(a[i])!=lower(b[i]))return false;
    }
    return true;
}
constexpr Shape shape(Text base,Text path) noexcept {
    if(path.starts_with(L"\\??\\")||path.starts_with(L"\\\\?\\"))path.remove_prefix(4);
    if(base.size()<3||path.size()<=base.size()+1||!same(base,path.substr(0,base.size()))||
       path[base.size()]!=L'\\'){
        const auto p=base.find_last_of(L'\\');
        if(p!=Text::npos && p>=3 && path.size()>p+6 && same(base.substr(0,p),path.substr(0,p)) &&
           same(path.substr(p,6),L"\\mods\\"))return Shape::mods;
        return Shape::other;
    }
    path.remove_prefix(base.size()+1);
    const auto i=path.find(L'\\');
    if(i==Text::npos)return Shape::root;
    if(!same(path.substr(0,i),L"Data"))return Shape::gameBranch;
    path.remove_prefix(i+1);
    const auto j=path.find(L'\\');
    if(j==Text::npos)return Shape::data;
    if(same(path.substr(0,13),L"SKSE\\Plugins\\"))return Shape::plugins;
    if(same(path.substr(0,j),L"Strings"))return Shape::strings;
    if(same(path.substr(0,j),L"Data"))return Shape::duplicateData;
    return Shape::dataBranch;
}
template<class Attr> inline Text fromNt(const Attr* oa) noexcept {
    if(!oa||oa->RootDirectory||!oa->ObjectName)return {};
    auto& n=*oa->ObjectName;
    if(!n.Buffer || n.Length>n.MaximumLength || n.Length%sizeof(wchar_t))return {};
    return Text(n.Buffer,n.Length/sizeof(wchar_t));
}
constexpr Status fromWin(bool ok,DWORD code) noexcept {
    return ok?Status::ok:code==ERROR_FILE_NOT_FOUND?Status::missing:
           code==ERROR_PATH_NOT_FOUND?Status::parent:Status::other;
}
constexpr Status fromCode(unsigned value) noexcept {
    return value==0?Status::ok:value==0xc0000034u?Status::missing:
           value==0xc000003au?Status::parent:Status::other;
}
// TID (32) | phase (2) | api (2) | routed (1) | ordinary read (1) | shape (4)
// | extension (5) | status (2). Only local main and loader rows are exported.
constexpr U pack(DWORD tid,unsigned phase,Api api,bool rerouted,bool read,
                 Shape part,fc::Topic ext,Status status) noexcept {
    return (U(tid)<<32)|(U(phase)<<15)|(U(api)<<13)|(U(rerouted)<<12)|
            (U(read)<<11)|(U(part)<<7)|(U(ext)<<2)|U(status);
}

struct Group {
    std::atomic<U> key{},calls{},before{},physical{},peak{};
};
struct Recorder {
    static constexpr std::size_t capacity=32768;
    std::unique_ptr<Group[]> rows;
    std::atomic<unsigned> phase{4},pending{},lost{};
    std::atomic<DWORD> main{},loader{};
    std::array<U,5> stamps{};
    U frequency{};
    std::wstring base;

    void begin(Text path) noexcept {
        fc::Preserve saved;
        LARGE_INTEGER hz{};
        if(frequency||path.empty()||!QueryPerformanceFrequency(&hz)||hz.QuadPart<=0)return;
        try{base.assign(path);rows=std::make_unique<Group[]>(capacity);}catch(...){return;}
        frequency=U(hz.QuadPart);
        stamps[0]=fc::tick();
        phase=0;
    }
    void stage(unsigned n) noexcept {
        fc::Preserve saved;
        if(n==0||n>3||phase.load()+1!=n){++lost;return;}
        if(n==1)main=GetCurrentThreadId();
        if(n==3)loader=GetCurrentThreadId();
        stamps[n]=fc::tick();
        phase=n;
    }
    void record(U k,U prefix,U disk) noexcept {
        pending.fetch_add(1);
        if(phase.load()==4){pending.fetch_sub(1);return;}
        auto start=fc::mix(k);
        for(unsigned i=0;i<capacity;++i){
            auto& g=rows[(start+i)&(capacity-1)];
            U value=g.key.load(std::memory_order_relaxed);
            if(!value && g.key.compare_exchange_strong(value,k,std::memory_order_relaxed))value=k;
            if(value!=k)continue;
            g.calls.fetch_add(1,std::memory_order_relaxed);
            g.before.fetch_add(prefix,std::memory_order_relaxed);
            g.physical.fetch_add(disk,std::memory_order_relaxed);
            U high=g.peak.load(std::memory_order_relaxed);
            while(high<disk&&!g.peak.compare_exchange_weak(high,disk,std::memory_order_relaxed)){}
            pending.fetch_sub(1);
            return;
        }
        ++lost;
        pending.fetch_sub(1);
    }
    template<class Log> void finish(Log& out,DWORD pid) noexcept {
        fc::Preserve saved;
        if(phase.exchange(4)!=3)++lost;
        while(pending.load())SwitchToThread();
        stamps[4]=fc::tick();
        unsigned id=0;
        U all=0,rest=0;
        for(std::size_t i=0;rows&&i<capacity;++i){
            auto& g=rows[i];
            auto key=g.key.load();
            if(!key)continue;
            auto t=DWORD(key>>32);
            all+=g.calls.load();
            if(t!=main.load()&&t!=loader.load()){rest+=g.calls.load();continue;}
            out.info("STARTUPRC1 {} {} {} {} {} {} {} {} {} {} {} {} {} {}",
                     pid,t,key>>15&3,key>>13&3,key>>12&1,key>>11&1,key>>7&15,key>>2&31,key&3,
                     g.calls.load(),g.before.load(),g.physical.load(),g.peak.load(),id++);
        }
        out.info("STARTUPRCEND1 {} {} {} {} {} {} {} {} {} {} {} {} {}",pid,main.load(),loader.load(),
                 frequency,stamps[0],stamps[1],stamps[2],stamps[3],stamps[4],id,all,rest,lost.load());
    }
};
inline Recorder audit;
inline thread_local unsigned depth{};
struct Probe {
    U start{},before{};
    unsigned phase{audit.phase.load(std::memory_order_acquire)};
    bool active{};
    Probe() noexcept {
        if(phase>=4)return;
        active=depth++==0;
        if(active){fc::Preserve saved;start=fc::tick();}
    }
    Probe(const Probe&)=delete;
    ~Probe(){if(phase<4)--depth;}
    void mark() noexcept {
        if(active){fc::Preserve saved;before=fc::tick();}
    }
    void result(Text path,Api api,bool routed,bool read,Status status) noexcept {
        if(!active||!before)return;
        fc::Preserve saved;
        U after=fc::tick();
        if(before<start||after<before){++audit.lost;return;}
        auto k=pack(GetCurrentThreadId(),phase,api,routed,read,shape(audit.base,path),fc::topic(path),status);
        audit.record(k,before-start,after-before);
    }
};
} // namespace startup::route_cost
