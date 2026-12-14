// Optional startup-only cooperation with the installed 0.5.16 loading screen
// limiter. A single zero-duration yield is lengthened. Leave all FPS options,
// render calls, clock reads, and game data processing where they are.
#include "PCH.h"
#include "../combo/OptionalStorage.h"
#include <Windows.h>
#include <bcrypt.h>
#include <Psapi.h>
#include <atomic>
#include <filesystem>
#include <fstream>
#include <vector>
#include <chrono>
#include "Rest.h"
#include "Compatibility.h"
namespace {
constexpr char name[]="SkyrimStartupPacing";
constexpr auto runtime=SKSE::RUNTIME_SSE_1_6_1170;
constexpr REL::Version version{0,1,1,0};
using U=std::uint64_t;
using Clock=std::chrono::steady_clock;
startup::pacing::Rest rest;
SRWLOCK gate=SRWLOCK_INIT;
std::atomic_bool active{},reported{};
bool enabled{},supported{},installed{};
DWORD mainThread{},renderThread{};
HANDLE render{};
U calls{},sleeps{},failures{},others{},initialCpu{},slow{};
Clock::time_point since{};
U cpu() noexcept {
    FILETIME a{},b{},k{},u{};
    if(!render || !GetThreadTimes(render,&a,&b,&k,&u))return 0;
    const auto ticks=[](FILETIME t){return (static_cast<U>(t.dwHighDateTime)<<32)|t.dwLowDateTime;};
    return (ticks(k)+ticks(u))/10;
}
void WINAPI pauseIfLoading(DWORD duration) noexcept {
    if(duration || !active.load(std::memory_order_acquire)){Sleep(duration);return;}
    const auto last=GetLastError();
    const auto tid=GetCurrentThreadId();
    bool delayed=false;
    AcquireSRWLockExclusive(&gate);
    if(active.load(std::memory_order_relaxed)){
        if(!renderThread){
            renderThread=tid;
            since=Clock::now();
            if(DuplicateHandle(GetCurrentProcess(),GetCurrentThread(),GetCurrentProcess(),&render,
                               THREAD_QUERY_LIMITED_INFORMATION,FALSE,0)){
                initialCpu=cpu();
            }else ++failures;
        }
        if(renderThread==tid && tid!=mainThread){
            ++calls;
            if(enabled && !failures){
                const auto begin=Clock::now();
                delayed=rest.pause();
                if(!delayed)++failures;
                else ++sleeps;
                if(Clock::now()-begin>std::chrono::milliseconds(2))++slow;
            }
        }else ++others;
    }
    ReleaseSRWLockExclusive(&gate);
    SetLastError(last);
    if(!delayed)Sleep(duration);
}
U tag(std::uintptr_t at,unsigned n){
    U h=0xcbf29ce484222325ull;
    for(unsigned i=0;i<n;++i)h=(h^reinterpret_cast<const unsigned char*>(at)[i])*0x100000001b3ull;
    return h;
}
bool verified(HMODULE mod){
    MODULEINFO info{};
    if(!mod || !K32GetModuleInformation(GetCurrentProcess(),mod,&info,sizeof(info)) ||
       info.lpBaseOfDll!=mod || info.SizeOfImage!=0x92000)return false;
    wchar_t path[4096]{};
    const auto count=GetModuleFileNameW(mod,path,4096);
    if(!count || count>=4096)return false;
    std::ifstream in(std::filesystem::path(path),std::ios::binary|std::ios::ate);
    if(!in || in.tellg()!=577536)return false;
    std::vector<unsigned char> data(577536);
    in.seekg(0);
    if(!in.read(reinterpret_cast<char*>(data.data()),data.size()))return false;
    unsigned char bytes[32]{};
    if(BCryptHash(BCRYPT_SHA256_ALG_HANDLE,nullptr,0,data.data(),static_cast<ULONG>(data.size()),bytes,32)!=0)
        return false;
    constexpr unsigned char expected[]={0xae,0x83,0xf3,0xa7,0x33,0x59,0xe4,0x5d,0xe9,0x8a,0x39,0x59,0x6b,0xa9,0xd9,0x6f,
           0x41,0x6a,0xe1,0x5f,0x7c,0xd6,0x92,0x5d,0xc3,0x47,0xd4,0x84,0xb9,0xfa,0xf5,0xbb};
    return std::memcmp(expected,bytes,sizeof(bytes))==0;
}
bool install(){
    const auto mod=GetModuleHandleW(L"SSEDisplayTweaks.dll");
    if(!verified(mod))return false;
    const auto base=reinterpret_cast<std::uintptr_t>(mod);
    const auto site=base+0x285be;
    const auto code=reinterpret_cast<const unsigned char*>(site);
    if(tag(base+0x28533,175)!=0x091fd28a636bb287ull ||
       tag(base+0x28d40,149)!=0x937b5e7ba060d354ull || code[0]!=0xff || code[1]!=0x15)return false;
    std::int32_t off{};
    std::memcpy(&off,code+2,4);
    const auto slot=site+6+off;
    if(slot!=base+0x44040 || *reinterpret_cast<decltype(&Sleep) const*>(slot)!=&Sleep)return false;
    static auto* bridge=new SKSE::Trampoline("SkyrimStartupPacing");
    // Use the verified image end, just as CommonLib does for Skyrim's text.
    // Query the actual reserved slot and decline without registering if too far.
    if (!startup::bridge::reserve(*bridge,base+0x92000)) return false;
    const auto candidate=reinterpret_cast<std::uintptr_t>(bridge->allocate(0));
    if(!startup::pacing::compatible(site+6,candidate,bridge->allocated_size(),bridge->free_size())){
        SKSE::log::warn("No compatible SKSE call site. Keeping the original limiter.");
        return false;
    }
    bridge->write_call<6>(site,pauseIfLoading);
    return true;
}
void stop() {
    if(reported.exchange(true))return;
    active.store(false,std::memory_order_release);
    AcquireSRWLockExclusive(&gate);
    const auto end=cpu();
    const auto wall=renderThread?std::chrono::duration_cast<std::chrono::microseconds>(Clock::now()-since).count():0;
    if(render){CloseHandle(render);render=nullptr;}
    rest.close();
    ReleaseSRWLockExclusive(&gate);
    SKSE::log::info("Pace1 pid={} main={} tid={} fast={} armed={} timer={} calls={} sleeps={} failed={} other={} slow={} cpu={} wall={}",
        GetCurrentProcessId(),mainThread,renderThread,int(enabled),int(installed),int(supported),
        calls,sleeps,failures,others,slow,end>initialCpu?end-initialCpu:0,wall);
}
struct Menu final : RE::BSTEventSink<RE::MenuOpenCloseEvent> {
    RE::BSEventNotifyControl ProcessEvent(const RE::MenuOpenCloseEvent* e,
        RE::BSTEventSource<RE::MenuOpenCloseEvent>*) override {
        if(e && e->opening && e->menuName==RE::MainMenu::MENU_NAME)stop();
        return RE::BSEventNotifyControl::kContinue;
    }
};
void listen(SKSE::MessagingInterface::Message* m){
    using Bus=SKSE::MessagingInterface;
    if(!m)return;
    if(m->type==Bus::kPostPostLoad && !mainThread){
        mainThread=GetCurrentThreadId();
        try {
            enabled=std::filesystem::is_regular_file(L"Data\\SKSE\\Plugins\\SkyrimStartupPacing.fast");
            supported=rest.open();
            installed=supported && install();
        }catch(...){installed=false;}
        SKSE::log::info("Pace0 pid={} main={} fast={} timer={} armed={}",GetCurrentProcessId(),
                        mainThread,int(enabled),int(supported),int(installed));
    }else if(m->type==Bus::kInputLoaded && mainThread==GetCurrentThreadId() && installed){
        active.store(true,std::memory_order_release);
    }else if(m->type==Bus::kDataLoaded){
        static Menu sink;
        if(auto ui=RE::UI::GetSingleton())ui->AddEventSink(&sink);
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
