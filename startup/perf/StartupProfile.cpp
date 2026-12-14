// Private startup timing client for Steam 1.6.1170. No hooks or game state writes.
// Sample only busy threads of this process. No stack, registers or paths in the log.
#include "PCH.h"
#include <Windows.h>
#include <TlHelp32.h>
#include <map>
#include <vector>
#include <algorithm>
#include <atomic>
#include <thread>
#include <sstream>
#include <chrono>

namespace {
    constexpr auto runtime = SKSE::RUNTIME_SSE_1_6_1170;
    constexpr char name[] = "SkyrimStartupProfile";
    constexpr REL::Version version{0,1,0,0};
    using Clock = std::chrono::steady_clock;
    std::atomic_uint phase{};
    struct Busy {
        HANDLE h{};
        ULONG64 last{};
        DWORD id{};
    };
    struct Row {
        DWORD tid;
        unsigned epoch, stage;
        DWORD64 pc;
    };

    // The sampled thread may own allocator or loader locks. The pause contains
    // just a context query, never logging, symbolization, or allocation.
    DWORD64 sample(HANDLE h) noexcept
    {
        CONTEXT c{};
        c.ContextFlags=CONTEXT_CONTROL;
        if (SuspendThread(h)==DWORD(-1)) return 0;
        const BOOL ok=GetThreadContext(h,&c);
        ResumeThread(h);
        return ok ? c.Rip : 0;
    }

    void collect(std::stop_token stop)
    {
        auto start=Clock::now(), refresh=start;
        const auto pid=GetCurrentProcessId(), self=GetCurrentThreadId();
        std::vector<Busy> threads;
        std::vector<Row> rows;
        rows.reserve(120000);
        std::vector<std::pair<ULONG64,Busy*>> current;
        while (!stop.stop_requested() && Clock::now()-start < std::chrono::minutes(4)
               && rows.size()<rows.capacity()-4) {
            auto now=Clock::now();
            if (now>=refresh) {
                refresh=now+std::chrono::milliseconds(125);
                std::erase_if(threads,[](const auto& w){
                    if (WaitForSingleObject(w.h,0)!=WAIT_OBJECT_0) return false;
                    CloseHandle(w.h);
                    return true;
                });
                const auto snap=CreateToolhelp32Snapshot(TH32CS_SNAPTHREAD,0);
                if (snap!=INVALID_HANDLE_VALUE) {
                    THREADENTRY32 e{sizeof(THREADENTRY32)};
                    for (BOOL valid=Thread32First(snap,&e);valid;valid=Thread32Next(snap,&e)) {
                        const DWORD id=e.th32ThreadID;
                        if (e.th32OwnerProcessID!=pid || id==self ||
                            std::ranges::any_of(threads,[id](const auto& t){return t.id==id;})) continue;
                        HANDLE h=OpenThread(THREAD_QUERY_LIMITED_INFORMATION|SYNCHRONIZE|
                            THREAD_GET_CONTEXT|THREAD_SUSPEND_RESUME,FALSE,id);
                        if (!h) continue;
                        ULONG64 cpu{};
                        if (GetProcessIdOfThread(h)!=pid || !QueryThreadCycleTime(h,&cpu)) CloseHandle(h);
                        else threads.push_back({h,cpu,id});
                    }
                    CloseHandle(snap);
                }
            }
            current.clear();
            for (auto& t : threads) {
                ULONG64 cycles{};
                if (!QueryThreadCycleTime(t.h,&cycles)) continue;
                auto prev=std::exchange(t.last,cycles);
                if (cycles>prev+2200000) current.emplace_back(cycles-prev,&t);
            }
            std::ranges::sort(current,[](const auto& x, const auto& y){return x.first>y.first;});
            const auto elapsed=std::chrono::duration_cast<std::chrono::milliseconds>(now-start).count();
            const auto epoch=static_cast<unsigned>(elapsed/500);
            const auto stage=phase.load();
            for (size_t i=0;i<std::min<size_t>(current.size(),4);++i) {
                auto t=current[i].second;
                if (auto pc=sample(t->h)) rows.push_back({t->id,epoch,stage,pc});
            }
            Sleep(5);
        }
        for (const auto& t:threads) CloseHandle(t.h);
        using Key=std::tuple<unsigned,unsigned,DWORD,std::string,DWORD>;
        std::map<Key,unsigned> bins;
        for (auto r:rows) {
            DWORD64 base{};
            auto fn=RtlLookupFunctionEntry(r.pc,&base,nullptr);
            if (!fn || !base) continue;
            char leaf[MAX_PATH]{};
            if (!GetModuleFileNameA(reinterpret_cast<HMODULE>(base),leaf,MAX_PATH-1)) continue;
            std::string_view mod(leaf);
            mod.remove_prefix(mod.find_last_of('\\')+1);
            ++bins[{r.stage,r.epoch,r.tid,std::string(mod),fn->BeginAddress}];
        }
        std::ostringstream report;
        for (const auto& [k,v]:bins) {
            const auto& [s,t,id,mod,fn]=k;
            report << s << '\t' << t << '\t' << id << '\t' << mod << '\t' << fn << '\t' << v << '\n';
        }
        SKSE::log::info("PERF1\t{}\t{}\n{}ENDPERF\t{}",pid,rows.size(),std::move(report).str(),bins.size());
    }

    std::jthread worker;
    struct Listener final : RE::BSTEventSink<RE::MenuOpenCloseEvent> {
        RE::BSEventNotifyControl ProcessEvent(const RE::MenuOpenCloseEvent* ev,
            RE::BSTEventSource<RE::MenuOpenCloseEvent>*) override {
            if (ev && ev->opening && ev->menuName==RE::MainMenu::MENU_NAME && worker.joinable()) {
                worker.request_stop();
                worker.join();
            }
            return RE::BSEventNotifyControl::kContinue;
        }
    };
    void onMessage(SKSE::MessagingInterface::Message* m) {
        using Bus=SKSE::MessagingInterface;
        if (!m) return;
        if (m->type==Bus::kPostPostLoad && !worker.joinable()) {
            worker=std::jthread(collect);
        } else if (m->type==Bus::kInputLoaded) phase=1;
        else if (m->type==Bus::kDataLoaded) {
            phase=2;
            static Listener listener;
            if (auto* ui=RE::UI::GetSingleton()) ui->AddEventSink(&listener);
        }
    }
}

SKSE_PLUGIN_VERSION = [] {
    SKSE::PluginVersionData v{};
    v.PluginName(name);
    v.PluginVersion(version);
    v.CompatibleVersions({runtime});
    return v;
}();

SKSE_PLUGIN_QUERY(const SKSE::QueryInterface* skse, SKSE::PluginInfo* info)
{
    if (!skse || !info || skse->IsEditor() || skse->RuntimeVersion()!=runtime) return false;
    *info={SKSE::PluginInfo::kVersion,name,version.pack()};
    return true;
}

SKSE_PLUGIN_LOAD(const SKSE::LoadInterface* skse)
{
    if (!skse || skse->IsEditor() || skse->RuntimeVersion()!=runtime) return false;
    SKSE::Init(skse,{.logName=name});
    const auto* bus=SKSE::GetMessagingInterface();
    return bus && bus->RegisterListener(onMessage);
}
