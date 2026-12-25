// Local SKSE adapter. Only the boot-time pixel operations of one supported renderer.
#include "PCH.h"
#ifdef STARTUP_SUITE_MODULE
#include "../suite/SuiteModules.h"
#endif
#include "../combo/OptionalStorage.h"
#if defined(STARTUP_PREPARE)
#include "../combo/PreparedClient.h"
#endif
#include "SvgPixels.h"
#include "../combo/MatchModule.h"
#include <chrono>
#include <atomic>
#include <filesystem>
#include <cstring>

namespace {
    using namespace startup::pixels;
    using Clock=std::chrono::steady_clock;
    constexpr auto runtime=SKSE::RUNTIME_SSE_1_6_1170;
    constexpr char name[]="SkyrimStartupPixels";
#if defined(STARTUP_PREPARE)
    constexpr REL::Version version{0,1,3,0};
#else
    constexpr REL::Version version{0,1,2,0};
#endif
    constexpr char supported[]="84C335CA9DC56E10354CC9D005DC7E547F4315EB0600B0CA7F19C36FBFE0923D";
    constexpr char imageHash[]="66DDC7E24D0464807DA8304A142A757DD422B7D2FFBC18654371B54D0BADA1B8";
    constexpr char lineHash[]="42381277B2DA271D3610522DB06FD16C137D4B0C722D30C4D81A1090AE46B480";
    constexpr std::uintptr_t imageEntry=0x378b0, lineEntry=0x36720, imageCall=0x386be, lineCall=0x35549;

    using Image=void(*)(Byte*,int,int,int);
    using Line=void(*)(Byte*,int,Byte*,int,int,float,float,float,void*);
    struct Stats {
        std::uint64_t calls{},pixels{},compared{},fast{},failed{},mismatch{},skip{},ns{};
    } images,lines;
    struct Session {
        Rows rows;
        std::vector<Byte> scratch;
        bool audit{};
        bool disabled{};
        DWORD loader{};
        Image nativeImage{};
        Line nativeLine{};
    } session;
    enum class Phase { off, idle, busy, draining, done };
    std::atomic<Phase> phase{Phase::off};
    std::atomic_uint32_t foreign{};
#if defined(STARTUP_PREPARE)
    startup::ready::Client pending{"StartupPixels"};
#else
    SKSE::Trampoline bridge{"StartupPixels"};
#endif

