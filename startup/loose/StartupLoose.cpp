// Retained only to diagnose trial 42. See verification/loose/RESULTS.md.
#error Retired incompatible traversal probe. Do not build or load into the game.
#include "PCH.h"
#include <RE/L/LooseFileLocation.h>
#include <RE/L/LocationTraverser.h>
#include <chrono>
#include <filesystem>
#include "Scan.h"

namespace {
using namespace startup::loose;
using namespace RE::BSResource;
using Clock=std::chrono::steady_clock;
using U=std::uint64_t;
using Walk=ErrorCode(*)(LooseFileLocation*,const char*,LocationTraverser&);
constexpr auto runtime=SKSE::RUNTIME_SSE_1_6_1170;
constexpr char name[]="SkyrimStartupLoose";
constexpr REL::Version version{0,1,0,0};
Walk original{};
DWORD owner{};
std::atomic_bool enabled{};
thread_local bool inside{};
unsigned index{},mode{};

U since(Clock::time_point start) {
    return std::chrono::duration_cast<std::chrono::nanoseconds>(Clock::now()-start).count();
}

struct Probe final : LocationTraverser {
    LocationTraverser& out;
    LooseFileLocation* source;
    Fingerprint seen;
    std::vector<std::string> names;
    bool locationChanged{},failed{},keep{};
    Probe(LocationTraverser& into,LooseFileLocation* from,bool capture):
        out(into),source(from),keep(capture){}

    void ProcessName(const char* path,Location& where) override {
        if(&where!=source) locationChanged=true;
        if(!path) failed=true;
        if(!failed) {
            seen.append(path);
            if(keep) {
                try{names.emplace_back(path);}
                catch(...){failed=true;}
            }
        }
        out.ProcessName(path,where);
    }
};

std::string label(std::string_view path) {
    if(path.empty()) return "_empty";
    if(path.size()>80 || path.find_first_of(": \t\r\n")!=path.npos) return "_other";
    for(auto c:path) if(static_cast<unsigned char>(c)>=127 || c<32) return "_other";
    return std::string(path);
}

ErrorCode traverse(LooseFileLocation* self,const char* path,LocationTraverser& next) {
    if(!enabled.load(std::memory_order_acquire) || GetCurrentThreadId()!=owner || inside ||
       !self || !path) return original(self,path,next);
    struct Guard {
        Guard(){inside=true;}
        ~Guard(){inside=false;}
    } guard;
    const auto seq=index++;
    const auto start=Clock::now();
    const auto prior=GetLastError();
    const std::string_view raw(path);
    const std::string_view base(self->prefix.c_str()?self->prefix.c_str():"");
    std::unique_ptr<Scan> work;
    auto result=Result::invalidRequest;
    bool audit=mode==1;
    try {
        std::string sub(raw);
        std::replace(sub.begin(),sub.end(),'/','\\');
        std::string prefix(base);
        std::replace(prefix.begin(),prefix.end(),'/','\\');
        if(sub.ends_with("\\*"))sub.pop_back();
        if(mode && root(sub) && root(prefix)){
            work=std::make_unique<Scan>(prefix,sub);
            result=work->run(3);
        }
    } catch (...) { result=Result::resource; }
    const auto preparation=since(start);
    const bool use=mode==2 && result==Result::ok && work;
    Probe proxy(next,self,audit && work && result==Result::ok);
    SetLastError(prior);
    const auto delivery=Clock::now();
    ErrorCode rc{};
    if(use) {
        auto call=[&](const char* item){proxy.ProcessName(item,*self);};
        work->tree.walk(call);
        rc=ErrorCode::kNone;
    } else {
        rc=original(self,path,proxy);
    }
    const auto last=GetLastError();
    const auto duration=since(delivery);
    U compared{},different{};
    if (audit && work && result==Result::ok){
        auto compare=[&](const char* item) {
            if(compared>=proxy.names.size() || proxy.names[compared]!=item) ++different;
            ++compared;
        };
        work->tree.walk(compare);
        if(compared<proxy.names.size()) different+=proxy.names.size()-compared;
    }
    try {
        SKSE::log::info("TreeVisit1 {} {} {} {} {} {} {} {} {} {} {} {} {} {} {} {} {} {} {} {} {}",
            GetCurrentProcessId(),owner,mode,seq,label(base),label(raw),static_cast<unsigned>(result),
            static_cast<int>(rc),int(use),work?work->dirs.load():0u,work?work->parallel.load():0u,
            work?work->files.load():0u,preparation,duration,proxy.seen.names,proxy.seen.bytes,proxy.seen.hash,
            int(proxy.locationChanged),int(proxy.failed),compared,different);
    } catch (...) {}
    SetLastError(last);
    return rc;
}

bool arm(){
    if(original)return false;
    const bool audit=std::filesystem::is_regular_file(L"Data\\SKSE\\Plugins\\SkyrimStartupLoose.audit");
    const bool fast=std::filesystem::is_regular_file(L"Data\\SKSE\\Plugins\\SkyrimStartupLoose.fast");
    if(audit && fast)return false;
    mode=audit?1:fast?2:0;
    REL::Relocation<std::uintptr_t> table{LooseFileLocation::VTABLE[0]};
    const auto address=REL::ID(69989).address();
    const auto base=REL::Module::get().base();
    if(table.address()!=base+0x1786260 || address!=base+0xd10300 ||
       reinterpret_cast<const std::uintptr_t*>(table.address())[5]!=address)return false;
    owner=GetCurrentThreadId();
    original=reinterpret_cast<Walk>(address);
    table.write_vfunc(5,traverse);
    enabled.store(true,std::memory_order_release);
    return true;
}

void listen(SKSE::MessagingInterface::Message* m) {
    using Bus=SKSE::MessagingInterface;
    if(!m)return;
    if(m->type==Bus::kPostPostLoad) {
        try { if(!arm()) SKSE::log::warn("Traversal probe unavailable, leaving original lookup intact"); }
        catch (...) { SKSE::log::warn("Could not start traversal audit"); }
    } else if(m->type==Bus::kInputLoaded && enabled.exchange(false)) {
        SKSE::log::info("TreeVisitEnd1 pid={} tid={} mode={} count={}",GetCurrentProcessId(),owner,mode,index);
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
