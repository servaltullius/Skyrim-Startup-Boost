// SKSE startup diagnostic. Does not change any engine code or file operation.
#include "PCH.h"
#include <Windows.h>
#include <algorithm>
#include <map>
#include <sstream>
#include <string>
#include <tuple>
#include <unordered_map>
#include <thread>
#include <unordered_set>
#include "Profiles.h"

namespace {
using namespace startup::census;
#ifdef STARTUP_FILECOST
constexpr char name[] = "ActiveFileCost";
constexpr char symbol[] = "usvfsStartupCostV1";
using Key=std::tuple<I,I,Kind,Root,Ext,I,I>;
#else
constexpr char name[] = "SkyrimStartupCensus";
constexpr char symbol[] = "usvfsStartupCensusV1";
using Key=std::tuple<I,I,Kind,Root,Ext>;
#endif
constexpr auto runtime = SKSE::RUNTIME_SSE_1_6_1170;
constexpr REL::Version localVersion{0,1,0,0};
Recorder* rec{};
Configure configure{};
struct Stats {
    U count{},total{},high{},duplicates{},duplicateNs{},missing{};
    std::unordered_set<U> names;
    void record(const Entry& e) {
        ++count;
        total+=e.elapsedNs;
        if(e.elapsedNs>high)high=e.elapsedNs;
        if(!e.group.identity) ++missing;
        else if(!names.insert(e.group.identity).second) {
            ++duplicates;
            duplicateNs+=e.elapsedNs;
        }
    }
};
void finish() {
    if (!rec || !configure || !configure(nullptr,sizeof(Recorder))) return;
    auto end=clockNs();
    while(rec->writers.load()!=0) std::this_thread::yield();
    const auto count=rec->cursor.load();
    std::map<Key,Stats> bins;
    for(I i=0;i<std::min(count,capacity);++i){
        auto& e=rec->data[i];
#ifdef STARTUP_FILECOST
        Key k{e.phase,e.thread,e.kind,e.group.root,e.group.kind,e.reserved,e.beginUs/1000000};
#else
        Key k{e.phase,e.thread,e.kind,e.group.root,e.group.kind};
#endif
        bins[k].record(e);
        e.group.identity=0;
    }
    std::ostringstream os;
    for (auto& [k,c]:bins) {
#ifdef STARTUP_FILECOST
        const auto& [phase,tid,kind,root,ext,outcome,second]=k;
        os<<"F "<<second<<' '<<outcome<<' ';
#else
        const auto& [phase,tid,kind,root,ext]=k;
        os<<"C ";
#endif
        os<<phase<<' '<<tid<<' '<<labels[static_cast<I>(kind)]
          <<' '<<roots[static_cast<I>(root)]<<' '<<kinds[static_cast<I>(ext)]
          <<' '<<c.count<<' '<<c.total<<' '<<c.high<<' '<<c.names.size()<<' '<<c.duplicates
          <<' '<<c.duplicateNs<<' '<<c.missing<<'\n';
    }
    SKSE::log::info("CEN1 {} {} {} {} {}\n{}ENDCEN1 {}",
        GetCurrentProcessId(),count,capacity,end-rec->start,clockNs()-end,
        std::move(os).str(),bins.size());
}
struct Menu final : RE::BSTEventSink<RE::MenuOpenCloseEvent> {
    RE::BSEventNotifyControl ProcessEvent(const RE::MenuOpenCloseEvent* event,
        RE::BSTEventSource<RE::MenuOpenCloseEvent>*) override {
        if (event && event->opening && event->menuName==RE::MainMenu::MENU_NAME) {
            try{finish();}catch(...){SKSE::log::error("Flow summary failed");}
        }
        return RE::BSEventNotifyControl::kContinue;
    }
};

void listen(SKSE::MessagingInterface::Message* m) {
    using Bus=SKSE::MessagingInterface;
    if (!m || !rec) return;
    I phase{};
    switch(m->type) {
    case Bus::kPostPostLoad: phase=1;break;
    case Bus::kInputLoaded: phase=2;break;
    case Bus::kDataLoaded: {
        phase=3;
        static Menu sink;
        if(auto* ui=RE::UI::GetSingleton())ui->AddEventSink(&sink);
        break;
    }
    default:return;
    }
    rec->phase.store(phase);
    SKSE::log::info("CENPHASE {} {} {}",phase,GetCurrentThreadId(),clockNs()-rec->start);
}
}

SKSE_PLUGIN_VERSION=[]{
    SKSE::PluginVersionData v{};
    v.PluginName(name);
    v.PluginVersion(localVersion);
    v.CompatibleVersions({runtime});
    return v;
}();
SKSE_PLUGIN_QUERY(const SKSE::QueryInterface* skse, SKSE::PluginInfo* info) {
    if (!skse||!info||skse->IsEditor()||skse->RuntimeVersion()!=runtime) return false;
    *info={SKSE::PluginInfo::kVersion,name,localVersion.pack()};
    return true;
}
SKSE_PLUGIN_LOAD(const SKSE::LoadInterface* skse) {
    if(!skse||skse->IsEditor()||skse->RuntimeVersion()!=runtime)return false;
    SKSE::Init(skse,{.logName=name});
    auto module=GetModuleHandleW(L"usvfs_x64.dll");
    if (!module) return true;
    configure=reinterpret_cast<Configure>(GetProcAddress(module,symbol));
    auto* bus=SKSE::GetMessagingInterface();
    if(!configure||!bus||!bus->RegisterListener(listen))return true;
    auto* data=new(std::nothrow) Recorder;
    if(!data)return true;
    data->version=startup::census::version;
    data->cursor=0; data->writers=0; data->phase=0;
    data->start=clockNs();
    if(!configure(data,sizeof(Recorder))) { delete data;return true; }
    rec=data;
    SKSE::log::info("CENPHASE 0 {} 0",GetCurrentThreadId());
    return true;
}
