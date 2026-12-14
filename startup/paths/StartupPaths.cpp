// Optional benchmark coordinator. Only the process with this SKSE client
// measures file routing. End measurement at the first real menu.
#include "PCH.h"
#include <Windows.h>
#include <atomic>
#include <filesystem>

namespace {
constexpr auto runtime=SKSE::RUNTIME_SSE_1_6_1170;
constexpr char name[]="SkyrimStartupPaths";
constexpr REL::Version version{0,1,0,0};
using Update=BOOL(WINAPI*)(unsigned,unsigned);
Update notify{};
std::atomic_bool running{false};
unsigned mode{};
void stop(){
    if (running.exchange(false)) {
        const bool success=notify(0,mode)!=FALSE;
        SKSE::log::info("PathsEnd1 pid={} mode={} ok={}",GetCurrentProcessId(),mode,int(success));
    }
}
struct Menu final : RE::BSTEventSink<RE::MenuOpenCloseEvent> {
    RE::BSEventNotifyControl ProcessEvent(const RE::MenuOpenCloseEvent* e,
        RE::BSTEventSource<RE::MenuOpenCloseEvent>*) override {
        if (e && e->opening && e->menuName==RE::MainMenu::MENU_NAME) stop();
        return RE::BSEventNotifyControl::kContinue;
    }
};
void listen(SKSE::MessagingInterface::Message* m) {
    if (!m) return;
    using Bus=SKSE::MessagingInterface;
    if (m->type==Bus::kPostPostLoad) {
        const auto h=GetModuleHandleW(L"usvfs_x64.dll");
        if (!h) return;
        notify=reinterpret_cast<Update>(GetProcAddress(h,"usvfsStartupPathsV1"));
        if (!notify) return;
        try {
            const bool check=std::filesystem::is_regular_file(L"Data\\SKSE\\Plugins\\SkyrimStartupPaths.audit");
            const bool fast=std::filesystem::is_regular_file(L"Data\\SKSE\\Plugins\\SkyrimStartupPaths.fast");
            if(check && fast) return;
            mode=check?1:fast?2:0;
        } catch(...) { return; }
        if (!notify(1,mode)) return;
        running.store(true);
    } else if (running.load() && m->type==Bus::kInputLoaded) {
        notify(2,mode);
    } else if (running.load() && m->type==Bus::kDataLoaded) {
        notify(3,mode);
        static Menu sink;
        if(auto* ui=RE::UI::GetSingleton()) ui->AddEventSink(&sink);
        else stop();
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
SKSE_PLUGIN_QUERY(const SKSE::QueryInterface* skse, SKSE::PluginInfo* info) {
    if (!skse || !info || skse->IsEditor() || skse->RuntimeVersion()!=runtime) return false;
    *info={SKSE::PluginInfo::kVersion,name,version.pack()};
    return true;
}
SKSE_PLUGIN_LOAD(const SKSE::LoadInterface* skse) {
    if (!skse || skse->IsEditor() || skse->RuntimeVersion()!=runtime) return false;
    SKSE::Init(skse,{.logName=name});
    const auto* bus=SKSE::GetMessagingInterface();
    return bus && bus->RegisterListener(listen);
}
