// One launch-scoped experiment for the game's TES initialization worker.
// The worker terminates before the menu. No permanent changes to CPU sets,
// affinity, power plan, game files, or priority of the process or main thread.
#include "PCH.h"
#include <RE/B/BSThread.h>
#include <Windows.h>
#include <atomic>
#include <chrono>
#include <cstring>
#include <filesystem>
#include "Choice.h"
#include "RecentActivity.h"
#ifdef STARTUP_SUITE_MODULE
#include "../suite/SuiteModules.h"
#endif
#ifdef STARTUP_PLACEMENT
#include "Placement.h"
#ifdef STARTUP_COMPLEMENT
#include "ScopedCpuSets.h"
#endif
#endif

namespace {
using namespace startup::schedule;
using Clock=std::chrono::steady_clock;
#ifdef STARTUP_PLACEMENT
constexpr auto name="SkyrimStartupPlacement";
startup::placement::Placement primary,worker;
unsigned firstChoice=none;
DWORD primaryCpu{},endingCpu{},workerCpu{none};
std::uint64_t mainCycles{},mainMicro{},workerMask{};
Clock::time_point primaryStart{};
std::uint64_t cycleStamp() noexcept {
    ULONG64 value{};
    return QueryThreadCycleTime(GetCurrentThread(),&value)?value:0;
}
#else
constexpr auto name="SkyrimStartupSchedule";
#endif
constexpr auto runtime=SKSE::RUNTIME_SSE_1_6_1170;
constexpr REL::Version version{0,1,0,0};
using Start=bool(*)(RE::BSThread*,std::uint32_t,const char*);
Start original{};
const char* initThreadLabel{};
Snapshot before;
#ifdef STARTUP_LOADER_WINDOW
// The graphics phase is already over when the TES worker is created.
// Prefer a measurement of the intervening work, without changing the
// process, the worker priority, or its single logical processor policy.
Snapshot input;
unsigned earlier{none},recent{none};
Cycles previousLow{},recentLow{};
#endif
Slots scores{};
bool ranked{},enabled{},installed{};
std::atomic_bool ready{},reported{};
DWORD owner{};
struct Result {
    DWORD tid{};
    int initial{99},applied{99};
    unsigned prior{none},choice{none},after{none};
    unsigned error{};
    HANDLE measure{};
    Clock::time_point at{};
};
Result record;

#ifdef STARTUP_COMPLEMENT
CpuIds ids{};
Scope initialSet,loaderSet;
SetReport firstReport{};
bool reserve{},guardMain{};
void readPreference() noexcept {
    auto flag=[](const wchar_t* p) {
        DWORD v=GetFileAttributesW(p);
        return v!=INVALID_FILE_ATTRIBUTES && !(v&(FILE_ATTRIBUTE_DIRECTORY|FILE_ATTRIBUTE_REPARSE_POINT));
    };
    reserve=flag(L"Data\\SKSE\\Plugins\\SkyrimStartupPlacement.separate");
    guardMain=reserve&&flag(L"Data\\SKSE\\Plugins\\SkyrimStartupPlacement.separateMain");
}
void show(const char* label,const SetReport& v) {
    SKSE::log::info("{} pid={} active={} choice={} cores={} mask={} other={} room={} assigned={} left={} restored={} expired={} err={} sibling={} peer={}",
        label,GetCurrentProcessId(),v.active,v.chosen,v.plan.cores,v.plan.primary,v.plan.others,
        v.plan.room,v.applied,v.remaining,v.restored,v.timeout,v.error,v.siblingIdle,v.peerIdle);
}
#endif
#ifdef STARTUP_HANDOFF
// The input event precedes actual TES worker creation. Scope the second
// measurement strictly to this interval on the owner thread. Never move
// the first loader operation or change any callback's order.
struct Handoff {
    startup::placement::Placement step;
    Clock::time_point begin{};
    std::uint64_t cycles{},elapsed{};
    unsigned choice{none},startCpu{none},endCpu{none},phase{};
    bool active{};
    void start() noexcept {
        if (!ranked || !installed || !enabled || GetCurrentThreadId()!=owner || phase) return;
        choice=startup::schedule::select(scores,preferred(GetCurrentThread()));
        const auto attrs=GetFileAttributesW(L"Data\\SKSE\\Plugins\\SkyrimStartupPlacement.handoff");
        active=attrs!=INVALID_FILE_ATTRIBUTES && !(attrs&FILE_ATTRIBUTE_DIRECTORY);
        step.select(GetCurrentThread(),choice,active);
        startCpu=GetCurrentProcessorNumber();
        cycles=cycleStamp();
        begin=Clock::now();
        phase=1;
    }
    void finish(unsigned reason) noexcept {
        if (GetCurrentThreadId()!=owner || phase!=1) return;
        const auto now=cycleStamp();
        elapsed=std::chrono::duration_cast<std::chrono::microseconds>(Clock::now()-begin).count();
        cycles=now>=cycles && cycles?now-cycles:0;
        endCpu=GetCurrentProcessorNumber();
        step.release(GetCurrentThread());
        phase=reason;
    }
    void report() noexcept {
        finish(3); // fallback if an external module superseded the TES start call
        SKSE::log::info("Handoff1 pid={} main={} fast={} phase={} choice={} before={} target={} applied={} restored={} err={} cpu={} last={} us={} cycles={}",
            GetCurrentProcessId(),owner,int(active),phase,choice,step.initial,step.target,step.applied,
            step.restored,step.error,startCpu,endCpu,elapsed,cycles);
    }
};
Handoff transfer;
#endif

#ifdef STARTUP_COMPLEMENT
bool rank(){return rankScores(before,scores,&ids);}
#else
bool rank(){return rankScores(before,scores);}
#endif
void observe(RE::BSThread* thread,Clock::time_point stamp) noexcept {
    HANDLE h=thread->thread;
    auto& r=record;
    r.at=stamp;
    if(!h || thread->ownerThreadID!=owner || GetProcessIdOfThread(h)!=GetCurrentProcessId() ||
       GetThreadId(h)!=thread->threadID || !thread->threadID || thread->threadID==owner ||
       WaitForSingleObject(h,0)!=WAIT_TIMEOUT){r.error=1;return;}
    r.tid=thread->threadID;
    if(!DuplicateHandle(GetCurrentProcess(),h,GetCurrentProcess(),&r.measure,
                        THREAD_QUERY_LIMITED_INFORMATION|SYNCHRONIZE,FALSE,0)){
        r.error=2;return;
    }
    r.initial=GetThreadPriority(h);
    r.prior=preferred(h);
    DWORD count{};
    if(!ranked || r.prior==none || !GetThreadSelectedCpuSets(h,nullptr,0,&count) || count ||
       r.initial!=THREAD_PRIORITY_BELOW_NORMAL){r.error=3;return;}
    r.choice=startup::schedule::select(scores,r.prior);
    if(r.choice==none){r.error=4;return;}
#ifdef STARTUP_LOADER_WINDOW
    earlier=r.choice;
    if(enabled && input.ok){
        try{
            Slots fresh{};
            if(rankScores(input,fresh)){
                recent=startup::schedule::select(fresh,r.prior);
                if(recent!=none){
                    previousLow=coreIdle(fresh,earlier);
                    recentLow=coreIdle(fresh,recent);
                    r.choice=loaderChoice(scores,fresh,earlier,recent);
                }
            }
        }catch(...){recent=none;} // Keep the validated graphics-phase choice.
    }
#endif
#ifdef STARTUP_PLACEMENT
    worker.select(h,r.choice,enabled);
    if(worker.error)r.error=10+worker.error;
#ifdef STARTUP_COMPLEMENT
    if(!r.error && enabled)loaderSet.enter(scores,ids,h,r.choice,reserve);
#endif
#else
    if(enabled){
        PROCESSOR_NUMBER id{0,static_cast<BYTE>(r.choice),0};
        if(!SetThreadIdealProcessorEx(h,&id,nullptr)){r.error=5;return;}
        if(!SetThreadPriority(h,THREAD_PRIORITY_NORMAL)){
            id.Number=static_cast<BYTE>(r.prior);
            SetThreadIdealProcessorEx(h,&id,nullptr);
            r.error=6;
        }
    }
#endif
    r.applied=GetThreadPriority(h);
    r.after=preferred(h);
}
bool launch(RE::BSThread* thread,std::uint32_t size,const char* label) {
#ifdef STARTUP_HANDOFF
    const auto previous=GetLastError();
    transfer.finish(2);
    SetLastError(previous);
#endif
    const auto stamp=Clock::now();
    const bool result=original(thread,size,label);
    const auto last=GetLastError();
    if(result && thread && size==0x20000 && owner==GetCurrentThreadId() &&
       label==initThreadLabel &&
       !ready.load(std::memory_order_acquire)){
        observe(thread,stamp);
        ready.store(true,std::memory_order_release);
    }
    SetLastError(last);
    return result;
}
Cycles block(std::uintptr_t at,unsigned n){
    Cycles h=0xcbf29ce484222325ull;
    for(unsigned i=0;i<n;++i)h=(h^reinterpret_cast<const unsigned char*>(at)[i])*0x100000001b3ull;
    return h;
}
bool install(){
    const auto& module=REL::Module::get();
    const auto base=module.base();
    std::uintptr_t routine{}, call{}, label{};
#ifdef STARTUP_UNIVERSAL
    if(module.version()==SKSE::RUNTIME_SSE_1_5_97){
        const auto init=REL::ID(35549).address();
        routine=REL::ID(67003).address();
        if(init!=base+0x5aec80 || routine!=base+0xc07de0)return false;
        call=init+0x3e8;
        label=base+0x164dd58;
        if(block(call-24,32)!=0xc10fda922bfcf261ull ||
           block(routine,112)!=0x369a20f83839f9ccull ||
           block(routine+112,116)!=0x654628e0839bd7e8ull)return false;
    }else
#endif
#ifdef STARTUP_RUNTIME_170104
    if(module.version()==SKSE::RUNTIME_SSE_1_7_104){
        const auto init=REL::ID(36548).address();
        routine=REL::ID(68261).address();
        if(init!=base+0x653b40 || routine!=base+0xce40a0)return false;
        call=init+1025;
        label=base+0x19145e8;
        if(block(call-24,32)!=0xf0e07ed80c48e834ull ||
           block(routine,112)!=0xad9569b44677869dull ||
           block(routine+112,120)!=0xae8dd58bedc92a3bull)return false;
    }else
#endif
    {
        if(module.version()!=runtime)return false;
        const auto init=REL::ID(36548).address();
        routine=REL::ID(68261).address();
        if(init!=base+0x641190 || routine!=base+0xcc9f10)return false;
        call=init+1025;
        label=base+0x1896938;
        if(block(call-24,32)!=0x46530f579ce48a4bull ||
           block(routine,112)!=0x04639ed09c04d06cull ||
           block(routine+112,120)!=0x3af6dfc683652331ull)return false;
    }
    if(*reinterpret_cast<const unsigned char*>(call)!=0xe8 ||
       std::memcmp(reinterpret_cast<const void*>(label),"TESInitThread",14)!=0)return false;
    std::int32_t offset{};
    std::memcpy(&offset,reinterpret_cast<const void*>(call+1),4);
    if(call+5+offset!=routine)return false;
    initThreadLabel=reinterpret_cast<const char*>(label);
    original=reinterpret_cast<Start>(routine);
#ifndef STARTUP_SUITE_MODULE
    SKSE::AllocTrampoline(64);
#endif
    SKSE::GetTrampoline().write_call<5>(call,launch);
    return true;
}

void summary() {
    if(reported.exchange(true))return;
#ifdef STARTUP_HANDOFF
    transfer.report();
#endif
    const auto ok=ready.load(std::memory_order_acquire);
#ifdef STARTUP_COMPLEMENT
    if(ok){
        auto finalReport=loaderSet.finish();
        show("StartupSet1",firstReport);
        show("LoaderSet1",finalReport);
    }
#endif
    auto& r=record;
    FILETIME creation{},exit{},kernel{},user{};
    ULONG64 cycles{};
    const bool ended=ok && r.measure && WaitForSingleObject(r.measure,0)==WAIT_OBJECT_0;
    const bool timing=ended && GetThreadTimes(r.measure,&creation,&exit,&kernel,&user) &&
        QueryThreadCycleTime(r.measure,&cycles);
    if(ok && r.measure){CloseHandle(r.measure);r.measure=nullptr;}
#ifdef STARTUP_PLACEMENT
    if(ok){
#ifdef STARTUP_LOADER_WINDOW
        SKSE::log::info("LoaderWindow1 pid={} tid={} earlier={} recent={} oldidle={} newidle={} selected={}",
            GetCurrentProcessId(),r.tid,earlier,recent,previousLow,recentLow,r.choice);
#endif
        SKSE::log::info("Placement1 pid={} main={} tid={} fast={} first={} before={} chosen={} during={} restored={} err={} cpu={} last={} us={} cycles={} "
                        "second={} workerbefore={} workertarget={} duringworker={} workererr={} loadercpu={} loadermask={}",
            GetCurrentProcessId(),owner,r.tid,int(enabled),firstChoice,primary.initial,primary.target,primary.applied,
            primary.restored,primary.error,primaryCpu,endingCpu,mainMicro,mainCycles,r.choice,worker.initial,
            worker.target,worker.applied,worker.error,workerCpu,workerMask);
    }
#endif
    const auto val=[](FILETIME t)->Cycles{return (static_cast<Cycles>(t.dwHighDateTime)<<32)|t.dwLowDateTime;};
    const auto life=timing && val(exit)>=val(creation)?(val(exit)-val(creation))/10:0;
    const auto elapsed=ok?std::chrono::duration_cast<std::chrono::microseconds>(Clock::now()-r.at).count():0;
    SKSE::log::info("Schedule1 pid={} main={} tid={} fast={} armed={} rank={} error={} started={} done={} timing={} before={} after={} prior={} choice={} preferred={} life={} wall={} kernel={} user={} cycles={}",
        GetCurrentProcessId(),owner,ok?r.tid:0,int(enabled),int(installed),int(ranked),
        ok?r.error:99,int(ok),int(ended),int(timing),ok?r.initial+16:99,ok?r.applied+16:99,
        ok?r.prior:none,ok?r.choice:none,ok?r.after:none,life,elapsed,val(kernel)/10,val(user)/10,cycles);
}
#ifndef STARTUP_SUITE_MODULE
struct Menu final : RE::BSTEventSink<RE::MenuOpenCloseEvent> {
    RE::BSEventNotifyControl ProcessEvent(const RE::MenuOpenCloseEvent* e,
        RE::BSTEventSource<RE::MenuOpenCloseEvent>*) override {
        if(e && e->opening && e->menuName==RE::MainMenu::MENU_NAME)summary();
        return RE::BSEventNotifyControl::kContinue;
    }
};
#endif
void listen(SKSE::MessagingInterface::Message* m){
    using Bus=SKSE::MessagingInterface;
    if(!m)return;
    if(m->type==Bus::kPostPostLoad && !owner){
        owner=GetCurrentThreadId();
#ifdef STARTUP_PLACEMENT
        try{
#ifdef STARTUP_SUITE_MODULE
            enabled=startup::suite::settings().allows(startup::suite::Module::Placement);
#else
            enabled=std::filesystem::is_regular_file(L"Data\\SKSE\\Plugins\\SkyrimStartupPlacement.fast");
#endif
            if(!GetModuleHandleW(L"SkyrimStartupSchedule.dll") && rank()){
                firstChoice=startup::schedule::select(scores,preferred(GetCurrentThread()));
                primary.select(GetCurrentThread(),firstChoice,enabled);
#ifdef STARTUP_COMPLEMENT
                readPreference();
                if(enabled && !primary.error)
                    initialSet.enter(scores,ids,GetCurrentThread(),firstChoice,guardMain);
#endif
            }
        }catch(...){primary.error=9;}
        primaryCpu=GetCurrentProcessorNumber();
        primaryStart=Clock::now();
        mainCycles=cycleStamp();
#endif
        before.take();
    }else if(m->type==Bus::kInputLoaded && owner==GetCurrentThreadId() && !installed){
#ifdef STARTUP_PLACEMENT
        endingCpu=GetCurrentProcessorNumber();
        mainMicro=std::chrono::duration_cast<std::chrono::microseconds>(Clock::now()-primaryStart).count();
        const auto finish=cycleStamp();
        mainCycles=mainCycles && finish>mainCycles?finish-mainCycles:0;
#ifdef STARTUP_COMPLEMENT
        firstReport=initialSet.finish();
#endif
        primary.release(GetCurrentThread());
#ifdef STARTUP_SUITE_MODULE
        // Even a late legacy conflict must restore the main thread first.
        if(!startup::suite::settings().allows(startup::suite::Module::Placement))return;
#endif
        if(GetModuleHandleW(L"SkyrimStartupSchedule.dll") || primary.error || !primary.restored)return;
#endif
        try{
#ifndef STARTUP_PLACEMENT
            enabled=std::filesystem::is_regular_file(L"Data\\SKSE\\Plugins\\SkyrimStartupSchedule.fast");
#endif
            ranked=rank();
#ifdef STARTUP_LOADER_WINDOW
            if(ranked && enabled)input.take();
#endif
            installed=install();
        }catch(...){installed=false;}
        SKSE::log::info("Schedule0 pid={} main={} fast={} ranked={} armed={}",GetCurrentProcessId(),
                        owner,int(enabled),int(ranked),int(installed));
#ifdef STARTUP_HANDOFF
        transfer.start();
#endif
    }else if(m->type==Bus::kDataLoaded){
#ifdef STARTUP_PLACEMENT
        if(ready.load(std::memory_order_acquire) && record.tid==GetCurrentThreadId()){
            workerCpu=GetCurrentProcessorNumber();
            workerMask=startup::placement::mask(GetCurrentThread());
        }
#endif
#ifndef STARTUP_SUITE_MODULE
        static Menu sink;
        if(auto ui=RE::UI::GetSingleton())ui->AddEventSink(&sink);
#endif
    }
}
}

