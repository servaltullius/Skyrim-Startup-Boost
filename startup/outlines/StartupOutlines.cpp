// Optional metadata-only optimization for the 1.6.1170 Scaleform startup path.
// A font's compact outline bytes are always passed to the normal renderer.
// Coalesce runs only in the earlier path-count pass, only after a complete parse.
#include "PCH.h"
#include <Windows.h>
#include <atomic>
#include <chrono>
#include "Count.h"

namespace {
using namespace startup::outlines;
using Bus=SKSE::MessagingInterface;
using Clock=std::chrono::steady_clock;
using U64=std::uint64_t;
using Shape=void(*)(void*,void*,UInt,UInt,Byte,void*);
using First=Byte(*)(void*);
constexpr char name[]="SkyrimStartupOutlines";
constexpr auto runtime=SKSE::RUNTIME_SSE_1_6_1170;
constexpr REL::Version version{0,1,0,0};
constexpr U64 offsetBasis=0xcbf29ce484222325ull;
U64 hash(Bytes data,U64 h=offsetBasis) noexcept {
    for(Byte c:data)h=(h^c)*0x100000001b3ull;
    return h;
}
template<class T>
inline T field(const void* p,std::size_t offset) noexcept {
    T v{};
    std::memcpy(&v,static_cast<const Byte*>(p)+offset,sizeof(T));
    return v;
}

enum Mode:UInt { disabled,measure,audit,fast };
struct Call {
    void* stream{};
    Header layout{};
    const Byte* body{};
    UInt length{},read{},next{},position{},skipped{};
    U64 before{};
    bool tested{},accepted{},use{};
};
struct Session {
    Shape glyph{};
    First leading{};
    DWORD main{};
    Mode mode{};
    bool installed{},reported{},failed{};
    std::atomic_bool active{};
    std::atomic<UInt> other{};
    UInt error{};
    // This state is accessed only from the original initialization thread.
    Call* current{};
    Plan plan;
    U64 started{},calls{},candidates{},checked{},used{},collapsed{},validationCalls{},
        edges{},lines{},paths{},curves{},bytes{},records{},passed{},packed{},measuredNs{},
        mismatch{},layoutMiss{},reentry{},order{offsetBasis};
    void reject() noexcept { failed=true; ++mismatch; }
};
Session* session{};

inline bool eligible(const void* stream,UInt length) noexcept {
    // Inline memory stream, full resident shape, no debug printing or refill.
    return stream && field<const void*>(stream,0x20)==nullptr &&
        !(field<UInt>(stream,0x18)&16u) && field<UInt>(stream,0x50)==length &&
        field<UInt>(stream,0x54)==length && field<UInt>(stream,0x68)==length &&
        field<const Byte*>(stream,0x60)!=nullptr;
}
inline Cursor cursor(const void* stream) noexcept {
    return {field<UInt>(stream,0x4c),field<Byte>(stream,0x28),field<Byte>(stream,0x29)};
}
inline void advance(void* stream,const Cursor& next) noexcept {
    auto* p=static_cast<Byte*>(stream);
    p[0x28]=next.pending;
    p[0x29]=next.left;
    std::memcpy(p+0x4c,&next.consumed,sizeof(next.consumed));
}
void examine(Session& s,Call& q,void* stream) noexcept {
    q.tested=true;
    if(!eligible(stream,q.length) || cursor(stream).position()!=8 || cursor(stream).left!=0)return;
    const auto* data=field<const Byte*>(stream,0x60);
    const Bytes v{data,q.length};
    if(!inspect(v,s.plan))return;
    q.body=data;
    q.before=hash(v);
    q.stream=stream;
    q.accepted=true;
    ++s.candidates;
    q.use=s.mode==fast && s.candidates>512 && (s.candidates%101u)!=0 && s.plan.collapsed()>0;
}

Byte firstBit(void* stream) {
    auto& s=*session;
    if(GetCurrentThreadId()!=s.main || !s.current || s.failed)return s.leading(stream);
    auto& q=*s.current;
    if(!q.tested)examine(s,q,stream);
    if(!q.accepted)return s.leading(stream);
    const auto& plan=s.plan;
    if(stream!=q.stream || field<const Byte*>(stream,0x60)!=q.body ||
       !eligible(stream,q.length)){s.reject();return s.leading(stream);}
    const auto at=cursor(stream);
    const Bytes data{q.body,q.length};
    if(!at.valid(data) || at.position()+6>plan.endBit ||
        (q.read && at.position()<=q.position)){
        s.reject();return s.leading(stream);
    }
    q.position=at.position();
    ++q.read;
    if(q.next<plan.paths){
        const auto& run=plan.segments[q.next];
        if(q.position>run.begin){s.reject();return s.leading(stream);}
        if(q.position==run.begin){
            ++q.next;
            if(q.use && run.edges>1){
                const auto dest=Cursor::at(data,run.last);
                if(run.last<=run.begin || run.last>=run.end || run.end>=plan.endBit ||
                   !dest.valid(data)||dest.position()!=run.last){
                    s.reject();return s.leading(stream);
                }
                // Adjacent edges without a style record count as one nonempty path.
                // Retain the final edge so native path accounting, padding, and the
                // displayed shape (read later from the unmodified bytes) are unchanged.
                q.skipped+=run.edges-1;
                advance(stream,dest);
            }
        }
    }
    return s.leading(stream);
}

void confirm(Session& s,const Call& q,const void* object) noexcept {
    auto* block=field<const Byte*>(object,0x40);
    auto& h=q.layout;
    bool packed=block && block[0]==h.flags && (UInt(block[1])+
        (h.width==2?UInt(block[2])<<8:0u))==h.length;
    if(packed){
        ++s.packed;
        s.order=hash({block,h.length},s.order);
    }else ++s.layoutMiss;
    if(!q.accepted)return;
    auto& p=s.plan;
    const auto skip=q.use?p.collapsed():0u;
    if(!packed || block+1+h.width!=q.body || !h.match({block,h.length},q.length,p.paths) ||
       hash({q.body,q.length})!=q.before || q.next!=p.paths || q.read+skip!=p.records ||
       q.position+6!=p.endBit || q.skipped!=skip){
        s.reject();return;
    }
    ++s.passed;
    if(q.use)++s.used;else ++s.checked;
    s.collapsed+=skip;
    s.edges+=p.edges;
    s.lines+=p.straight;
    s.paths+=p.paths;
    s.curves+=p.edges-p.straight;
    s.bytes+=q.length;
    s.records+=p.records;
    s.validationCalls+=q.read;
}

void glyph(void* object,void* loader,UInt tag,UInt length,Byte styles,void* pool) {
    auto& s=*session;
    if(!s.active.load(std::memory_order_acquire))return s.glyph(object,loader,tag,length,styles,pool);
    if(GetCurrentThreadId()!=s.main){
        s.other.fetch_add(1,std::memory_order_relaxed);
        return s.glyph(object,loader,tag,length,styles,pool);
    }
    if(s.current){
        ++s.reentry;
        s.reject();
        return s.glyph(object,loader,tag,length,styles,pool);
    }
    ++s.calls;
    const auto layout=Header::forTag(length,tag);
    if(!object||!loader||styles||pool||!layout.width||field<const void*>(object,0x40)||s.failed)
        return s.glyph(object,loader,tag,length,styles,pool);
    ++s.started;
    Call q;
    q.layout=layout;
    q.length=length;
    const auto t=Clock::now();
    s.current=&q;
    struct Guard {
        Session& s;
        ~Guard(){ s.current=nullptr; }
    } guard{s};
    s.glyph(object,loader,tag,length,styles,pool);
    s.measuredNs+=static_cast<U64>(std::chrono::duration_cast<std::chrono::nanoseconds>(
        Clock::now()-t).count());
    confirm(s,q,object);
}

Mode requested() noexcept {
    auto mark=[](const wchar_t* path) noexcept {
        const auto attributes=GetFileAttributesW(path);
        if(attributes==INVALID_FILE_ATTRIBUTES){
            const auto error=GetLastError();
            return error==ERROR_FILE_NOT_FOUND||error==ERROR_PATH_NOT_FOUND?0:-1;
        }
        return attributes&(FILE_ATTRIBUTE_DIRECTORY|FILE_ATTRIBUTE_REPARSE_POINT)?-1:1;
    };
    const auto a=mark(L"Data\\SKSE\\Plugins\\SkyrimStartupOutlines.audit");
    const auto b=mark(L"Data\\SKSE\\Plugins\\SkyrimStartupOutlines.fast");
    const auto m=mark(L"Data\\SKSE\\Plugins\\SkyrimStartupOutlines.track");
    if(m!=1||a<0||b<0||a+b>1)return disabled;
    return a?audit:b?fast:measure;
}

bool attach(Session& s) {
    if(s.mode==disabled)return false;
    const auto base=REL::Module::get().base();
    struct Routine {UInt id,rva,n; U64 stamp;};
    constexpr Routine checks[]={
        {88270,0x1102360,3180,0x0de39f5ce9129e9cull},
        {88271,0x1102fd0,45,0x36fb06370b348b93ull},
        {88846,0x1136940,4069,0x275a277f9a1c5b78ull},
        {85199,0x1053d10,129,0xce1484faa58d16efull},
        {85164,0x1052210,199,0xb0a14ef77daf2dbcull},
        {85178,0x1052670,9,0x50d424a3dba538aeull}
    };
    for(const auto& f:checks){
        const auto at=REL::ID(f.id).address();
        if(at!=base+f.rva||hash({reinterpret_cast<const Byte*>(at),f.n})!=f.stamp){
            s.error=f.id;return false;
        }
    }
    const auto font=base+0x11372ff,first=base+0x11026d9;
    auto calls=[](std::uintptr_t at,std::uintptr_t goal){
        auto* p=reinterpret_cast<const Byte*>(at);
        return *p==0xe8 && at+5+field<std::int32_t>(p,1)==goal;
    };
    if(!calls(font,base+0x1102fd0)||!calls(first,base+0x1053d10)){s.error=2;return false;}
    s.leading=reinterpret_cast<First>(base+0x1053d10);
    s.glyph=reinterpret_cast<Shape>(base+0x1102fd0);
    auto& t=SKSE::GetTrampoline();
    if(s.mode!=measure)t.write_call<5>(first,firstBit);
    t.write_call<5>(font,glyph);
    return true;
}

struct Menu final : RE::BSTEventSink<RE::MenuOpenCloseEvent> {
    RE::BSEventNotifyControl ProcessEvent(const RE::MenuOpenCloseEvent* event,
        RE::BSTEventSource<RE::MenuOpenCloseEvent>*) override {
        if(event&&event->opening&&event->menuName==RE::MainMenu::MENU_NAME){
            auto& s=*session;
            if(GetCurrentThreadId()==s.main && !s.reported){
                s.reported=true;
                SKSE::log::info("Outline1 pid={} main={} mode={} armed={} error={} calls={} started={} other={} layoutMiss={} packed={} candidates={} checked={} used={} different={} reentry={} edges={} lines={} curves={} paths={} bytes={} records={} validation={} collapsed={} passed={} order={} ns={}",
                    GetCurrentProcessId(),s.main,UInt(s.mode),int(s.installed),s.error,s.calls,s.started,
                    s.other.load(),s.layoutMiss,s.packed,s.candidates,s.checked,s.used,s.mismatch,s.reentry,
                    s.edges,s.lines,s.curves,s.paths,s.bytes,s.records,s.validationCalls,s.collapsed,s.passed,s.order,s.measuredNs);
            }
        }
        return RE::BSEventNotifyControl::kContinue;
    }
};
void listen(Bus::Message* message) {
    if(!session||!message)return;
    auto& s=*session;
    if(message->type==Bus::kPostPostLoad){
        s.main=GetCurrentThreadId();
        s.mode=requested();
        try{s.installed=attach(s);}catch(...){s.error=1;}
        SKSE::log::info("OutlineSetup1 pid={} mode={} armed={} error={}",GetCurrentProcessId(),
            UInt(s.mode),int(s.installed),s.error);
    }else if(message->type==Bus::kInputLoaded){
        if(s.installed && GetCurrentThreadId()==s.main)s.active.store(true,std::memory_order_release);
    }else if(message->type==Bus::kDataLoaded){
        s.active.store(false,std::memory_order_release);
        static Menu sink;
        if(auto* ui=RE::UI::GetSingleton())ui->AddEventSink(&sink);
    }
}
}

SKSE_PLUGIN_VERSION=[]{
    SKSE::PluginVersionData v{};
    v.PluginName(name);
    v.PluginVersion(version);
    v.CompatibleVersions({runtime});
    return v;
}();
SKSE_PLUGIN_QUERY(const SKSE::QueryInterface* skse, SKSE::PluginInfo* info) {
    if(!skse||!info||skse->IsEditor()||skse->RuntimeVersion()!=runtime)return false;
    *info={SKSE::PluginInfo::kVersion,name,version.pack()};
    return true;
}
SKSE_PLUGIN_LOAD(const SKSE::LoadInterface* skse) {
    if(!skse||skse->IsEditor()||skse->RuntimeVersion()!=runtime)return false;
    SKSE::Init(skse,{.logName=name,.trampoline=true,.trampolineSize=64});
    session=new(std::nothrow) Session;
    const auto* bus=SKSE::GetMessagingInterface();
    return session&&bus&&bus->RegisterListener(listen);
}