    void finishPixels() noexcept;
    // Claim the scratch storage before touching the loader ID or counters.
    // Menu entry closes admission. An in-flight callback owns the final cleanup.
    struct PixelCall {
        bool entered{};
        bool ours() noexcept {
            auto idle = Phase::idle;
            if (!phase.compare_exchange_strong(idle, Phase::busy)) return false;
            entered = true;
            const auto thread = GetCurrentThreadId();
            if (!session.loader) session.loader = thread;
            if (thread != session.loader) {
                foreign.fetch_add(1,std::memory_order_relaxed);
                return false;
            }
            return !session.disabled;
        }
        ~PixelCall() {
            if (!entered) return;
            auto busy = Phase::busy;
            if (!phase.compare_exchange_strong(busy, Phase::idle)) finishPixels();
        }
    };
    template<class Native,class Candidate>
    void apply(Byte* output,std::size_t pixels,Stats& s,bool sample,Native original,Candidate vectorized) {
        ++s.calls;
        s.pixels+=pixels;
        const bool compare=session.audit || sample;
        const auto n=pixels*4;
        auto* target=output;
        auto start=Clock::now();
        try {
            if (compare) {
                session.scratch.resize(n);
                target=session.scratch.data();
                std::memcpy(target,output,n);
            }
            // All storage is reserved before the first write to the live buffer.
            vectorized(target);
        } catch (...) {
            ++s.failed;
            session.disabled=true;
            original();
            return;
        }
        s.ns+=std::chrono::duration_cast<std::chrono::nanoseconds>(Clock::now()-start).count();
        if (compare) {
            ++s.compared;
            original();
            if (std::memcmp(output,target,n)!=0) {
                session.disabled=true;
                ++s.mismatch;
            }
        } else ++s.fast;
    }
    void convert(Byte* output,int w,int h,int pitch) {
        auto original=[&]{session.nativeImage(output,w,h,pitch);};
        PixelCall call;
        if (!call.ours()) return original();
        if (!output || !acceptable(w,h,pitch) || pitch!=w*4 || std::uint64_t(w)*h>4194304) {
            ++images.skip;
            return original();
        }
        apply(output,static_cast<std::size_t>(w)*h,images,images.calls<16 || (images.calls%128)==0,
              original,[&](Byte* p){unpremultiply(p,w,h,pitch,session.rows);});
    }
    void shade(Byte* output,int count,Byte* cov,int x,int y,float tx,float ty,float scale,void* paint) {
        auto original=[&]{session.nativeLine(output,count,cov,x,y,tx,ty,scale,paint);};
        PixelCall call;
        if (!call.ours()) return original();
        const auto* data=static_cast<const Byte*>(paint);
        // Only plain colors. The renderer retains gradient transforms and stop interpolation.
        if (!output || !cov || !data || *data!=1 || count<=0 || count>8192) {
            ++lines.skip;
            return original();
        }
        std::uint32_t color{};
        std::memcpy(&color,data+28,4);
        apply(output,static_cast<std::size_t>(count),lines,lines.calls<1024 || (lines.calls%1024)==0,
              original,[&](Byte* p){solid(p,count,cov,color);});
    }

    void report(const char* key,const Stats& s) {
        SKSE::log::info("{} {} {} {} {} {} {} {} {}",key,s.calls,s.pixels,s.compared,s.fast,
                        s.failed,s.mismatch,s.skip,s.ns);
    }
    void finishPixels() noexcept {
        try {
            report("PIXIMAGE1",images);
            report("PIXLINE1",lines);
            SKSE::log::info("PIXEND1 {} {}",session.disabled,foreign.load());
        } catch (...) { OutputDebugStringA("StartupPixels: shutdown statistics unavailable\n"); }
        std::vector<Byte>{}.swap(session.scratch);
        std::vector<std::uint32_t>{}.swap(session.rows.occupied);
        phase.store(Phase::done);
    }
    struct Menu final:RE::BSTEventSink<RE::MenuOpenCloseEvent> {
        RE::BSEventNotifyControl ProcessEvent(const RE::MenuOpenCloseEvent* e,
            RE::BSTEventSource<RE::MenuOpenCloseEvent>*) override {
            if (e && e->opening && e->menuName==RE::MainMenu::MENU_NAME) {
                auto current = phase.load();
                while (current == Phase::idle || current == Phase::busy) {
                    if (phase.compare_exchange_weak(current, Phase::draining)) {
                        if (current == Phase::idle) finishPixels();
                        break;
                    }
                }
            }
            return RE::BSEventNotifyControl::kContinue;
        }
    } menu;