#ifdef STARTUP_SUITE_MODULE
namespace startup::suite::Placement {
    void onLoad() { before.take(); }
    void onPostPostLoad(Message* m) { listen(m); }
    void onInputLoaded(Message* m) { listen(m); }
    void onDataLoaded(Message* m) { listen(m); }
    void onMainMenu() { summary(); }
}
#else
SKSE_PLUGIN_VERSION = [] {
    SKSE::PluginVersionData v{};
    v.PluginName(name);
    v.PluginVersion(version);
    v.CompatibleVersions({runtime});
    return v;
}();
SKSE_PLUGIN_QUERY(const SKSE::QueryInterface* skse, SKSE::PluginInfo* info) {
    if (!skse || !info || skse->IsEditor() || skse->RuntimeVersion()!=runtime) return false;
    *info={SKSE::PluginInfo::kVersion,name,version.pack()};
    return true;
}
SKSE_PLUGIN_LOAD(const SKSE::LoadInterface* skse) {
    if (!skse || skse->IsEditor() || skse->RuntimeVersion()!=runtime) return false;
    SKSE::Init(skse,{.logName=name});
#ifdef STARTUP_PLACEMENT
    before.take();
#endif
    const auto* bus=SKSE::GetMessagingInterface();
    return bus && bus->RegisterListener(listen);
}
#endif
