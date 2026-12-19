// Startup-only experiment. TESInitThread has a separate message pump from VMInit.
// Leave all other waits and the original Peek/Translate/Dispatch calls untouched.
#include "PCH.h"
#include <Windows.h>
#include <atomic>
#include <chrono>
#include <cstring>
#include <filesystem>
#ifdef STARTUP_SUITE_MODULE
#include "../suite/SuiteModules.h"
#endif

namespace {
    constexpr char name[] = "SkyrimStartupWait";
    constexpr auto runtime = SKSE::RUNTIME_SSE_1_6_1170;
    constexpr REL::Version version{0,1,0,0};
    using Clock = std::chrono::steady_clock;
    using U64 = std::uint64_t;
    using Sink = RE::BSTEventSink<RE::MenuOpenCloseEvent>;
    using Event = RE::MenuOpenCloseEvent;

    // Only the main thread owns the timing and counters.
    DWORD owner{};
    Clock::time_point started{};
    U64 startedCpu{}, calls{}, timeouts{}, notified{}, failures{};
    std::atomic_bool active{false};
    std::atomic_bool reported{false};
    bool enabled{}, installed{};

    U64 cpu() noexcept {
        FILETIME a{}, b{}, k{}, u{};
        if (!GetThreadTimes(GetCurrentThread(),&a,&b,&k,&u)) return 0;
        const auto ticks=[](FILETIME x) {
            return (static_cast<U64>(x.dwHighDateTime)<<32)|x.dwLowDateTime;
        };
        return (ticks(k)+ticks(u))/10;
    }

    void WINAPI waitForInput(DWORD ms) noexcept {
        if (ms || !active.load(std::memory_order_acquire) || GetCurrentThreadId()!=owner) {
            Sleep(ms);
            return;
        }
        ++calls;
        const auto last=GetLastError();
        // Only lengthen idle waits. Pending UI input still wakes the owner immediately.
#ifdef STARTUP_PIPELINE_TRIAL
        constexpr DWORD timeout = 4;
#else
        constexpr DWORD timeout = 1;
#endif
        const auto why=MsgWaitForMultipleObjectsEx(0,nullptr,timeout,QS_ALLINPUT,MWMO_INPUTAVAILABLE);
        if (why==WAIT_TIMEOUT) ++timeouts;
        else if (why==WAIT_OBJECT_0) ++notified;
        else {
            ++failures;
            active.store(false,std::memory_order_release);
            Sleep(0);
        }
        SetLastError(last);
    }

    U64 block(std::uintptr_t at) noexcept {
        U64 h=0xcbf29ce484222325ull;
        auto ptr=reinterpret_cast<const unsigned char*>(at-10);
        for (int i=0;i<32;++i) h=(h^ptr[i])*0x100000001b3ull;
        return h;
    }