    bool install(bool preparing=false, bool deferredOwner=false) {
        auto* ui=preparing ? nullptr : RE::UI::GetSingleton();
        if (session.nativeImage || (!preparing && !ui)) return false;
#ifdef STARTUP_SUITE_MODULE
        const bool verify=startup::suite::settings().audit(startup::suite::Module::WheelerPixels);
#else
        const bool verify=std::filesystem::exists(L"Data\\SKSE\\Plugins\\SkyrimStartupPixels.audit");
        const bool fast=std::filesystem::exists(L"Data\\SKSE\\Plugins\\SkyrimStartupPixels.fast");
        if (verify==fast) return false;
#endif
        const auto base=startup::modules::confirmed(L"wheeler.dll",supported,imageEntry,498,imageHash);
        if (!base || startup::modules::confirmed(L"wheeler.dll",supported,lineEntry,1802,lineHash)!=base)
            return false;
        if (!startup::modules::directCall(base+imageCall,base+imageEntry) ||
            !startup::modules::directCall(base+lineCall,base+lineEntry)) return false;
        constexpr std::uint32_t sites[]={imageCall,lineCall};
        const std::uintptr_t destinations[]={reinterpret_cast<std::uintptr_t>(&convert),reinterpret_cast<std::uintptr_t>(&shade)};
#if defined(STARTUP_PREPARE)
        auto* choice=pending.choose(preparing,base,sites,destinations,base+imageCall+128);
        if (preparing) return true;
        if (!choice) {
            SKSE::log::warn("StartupPixels idle: preparation and normal storage unavailable");
            return false;
        }
        auto& bridge=*choice;
#else
        if (preparing) return false;
#endif
        startup::bridge::LocalRoute route(bridge,base,sites,destinations);
        const bool local=startup::bridge::supportsLocalRoute(route);
#if defined(STARTUP_PREPARE)
        if (local!=startup::bridge::localRange(base,sites,destinations)) return false;
#else
        if (!local && (!startup::bridge::reserve(bridge,base+imageCall+128) ||
            !startup::bridge::acceptable(base,sites,reinterpret_cast<std::uintptr_t>(bridge.allocate(0)),
                                        bridge.allocated_size(),bridge.free_size()))) {
            SKSE::log::warn("StartupPixels idle: no compatible SKSE storage. Retaining original rendering.");
            return false;
        }
#endif
        session.loader=deferredOwner ? 0 : GetCurrentThreadId();
        session.nativeImage=reinterpret_cast<Image>(base+imageEntry);
        session.nativeLine=reinterpret_cast<Line>(base+lineEntry);
        session.audit=verify;
        if (bridge.write_call<5>(base+imageCall,convert)!=base+imageEntry ||
            bridge.write_call<5>(base+lineCall,shade)!=base+lineEntry) return false;
        ui->AddEventSink(&menu);
        SKSE::log::info("PIX1 {} {} {}",GetCurrentProcessId(),session.loader,session.audit);
        SKSE::log::info("STARTUPLINK1 {} {} {}",GetCurrentProcessId(),local,bridge.allocated_size());
        phase.store(Phase::idle);
        return true;
    }
    void onMessage(SKSE::MessagingInterface::Message* m) {
        using Bus=SKSE::MessagingInterface;
        if (!m) return;
#if defined(STARTUP_PREPARE)
        if (m->type==Bus::kPostLoad) {
            try { (void)install(true); }
            catch (...) { SKSE::log::warn("Optional preparation unavailable, will try at normal startup"); }
            return;
        }
#endif
        if (m->type==Bus::kDataLoaded
#ifdef STARTUP_UNIVERSAL
            || (m->type==Bus::kInputLoaded && startup::suite::connectsEarly())
#endif
        ) {
            try {
                if (!install(false, m->type==Bus::kInputLoaded)) SKSE::log::warn("StartupPixels idle: mode, identity, order or call conflict");
            } catch (...) { SKSE::log::warn("Could not activate StartupPixels"); }
        } else if (m->type==Bus::kPostLoadGame) {
            if (phase.load() == Phase::done)
                SKSE::log::info("PIXSAVE1 {} {} {}",false,images.fast,lines.fast);
        }
    }
}

#ifdef STARTUP_SUITE_MODULE
namespace startup::suite::WheelerPixels {
    void onEvent(Message* m) { onMessage(m); }
    std::array<CallGraph::Redirect,2> redirects() noexcept {
        // The separate plugins that this module replaces redirect the same calls.
        bool taken=session.nativeImage!=nullptr;
        for (const auto& old:legacyFiles) taken|=old.module==Module::WheelerPixels && GetModuleHandleW(old.filename);
        if (!taken) return {};
        return {{{imageCall+5,imageEntry},{lineCall+5,lineEntry}}};
    }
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
