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
#include "Protocol.h"

namespace {
using namespace startup::traffic;
constexpr char name[] = "SkyrimStartupTraffic";
constexpr auto runtime = SKSE::RUNTIME_SSE_1_6_1170;
constexpr REL::Version localVersion{0,1,0,0};
Recorder* rec{};
Configure configure{};
struct Sample { U count{},total{},high{}; void add(I t) { ++count; total+=t; if(high<t) high=t; } };
using Key=std::tuple<I,I,I,Kind>;
struct Symbol { std::string module; I func{}; };

// Convert sampled return sites to names and function ranges only after collection.
Symbol symbol(void* address) {
    HMODULE module{};
    if (!GetModuleHandleExW(GET_MODULE_HANDLE_EX_FLAG_FROM_ADDRESS,
           reinterpret_cast<LPCWSTR>(address),&module)) return {};
    char path[MAX_PATH+1]{};
    DWORD n=GetModuleFileNameA(module,path,MAX_PATH);
    DWORD64 base{};
    auto fn=RtlLookupFunctionEntry(reinterpret_cast<DWORD64>(address)-1,&base,nullptr);
    I rva=fn&&base==reinterpret_cast<DWORD64>(module)?fn->BeginAddress:
        static_cast<I>(reinterpret_cast<DWORD64>(address)-reinterpret_cast<DWORD64>(module));
    FreeLibrary(module);
    if (!n || n>=MAX_PATH) return {};
    std::string leaf(path,n);
    leaf.erase(0,leaf.find_last_of("\\/")+1);
    for(auto& ch:leaf) {
        if(ch>='A' && ch<='Z') ch+=32;
        if(ch<=' ' || static_cast<unsigned char>(ch)>126) ch='_';
    }
    if(leaf=="ntdll.dll"||leaf=="kernel32.dll"||leaf=="kernelbase.dll"||
       leaf=="usvfs_x64.dll"||leaf=="ucrtbase.dll"||leaf=="msvcp140.dll"||
       leaf=="vcruntime140.dll"||leaf=="msvcp140_1.dll"||leaf=="vcruntime140_1.dll"||
       leaf=="shlwapi.dll"||leaf=="shell32.dll") return {};
    return {leaf,rva};
}

void finish() {
    if (!rec || !configure || !configure(nullptr,sizeof(Recorder))) return;
    auto end=clockNs();
    while(rec->writers.load()!=0) std::this_thread::yield();
    const auto count=rec->cursor.load();
    std::unordered_map<void*,Symbol> symbols;
    std::map<Key,Sample> bins;
    std::map<std::tuple<Key,std::string,I>,Sample> samples;
    for(I i=0;i<std::min(count,capacity);++i){
        auto& e=rec->data[i];
        Key k{e.phase,e.thread,e.beginUs/500000,e.kind};
        bins[k].add(e.elapsedNs);
        if(i%stride!=17)continue;
        auto& stack=rec->paths[i/stride];
        Symbol chosen{"unknown",0};
        for (I j=0;j<e.count && j<depth;++j) {
            const auto ptr=stack.stack.frames[j];
            auto [where,inserted]=symbols.try_emplace(ptr);
            if (inserted) where->second=symbol(ptr);
            if (where->second.module.empty()) continue;
            chosen=where->second;
            break;
        }
        std::get<2>(k)=0;
        samples[{k,chosen.module,chosen.func}].add(e.elapsedNs);
    }
    std::ostringstream os;
    for (const auto& [k,c]:bins) {
        const auto& [phase,tid,ep,kind]=k;
        os<<"F "<<phase<<' '<<tid<<' '<<ep<<' '<<labels[static_cast<I>(kind)]
          <<' '<<c.count<<' '<<c.total<<' '<<c.high<<'\n';
    }
    for(const auto& [id,c]:samples) {
        const auto& [k,mod,rva]=id;
        const auto& [phase,tid,ep,kind]=k;
        os<<"S "<<phase<<' '<<tid<<' '<<labels[static_cast<I>(kind)]<<' '<<mod
          <<' '<<rva<<' '<<c.count<<' '<<c.total<<' '<<c.high<<'\n';
    }
    SKSE::log::info("FLOW1 {} {} {} {} {} {}\n{}ENDFLOW1 {} {}",
        GetCurrentProcessId(),count,capacity,rec->sample.load(),end-rec->start,clockNs()-end,
        std::move(os).str(),bins.size(),samples.size());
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
    SKSE::log::info("FLOWPHASE {} {} {}",phase,GetCurrentThreadId(),clockNs()-rec->start);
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
    configure=reinterpret_cast<Configure>(GetProcAddress(module,"usvfsMeasureStartupV1"));
    auto* bus=SKSE::GetMessagingInterface();
    if(!configure||!bus||!bus->RegisterListener(listen))return true;
    auto* data=new(std::nothrow) Recorder;
    if(!data)return true;
    data->version=startup::traffic::version;
    data->cursor=0; data->sample=0; data->writers=0; data->phase=0;
    data->start=clockNs();
    if(!configure(data,sizeof(Recorder))) { delete data;return true; }
    rec=data;
    SKSE::log::info("FLOWPHASE 0 {} 0",GetCurrentThreadId());
    return true;
}