    bool install() {
        const auto& module=REL::Module::get();
        const auto image=module.base();
        std::uintptr_t call{}, sleepSlot{};
#ifdef STARTUP_UNIVERSAL
        if (module.version()==SKSE::RUNTIME_SSE_1_5_97) {
            // SE calls a separate TESInitThread message pump immediately after starting the worker.
            const auto pump=REL::ID(35632).address();
            if (pump!=image+0x5b8620 ||
                block(pump+0x17)!=0x088c8f09972ba92cfull ||
                block(pump+0x52)!=0x4acea33fc550cdd1ull ||
                block(pump+0x8b)!=0x2174e099927e07ffull) return false;
            const auto dispatch=image+0x5af071;
            const auto* dispatchBytes=reinterpret_cast<const unsigned char*>(dispatch);
            std::int32_t displacement{};
            std::memcpy(&displacement,dispatchBytes+1,sizeof(displacement));
            if (dispatchBytes[0]!=0xe8 || dispatch+5+displacement!=pump) return false;
            call=pump+0x17;
            sleepSlot=image+0x1509500;
        } else
#endif
#ifdef STARTUP_RUNTIME_170104
        if (module.version()==SKSE::RUNTIME_SSE_1_7_104) {
            const auto init=REL::ID(36548).address();
            if (init!=image+0x653b40) return false;
            call=init+1044;
            if (block(call)!=0xdebf601e3e7888adull ||
                block(init+1103)!=0xf18bcecb039a5691ull ||
                block(init+1163)!=0x83ca2cc2f73fd8fcull) return false;
            sleepSlot=image+0x17c8448;
        } else
#endif
        {
            if (module.version()!=runtime) return false;
            const auto init=REL::ID(36548).address();
            if (init!=image+0x641190) return false;
            call=init+1044;
            if (block(call)!=0x4d4fbee1a1db0bd3ull ||
                block(init+1103)!=0xf5c7f19df80e6a0bull ||
                block(init+1163)!=0xa752f8c30e22d472ull) return false;
            sleepSlot=image+0x174f4c0;
        }
        const auto p=reinterpret_cast<const unsigned char*>(call);
        if (p[0]!=0xff || p[1]!=0x15) return false;
        std::int32_t delta{};
        std::memcpy(&delta,p+2,sizeof(delta));
        const auto slot=call+6+delta;
        if (slot!=sleepSlot) return false;
        auto actual=*reinterpret_cast<decltype(&Sleep) const*>(slot);
        if (actual!=&Sleep) return false;
        if (!enabled) return true;
#ifndef STARTUP_SUITE_MODULE
        SKSE::AllocTrampoline(32);
#endif
        SKSE::GetTrampoline().write_call<6>(call,waitForInput);
        active.store(true,std::memory_order_release);
        return true;
    }

    void report() {
        if (reported.exchange(true)) return;
        active.store(false,std::memory_order_release);
        if (GetCurrentThreadId()!=owner) {
            SKSE::log::warn("Unexpected menu thread");
            return;
        }
        const auto wall=std::chrono::duration_cast<std::chrono::microseconds>(Clock::now()-started);
        const auto end=cpu();
        SKSE::log::info("InitWait1 pid={} tid={} fast={} guard={} calls={} timeout={} input={} errors={} cpu_us={} wall_us={}",
            GetCurrentProcessId(),owner,int(enabled),int(installed),calls,timeouts,notified,failures,
            (startedCpu && end>startedCpu)?end-startedCpu:0,wall.count());
    }

#ifndef STARTUP_SUITE_MODULE
    struct Menu final : Sink {
        RE::BSEventNotifyControl ProcessEvent(const Event* e, RE::BSTEventSource<Event>*) override {
            if (e && e->opening && e->menuName==RE::MainMenu::MENU_NAME) report();
            return RE::BSEventNotifyControl::kContinue;
        }
    };
#endif

    void onMessage(SKSE::MessagingInterface::Message* m) {
        using Bus=SKSE::MessagingInterface;
        if (!m) return;
        if (m->type==Bus::kInputLoaded && !owner) {
            owner=GetCurrentThreadId();
            started=Clock::now();
            startedCpu=cpu();
            try {
#ifdef STARTUP_SUITE_MODULE
                enabled=startup::suite::settings().allows(startup::suite::Module::InitWait);
#else
                enabled=std::filesystem::is_regular_file(L"Data\\SKSE\\Plugins\\SkyrimStartupWait.fast");
#endif
                installed=install();
            } catch (...) {
                active.store(false,std::memory_order_release);
                installed=false;
            }
            if (!installed) SKSE::log::warn("No compatible initialization loop. Leaving unchanged.");
#ifndef STARTUP_SUITE_MODULE
        } else if (m->type==Bus::kDataLoaded) {
            static Menu sink;
            if (auto* ui=RE::UI::GetSingleton()) ui->AddEventSink(&sink);
#endif
        }
    }
}

#ifdef STARTUP_SUITE_MODULE
namespace startup::suite::InitWait {
    void onInputLoaded(Message* m) { onMessage(m); }
    void onMainMenu() { report(); }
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
    const auto* bus=SKSE::GetMessagingInterface();
    return bus && bus->RegisterListener(onMessage);
}
#endif
