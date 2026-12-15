// Only the thread executing this SKSE listener. Finish before the post-load helper.
#include "PCH.h"
#ifdef STARTUP_SUITE_MODULE
#include "../suite/SuiteModules.h"
#endif
#include "Placement.h"
#include "RecentActivity.h"
#if defined(STARTUP_EARLY_CORE)
#  include "ScopedCpuSets.h"
#endif
#if defined(STARTUP_COMPILER_TRAINING)
#  include "../compiler/ProfileRuntime.h"
#endif
#include <chrono>
#include <filesystem>
#include <thread>

namespace {
using namespace startup::schedule;
using Timer=std::chrono::steady_clock;
constexpr auto name="ActiveStartup";
constexpr auto runtime=SKSE::RUNTIME_SSE_1_6_1170;
constexpr REL::Version version{0,1,0,0};

struct Mark {
    ULONG64 cycles{},kernel{},user{};
    Timer::time_point at{};
    void sample(){
        FILETIME start{},end{},kt{},ut{};
        auto value=[](FILETIME v) {return (static_cast<ULONG64>(v.dwHighDateTime)<<32)|v.dwLowDateTime;};
        at=Timer::now();
        QueryThreadCycleTime(GetCurrentThread(),&cycles);
        if(GetThreadTimes(GetCurrentThread(),&start,&end,&kt,&ut)){
            kernel=value(kt);
            user=value(ut);
        }
    }
};
Mark start;
startup::placement::Placement early;
bool enabled{},ranked{},finished{};
DWORD owner{},chosen{none},initialCpu{};
int priority{};
long long prepareUs{};
#if defined(STARTUP_EARLY_CORE)
Scope earlySet;
CpuIds earlyIds{};
bool requested() noexcept {
    const auto before=GetLastError();
    const auto marker=[](const wchar_t* path) noexcept {
        const DWORD a=GetFileAttributesW(path);
        return a!=INVALID_FILE_ATTRIBUTES && !(a&(FILE_ATTRIBUTE_DIRECTORY|FILE_ATTRIBUTE_REPARSE_POINT));
    };
    const bool on=marker(L"Data\\SKSE\\Plugins\\SkyrimStartupPlacement.separate") &&
                  marker(L"Data\\SKSE\\Plugins\\SkyrimStartupPlacement.separateMain");
    SetLastError(before);
    return on;
}
#endif

void listen(SKSE::MessagingInterface::Message* msg){
#if defined(STARTUP_COMPILER_TRAINING)
    startup::compiler::registerMenu(msg);
#endif
    using Bus=SKSE::MessagingInterface;
    if(!msg || finished || GetCurrentThreadId()!=owner ||
       (msg->type!=Bus::kPostPostLoad && msg->type!=Bus::kInputLoaded))return;
    finished=true;
    Mark stop;
    stop.sample();
    auto cpu=GetCurrentProcessorNumber();
#if defined(STARTUP_EARLY_CORE)
    // Stop before restoring the owner thread. The next initialization stage
    // measures CPU availability and makes its own independent selection.
    const auto set=earlySet.finish();
#endif
    early.release(GetCurrentThread());
#if defined(STARTUP_EARLY_CORE)
    SKSE::log::info("EarlySet1 pid={} active={} choice={} cores={} mask={} other={} room={} assigned={} left={} restored={} expired={} err={} sibling={} peer={}",
        GetCurrentProcessId(),set.active,set.chosen,set.plan.cores,set.plan.primary,set.plan.others,
        set.plan.room,set.applied,set.remaining,set.restored,set.timeout,set.error,set.siblingIdle,set.peerIdle);
#endif
    auto diff=[](ULONG64 a,ULONG64 b){return a>b?a-b:0;};
    SKSE::log::info("EarlyPlace1 pid={} tid={} fast={} ranked={} err={} start={} end={} choice={} before={} during={} restored={} priority={} lastpriority={} stage={} init={} us={} cycles={} kernel={} user={}",
        GetCurrentProcessId(),owner,int(enabled),int(ranked),early.error,initialCpu,cpu,chosen,
        early.initial,early.applied,early.restored,priority+16,GetThreadPriority(GetCurrentThread())+16,
        int(msg->type==Bus::kPostPostLoad),prepareUs,
        std::chrono::duration_cast<std::chrono::microseconds>(stop.at-start.at).count(),
        diff(stop.cycles,start.cycles),diff(stop.kernel,start.kernel)/10,diff(stop.user,start.user)/10);
}
} // namespace

#ifdef STARTUP_SUITE_MODULE
namespace startup::suite::ActiveStartup {
void onPostPostLoad(Message* m) { listen(m); }
void onInputLoaded(Message* m) { listen(m); }
void onLoad() {
#else
SKSE_PLUGIN_VERSION = [] {
    SKSE::PluginVersionData v{};
    v.PluginName(name);
    v.PluginVersion(version);
    v.CompatibleVersions({runtime});
    return v;
}();

SKSE_PLUGIN_QUERY(const SKSE::QueryInterface* skse, SKSE::PluginInfo* info) {
    if(!skse || !info || skse->IsEditor() || skse->RuntimeVersion()!=runtime)return false;
    *info={SKSE::PluginInfo::kVersion,name,version.pack()};
    return true;
}

SKSE_PLUGIN_LOAD(const SKSE::LoadInterface* skse){
    if(!skse || skse->IsEditor() || skse->RuntimeVersion()!=runtime)return false;
#endif
    const auto before=Timer::now();
    Snapshot baseline;
    baseline.take();
#ifndef STARTUP_SUITE_MODULE
    SKSE::Init(skse,{.logName=name});
#if defined(STARTUP_COMPILER_TRAINING)
    const bool profiled=startup::compiler::train();
    startup::compiler::ready=profiled;
    SKSE::log::info("TrainingRuntime1 pid={} active={}",GetCurrentProcessId(),int(profiled));
#endif
    const auto* bus=SKSE::GetMessagingInterface();
    if(!bus || !bus->RegisterListener(listen))return false;
#endif
    const auto thread=GetCurrentThread();
    owner=GetCurrentThreadId();
    priority=GetThreadPriority(thread);
    try{
        // Keep both control and treatment in the same build. Timing includes this interval.
#ifdef STARTUP_SUITE_MODULE
        enabled=settings().allows(Module::ActiveStartup);
#else
        enabled=std::filesystem::is_regular_file(L"Data\\SKSE\\Plugins\\ActiveStartup.fast");
#endif
        if(baseline.ok && startup::placement::defaults(thread)){
            std::this_thread::sleep_until(before+std::chrono::milliseconds(16));
            Slots scores{};
#if defined(STARTUP_EARLY_CORE)
            ranked=rankScores(baseline,scores,&earlyIds);
#else
            ranked=rankScores(baseline,scores);
#endif
            if(ranked){
                chosen=startup::schedule::select(scores,preferred(thread));
                if(chosen!=none)early.select(thread,chosen,enabled);
#if defined(STARTUP_EARLY_CORE)
                if(enabled && chosen!=none && !early.error)
                    earlySet.enter(scores,earlyIds,thread,chosen,requested(),30000);
#endif
            }
        }
    }catch(...){early.error=9;}
    initialCpu=GetCurrentProcessorNumber();
    start.sample();
    prepareUs=std::chrono::duration_cast<std::chrono::microseconds>(start.at-before).count();
#ifdef STARTUP_SUITE_MODULE
}
#else
    return true;
#endif
}
