// SPDX-License-Identifier: GPL-3.0-or-later
#pragma once
// Diagnostic counters for one launch. Keep only cost categories and totals.
// The script that enables the survey selects only the Skyrim process.
#include <Windows.h>
#include <array>
#include <atomic>
#include <cstdint>
#include <string_view>

namespace startup::fileclasses {
using U=std::uint64_t;
enum class Operation:unsigned { Open, DirOpen, Create, DirCreate, Basic, Full, ByName,
    Directory, Attributes, AttributeEx, Find, Profile, Load, FullPath, Close };
enum class Topic:unsigned { None, Other, Folder, Plugin, Archive, Strings, Library, Ini, Settings,
    Data, Mesh, Image, Font, Animation, Script, Log, Shader, Sound, Pattern, Interface };
enum class Status:unsigned { Unknown, Success, NameMissing, PathMissing, Other };
struct Preserve {
    DWORD ec{GetLastError()};
    ~Preserve(){SetLastError(ec);}
};

inline U tick() noexcept {
    LARGE_INTEGER value{};
    QueryPerformanceCounter(&value);
    return U(value.QuadPart);
}

template<class C> constexpr Topic topic(std::basic_string_view<C> name) noexcept {
    if(name.empty())return Topic::None;
    if(name.back()=='\\'||name.back()=='/')return Topic::Folder;
    char text[12]{};
    const auto n=name.size();
    auto start=n;
    auto limit=n>sizeof(text)?n-sizeof(text):0;
    while(start>limit){
        auto c=name[--start];
        if(c=='.')break;
        if(c=='*'||c=='?')return Topic::Pattern;
        if(c=='\\'||c=='/')return Topic::Other;
    }
    if(name[start]!='.'||start+1>=n)return Topic::Other;
    std::size_t length=0;
    for(auto i=start+1;i<n;++i){
        auto c=static_cast<unsigned>(name[i]);
        if(c>127)return Topic::Other;
        if(c=='*'||c=='?')return Topic::Pattern;
        text[length++]=char(c>='A'&&c<='Z'?c+32:c);
    }
    std::string_view ext(text,length);
    if(ext=="esp"||ext=="esl"||ext=="esm")return Topic::Plugin;
    if(ext=="bsa"||ext=="ba2")return Topic::Archive;
    if(ext=="strings"||ext=="dlstrings"||ext=="ilstrings")return Topic::Strings;
    if(ext=="dll"||ext=="exe"||ext=="asi")return Topic::Library;
    if(ext=="ini")return Topic::Ini;
    if(ext=="json"||ext=="toml"||ext=="xml"||ext=="txt"||ext=="yaml"||
       ext=="yml"||ext=="cfg"||ext=="conf")return Topic::Settings;
    if(ext=="bin"||ext=="dat"||ext=="db"||ext=="cache")return Topic::Data;
    if(ext=="nif"||ext=="tri"||ext=="btr"||ext=="bto")return Topic::Mesh;
    if(ext=="dds"||ext=="png"||ext=="tga"||ext=="bmp"||ext=="jpg"||ext=="jpeg")return Topic::Image;
    if(ext=="ttf"||ext=="otf"||ext=="ttc")return Topic::Font;
    if(ext=="hkx"||ext=="kf")return Topic::Animation;
    if(ext=="pex"||ext=="psc"||ext=="lua"||ext=="js")return Topic::Script;
    if(ext=="log"||ext=="dmp")return Topic::Log;
    if(ext=="hlsl"||ext=="fx"||ext=="fxh"||ext=="cso")return Topic::Shader;
    if(ext=="xwm"||ext=="fuz"||ext=="wav"||ext=="lip")return Topic::Sound;
    if(ext=="swf"||ext=="gfx")return Topic::Interface;
    return Topic::Other;
}

struct Name {
    Topic group{};
    U token{};
};
template<class C> constexpr Name classify(std::basic_string_view<C> text) noexcept {
    if(text.empty())return {};
    // Fingerprints are used for an approximate count only. Never log the names
    // or fingerprints. No read, cache or routing decision depends on them.
    U fp=14695981039346656037ULL;
    for(auto c:text)fp=(fp^static_cast<U>(c))*1099511628211ULL;
    return {topic(text),fp|1ULL};
}
template<class C> inline Name name(const C* p) noexcept {
    if(!p||reinterpret_cast<std::uintptr_t>(p)<=65535)return {};
    return classify(std::basic_string_view<C>(p));
}
template<class Attr> inline Name ntName(const Attr* p) noexcept {
    if(!p||!p->ObjectName)return {};
    const auto& u=*p->ObjectName;
    if(!u.Buffer||!u.Length||u.Length%sizeof(wchar_t)||u.Length>u.MaximumLength)return {};
    return classify(std::wstring_view(u.Buffer,u.Length/sizeof(wchar_t)));
}
constexpr U mix(U value) noexcept {
    value=(value^(value>>30))*0xbf58476d1ce4e5b9ULL;
    value=(value^(value>>27))*0x94d049bb133111ebULL;
    return value^(value>>31);
}
constexpr U key(DWORD tid, unsigned phase, bool nested, Operation op, Topic extension, Status code) noexcept {
    return U(tid)<<32 | U(phase)<<25 | U(nested)<<24 | U(op)<<16 | U(extension)<<8 | U(code);
}
struct Row {
    std::atomic<U> label{},calls{},elapsed{},longest{},names{},fresh{},initial{},unknown{};
};

struct Survey {
    static constexpr unsigned inactive=4;
    static constexpr unsigned groups=65536;
    static constexpr unsigned slots=1u<<21;
    std::atomic<unsigned> phase{inactive}, writers{},lost{};
    std::atomic<DWORD> main{}, loader{};
    std::array<Row,groups> rows{};
    std::array<std::atomic<U>,slots> seen{};
    std::array<U,5> boundaries{};
    U frequency{};

