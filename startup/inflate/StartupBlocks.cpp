// Startup-only, exact replay of already decoded one-shot TES record streams.
// The original SKSE load order, file reads, init/end and consumers stay in place.
#include "PCH.h"
#include <Windows.h>
#include <algorithm>
#include <atomic>
#include <bit>
#include <cstdint>
#include <cstring>
#include <memory>
#include "Worker.h"
#include "RecordUse.h"

namespace {
using namespace startup::inflate;
using Bus=SKSE::MessagingInterface;
constexpr char name[]="SkyrimStartupBlocks";
constexpr auto runtime=SKSE::RUNTIME_SSE_1_6_1170;
constexpr REL::Version version{0,2,0,0};
using Decode=int(*)(z_streamp,int);
static_assert(sizeof(z_stream)==0x58 && offsetof(z_stream,avail_in)==8 &&
              offsetof(z_stream,next_out)==16 && offsetof(z_stream,avail_out)==24);
enum Mode : U32 {off,learn,audit,fast};
using Init=int (*)(z_streamp,const char*,int);
using Release=int (*)(z_streamp);
struct Tracking {
    z_streamp pending{};
    bool delivered{};
    Count tests{},failed{},ended{},unused{},endError{},stale{};
    void track(z_streamp s,bool fast) noexcept {
        pending=s;
        delivered=fast;
    }
    void print() const {
        SKSE::log::info("BlockEnd1 tests={} failed={} normal={} unused={} errors={} stale={} pending={}",
            tests,failed,ended,unused,endError,stale,int(pending!=nullptr));
    }
};
struct Session {
    Tracking life;
    Worker work;
    Mode mode{};
    DWORD main{};
    std::atomic<DWORD> reader{};
    std::atomic_bool active{},mismatch{},started{},reported{};
    std::atomic<Count> eligible{},calls{},wrongThread{},notReady{},absent{},candidates{},checks{},reused{},
        altered{},partial{},bytes{},checkedBytes{},usedBytes{},originalNs{},checkNs{},copyNs{},firstUs{};
    Time::time_point begin{};
    U32 setupError{};
    bool installed{};
};
// Process-lifetime bookkeeping. Worker::close releases the payload at the menu.
Session* state{};
Decode original{};
Init beginStream{};
Release releaseStream{};

// Exercise init/end with no consume using a separate stream. The same entry
// points own the allocation and cleanup. No private state is read or copied.
bool checkCancel(const Request& r) noexcept {
    z_stream probe{};
    if(beginStream(&probe,"1.2.7",sizeof probe)!=Z_OK)return false;
    probe.next_in=r.src;
    probe.avail_in=r.n;
    probe.next_out=r.dest;
    probe.avail_out=r.capacity;
    bool ok=r.idle(probe);
    return releaseStream(&probe)==Z_OK && ok;
}
int endRecord(z_streamp stream) {
    const auto result=releaseStream(stream);
    const auto last=GetLastError();
    auto& s=*state;
    if(s.active.load(std::memory_order_acquire) && s.reader.load()==GetCurrentThreadId()) {
        auto& h=s.life;
        if(h.pending){
            if(h.pending!=stream || result!=Z_OK) {
                ++h.endError;
                s.mismatch.store(true);
            } else if(h.delivered)++h.unused;
            else ++h.ended;
            h.pending=nullptr;
        }
    }
    SetLastError(last);
    return result;
}

bool file(const wchar_t* path) noexcept {
    auto attr=GetFileAttributesW(path);
    return attr!=INVALID_FILE_ATTRIBUTES&&!(attr&(FILE_ATTRIBUTE_DIRECTORY|FILE_ATTRIBUTE_REPARSE_POINT));
}
Mode requested() noexcept {
    bool a=file(L"Data\\SKSE\\Plugins\\SkyrimStartupBlocks.learn");
    bool b=file(L"Data\\SKSE\\Plugins\\SkyrimStartupBlocks.audit");
    bool c=file(L"Data\\SKSE\\Plugins\\SkyrimStartupBlocks.fast");
    if(int(a)+int(b)+int(c)!=1)return off;
    return a?learn:b?audit:fast;
}

Count nanos(Time::time_point t) noexcept {
    return static_cast<Count>(std::chrono::duration_cast<std::chrono::nanoseconds>(Time::now()-t).count());
}

int read(z_streamp stream,int flush) {
    auto& s=*state;
    if(!s.active.load(std::memory_order_acquire)||s.mismatch.load()||!stream||flush!=0)
        return original(stream,flush);
    const auto last=GetLastError();
    auto fallback=[&](){
        SetLastError(last);
        return original(stream,flush);
    };
    ++s.calls;
    const Request req(*stream);
    if(!req.valid())return fallback();
    ++s.eligible;
    auto reader=GetCurrentThreadId();
    if(reader==s.main){++s.wrongThread;return fallback();}
    DWORD empty{};
    if(s.reader.compare_exchange_strong(empty,reader))s.firstUs=micros(s.begin);
    if(reader!=s.reader.load()){++s.wrongThread;return fallback();}
    const Bytes source{req.src,req.n};
    const unsigned char* content=nullptr;
    std::shared_ptr<const Index> hold;
    if(s.mode!=learn) {
        hold=s.work.take();
        if(!hold){++s.notReady;return fallback();}
        content=hold->match(source,req.capacity);
        if(!content){++s.absent;return fallback();}
    }
    const auto row=s.candidates.fetch_add(1);
    s.bytes+=req.capacity;
    auto& life=s.life;
    if(life.pending){
        ++life.stale;
        s.mismatch.store(true);
        return fallback();
    }
    if(row<4 || !(row%4096)){
        ++life.tests;
        if(!checkCancel(req)){
            ++life.failed;
            s.mismatch.store(true);
            return fallback();
        }
    }
    const bool fresh=req.idle(*stream);
    if(!fresh)++life.stale;
    if(s.mode==fast && fresh && row>=1024 && row%127!=0 && life.ended>=1024) {
        const auto t=Time::now();
        req.deliver(content);
        life.track(stream,true);
        ++s.reused;
        s.usedBytes+=req.capacity;
        s.copyNs+=nanos(t);
        SetLastError(last);
        return Z_STREAM_END;
    }
    // Control and audit always run the original operation. Normal completion
    // checks cursors, transferred lengths and the checksum on the wire.
    auto t=Time::now();
    const int code=fallback();
    const auto after=GetLastError();
    s.originalNs+=nanos(t);
    t=Time::now();
    const bool whole=code==Z_STREAM_END && stream->avail_in==0 && stream->avail_out==0;
    const bool same=whole&&fresh&&req.consumed(*stream);
    if(whole)life.track(stream,false);
    if(!whole)++s.partial;
    else if(!same)++s.altered;
    if(s.mode==learn) {
        if(same)s.work.hints.observe(source,req.capacity);
    }else if(!same || std::memcmp(req.dest,content,req.capacity)!=0){
        s.mismatch.store(true);
    }
    ++s.checks;
    s.checkedBytes+=req.capacity;
    s.checkNs+=nanos(t);
    SetLastError(after);
    return code;
}

Count fingerprint(std::uintptr_t at,unsigned count) noexcept {
    Count result=0xcbf29ce484222325ULL;
    auto* bytes=reinterpret_cast<const unsigned char*>(at);
    for(unsigned i=0;i<count;++i) result=(result^bytes[i])*0x100000001b3ULL;
    return result;
}
bool attach() {
    if(state->mode==off)return false;
    auto* plugin=SKSE::GetPluginInfo("FastDecompressSkyrim");
    if(!plugin||plugin->version!=0x01040020||!GetModuleHandleW(L"FastDecompressSkyrim.dll"))return false;
    const auto base=REL::Module::get().base();
    const auto load=REL::ID(14032).address();
    const auto inflateCall=REL::ID(56875).address();
    if(load!=base+0x1c9790 || inflateCall!=base+0xa7b340)return false;
    const auto initCall=load+0x1df,call=load+0x211,endCall=load+0x22d;
    const auto head=fingerprint(load,56),session=fingerprint(load+0x1a0,0x95);
    SKSE::log::info("RecordReader1 head={:016x} stream={:016x}",head,session);
    if(head!=0xa5a4af6ac27f6ba2ULL||session!=0xd3e8f64f0b74a5feULL)return false;
    auto direct=[](std::uintptr_t at,std::uintptr_t dest) noexcept {
        if(*reinterpret_cast<const unsigned char*>(at)!=0xe8)return false;
        std::int32_t offset{};
        std::memcpy(&offset,reinterpret_cast<const void*>(at+1),sizeof offset);
        return at+5+offset==dest;
    };
    const auto end=REL::ID(56877).address();
    if(end!=base+0xa7cbe0 || !direct(initCall,base+0xa7cdd0) ||
       !direct(call,inflateCall) || !direct(endCall,end))return false;
    beginStream=reinterpret_cast<Init>(base+0xa7cdd0);
    original=reinterpret_cast<Decode>(inflateCall);
    releaseStream=reinterpret_cast<Release>(end);
    auto& t=SKSE::GetTrampoline();
    t.write_call<5>(endCall,endRecord);
    t.write_call<5>(call,read);
    return true;
}

void finish(){
    auto& s=*state;
    if(s.reported.exchange(true))return;
    s.active.store(false,std::memory_order_release);
    const auto t=Time::now();
    auto w=s.work.close();
    const auto spent=micros(t);
    const auto& a=w.summary;
    SKSE::log::info("BlockRead1 pid={} main={} tid={} mode={} armed={} error={} calls={} eligible={} other={} late={} miss={} candidates={} checked={} reused={} partial={} changed={} mismatch={} bytes={} compared={} delivered={} native_ns={} test_ns={} copy_ns={} first_us={}",
       GetCurrentProcessId(),s.main,s.reader.load(),static_cast<U32>(s.mode),int(s.installed),s.setupError,s.calls.load(),
       s.eligible.load(),s.wrongThread.load(),s.notReady.load(),s.absent.load(),s.candidates.load(),
       s.checks.load(),s.reused.load(),s.partial.load(),s.altered.load(),int(s.mismatch.load()),
       s.bytes.load(),s.checkedBytes.load(),s.usedBytes.load(),s.originalNs.load(),s.checkNs.load(),s.copyNs.load(),s.firstUs.load());
    SKSE::log::info("BlockWork1 files={} bytes={} skipped={} us={} error={} candidates={} unique={} duplicate={} ignored={} bad={} limited={} in={} out={} slabs={} release_us={}",
       w.files,w.bytes,w.skipped,w.us,w.error,a.candidates,a.expanded,a.duplicates,a.ignored,a.invalid,a.limited,
       a.input,a.output,a.slabs,spent);
    s.life.print();
    if(s.mode==learn && s.installed) {
        auto text=s.work.hints.hex();
        constexpr std::size_t length=2048;
        for(std::size_t i=0;i<text.size();i+=length)
            SKSE::log::info("BlockBits1 {} {}",i/length,std::string_view(text).substr(i,length));
    }
}
struct Menu final : RE::BSTEventSink<RE::MenuOpenCloseEvent> {
    RE::BSEventNotifyControl ProcessEvent(const RE::MenuOpenCloseEvent* event,
        RE::BSTEventSource<RE::MenuOpenCloseEvent>*) override {
        if(event&&event->opening&&event->menuName==RE::MainMenu::MENU_NAME){
            try{finish();}catch(...){SKSE::log::error("Record measurement failed");}
        }
        return RE::BSEventNotifyControl::kContinue;
    }
};
void listen(Bus::Message* m) {
    if(!state||!m)return;
    auto& s=*state;
    if(m->type==Bus::kPostPostLoad){
        s.main=GetCurrentThreadId();
        s.mode=requested();
        try{s.installed=attach();}catch(...){s.setupError=1;}
        SKSE::log::info("BlockSetup1 pid={} mode={} armed={} err={}",
            GetCurrentProcessId(),static_cast<U32>(s.mode),int(s.installed),s.setupError);
    }else if(m->type==Bus::kInputLoaded) {
        if(!s.installed || s.started.exchange(true))return;
        try{
            s.begin=Time::now();
            if(s.mode!=learn) {
                if(!s.work.readHints(L"Data\\SKSE\\Plugins\\SkyrimStartupBlocks.hint")){
                    s.setupError=2;
                    return;
                }
                s.work.start(std::filesystem::absolute(L"Data"));
            }
            s.active.store(true,std::memory_order_release);
        }catch(...){s.setupError=3;}
    }else if(m->type==Bus::kDataLoaded){
        if(s.reader.load()!=0&&s.reader.load()!=GetCurrentThreadId()){
            s.mismatch.store(true);
            s.setupError=4;
        }
        static Menu sink;
        if(auto* ui=RE::UI::GetSingleton())ui->AddEventSink(&sink);
        else finish();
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
    state=new(std::nothrow) Session;
    const auto* bus=SKSE::GetMessagingInterface();
    return state&&bus&&bus->RegisterListener(listen);
}