    void begin() noexcept {
        Preserve keep;
        LARGE_INTEGER freq{};
        if(frequency||!QueryPerformanceFrequency(&freq)||freq.QuadPart<=0)return;
        frequency=U(freq.QuadPart);
        boundaries[0]=tick();
        phase.store(0);
    }
    void signal(unsigned n) noexcept {
        Preserve keep;
        if(n<1||n>3||phase.load()+1!=n){++lost;return;}
        if(n==1)main.store(GetCurrentThreadId());
        if(n==3)loader.store(GetCurrentThreadId());
        boundaries[n]=tick();
        phase.store(n);
    }
    void stop() noexcept {
        Preserve keep;
        if(phase.exchange(inactive)!=3)++lost;
        while(writers.load())::SwitchToThread();
        boundaries[inactive]=tick();
    }
    static bool accept(std::atomic<U>& cell,U value,bool& inserted) noexcept {
        auto v=cell.load(std::memory_order_relaxed);
        if(!v&&cell.compare_exchange_strong(v,value,std::memory_order_relaxed)){
            inserted=true;
            return true;
        }
        return v==value;
    }
    void record(U label,U token,U span) noexcept {
        // Only hold a writer token for the short count update, never for I/O.
        writers.fetch_add(1);
        if(phase.load()==inactive){writers.fetch_sub(1);return;}
        auto start=mix(label);
        for(unsigned offset=0;offset<groups;++offset) {
            auto& row=rows[(start+offset)&(groups-1)];
            bool added=false;
            if(!accept(row.label,label,added))continue;
            row.calls.fetch_add(1,std::memory_order_relaxed);
            row.elapsed.fetch_add(span,std::memory_order_relaxed);
            auto high=row.longest.load(std::memory_order_relaxed);
            while(high<span&&!row.longest.compare_exchange_weak(high,span,std::memory_order_relaxed)){}
            if(token){
                row.names.fetch_add(1,std::memory_order_relaxed);
                const auto h=mix(token^start)|1ULL;
                bool first=false,known=false;
                for(unsigned j=0;j<48;++j){
                    if(accept(seen[((h>>1)+j)&(slots-1)],h,first)){known=true;break;}
                }
                if(!known)row.unknown.fetch_add(1,std::memory_order_relaxed);
                else if(first){
                    row.fresh.fetch_add(1,std::memory_order_relaxed);
                    row.initial.fetch_add(span,std::memory_order_relaxed);
                }
            }
            writers.fetch_sub(1);
            return;
        }
        ++lost;
        writers.fetch_sub(1);
    }
};
inline Survey survey;

inline thread_local unsigned depth{},nativeDepth{};
class Scope {
    bool tracking{},isNative{},sampled{},child{};
    DWORD tid{};
    unsigned phase{};
    Operation operation{};
    Name path{};
    Status status{};
    U start{};
public:
    Scope(const Scope&)=delete;
    Scope& operator=(const Scope&)=delete;
    template<class Read>
    Scope(bool native,Operation op,Read read) noexcept {
        Preserve keep;
        phase=survey.phase.load();
        if(phase>=Survey::inactive)return;
        tracking=true;
        isNative=native;
        child=depth++!=0;
        sampled=!child||(native&&!nativeDepth);
        if(native)++nativeDepth;
        if(!sampled)return;
        operation=op;
        tid=GetCurrentThreadId();
        path=read();
        start=tick();
    }
    ~Scope() noexcept {
        if(!tracking)return;
        Preserve keep;
        if(isNative)--nativeDepth;
        --depth;
        if(!sampled)return;
        auto end=tick();
        if(end<start){++survey.lost;return;}
        survey.record(key(tid,phase,child,operation,path.group,status),path.token,end-start);
    }
    void nt(LONG result) noexcept {
        auto code=static_cast<DWORD>(result);
        status=result>=0?Status::Success:
            (code==0xC0000034UL||code==0xC000000FUL)?Status::NameMissing:
            code==0xC000003AUL?Status::PathMissing:Status::Other;
    }
    void win(bool ok) noexcept {
        if(ok){status=Status::Success;return;}
        auto e=GetLastError();
        status=e==ERROR_FILE_NOT_FOUND?Status::NameMissing:
               e==ERROR_PATH_NOT_FOUND?Status::PathMissing:Status::Other;
    }
};

template<class Log> void finish(Log& out,DWORD pid) {
    Preserve keep;
    survey.stop();
    const auto main=survey.main.load(),loader=survey.loader.load();
    unsigned count=0;
    U totalCalls{},rest{},unknown{};
    for(auto& row:survey.rows){
        auto id=row.label.load();
        if(!id)continue;
        const auto tid=DWORD(id>>32);
        totalCalls+=row.calls.load();
        unknown+=row.unknown.load();
        if(tid!=main&&tid!=loader){rest+=row.calls.load();continue;}
        out.info("STARTUPFC1 {} {} {} {} {} {} {} {} {} {} {} {} {} {} {}",
           pid,tid,(id>>25)&7,(id>>24)&1,(id>>16)&255,(id>>8)&255,id&255,
           row.calls.load(),row.elapsed.load(),row.longest.load(),
           row.names.load(),row.fresh.load(),row.initial.load(),row.unknown.load(),count++);
    }
    auto& b=survey.boundaries;
    out.info("STARTUPFCEND1 {} {} {} {} {} {} {} {} {} {} {} {} {} {}",
        pid,main,loader,survey.frequency,b[0],b[1],b[2],b[3],b[4],
        count,totalCalls,rest,unknown,survey.lost.load());
}
} // namespace startup::fileclasses
