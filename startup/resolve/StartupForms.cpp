// Temporary per-load index for exact plugin|ID requests on the Skyrim data thread.
#include "PCH.h"
#include "../combo/OptionalStorage.h"
#if defined(STARTUP_PREPARE)
#include "../combo/PreparedClient.h"
#endif
#include "CheckedNames.h"
#include "../combo/MatchModule.h"
#include <atomic>
#include <chrono>
#include <filesystem>
#ifdef STARTUP_SUITE_MODULE
#include "../suite/SuiteModules.h"
#include <mutex>
#endif

namespace {
    namespace names=startup::names;
    using Clock=std::chrono::steady_clock;
    using Form=RE::TESForm;
    using Handler=RE::TESDataHandler;
    using File=RE::TESFile;
    using Resolve=Form*(*)(const std::string&);
    constexpr auto runtime=SKSE::RUNTIME_SSE_1_6_1170;
    constexpr char name[]="SkyrimStartupForms";
#if defined(STARTUP_PREPARE)
    constexpr REL::Version version{0,1,3,0};
#else
    constexpr REL::Version version{0,1,2,0};
#endif
    struct SkyPatcherBuild {
        std::string_view fileHash;
        std::string_view functionHash;
        std::uint32_t resolver;
        // Direct calls in the SPELL, ENCH and SCROLL rule loops, in RVA order.
        std::array<std::uint32_t, 26> callers;
    };
    constexpr SkyPatcherBuild aeBuild{
        "8A1CD86768551F7F353C1F53E84F8C7D1C3EE5E33C2FAD8487B0F2B2C4BA8AE6",
        "529202AD4763EEA354CEE89D198BC432B6079CC244234032309B8980D16B4874",
        0xab720,
        {0xe20c7,0xe22a7,0xe2318,0xe2397,0xe29b3,0xe2bf9,0xe2ed5,0xe3a06,0xe3bd5,
         0xecee9,0xed349,0xed3c9,0xed48b,0xed559,0xed7c1,0xed99a,0xedb81,
         0x12a9d9,0x12abc6,0x12ad09,0x12ad89,0x12b5d1,0x12b815,0x12baf7,0x12bd09,0x12bed7}};
#ifdef STARTUP_UNIVERSAL
    constexpr SkyPatcherBuild seBuild{
        "9BBEBB54672EE3327A27462EA3627E4A30F336BE8C7B83E8D711A0AC1FC054E4",
        "298E8CB581D120AADF46F6D400D6AD87D732795BF396F1F061CF4253F5F705EF",
        0xab650,
        {0xe1ff7,0xe21d7,0xe2248,0xe22c7,0xe28e3,0xe2b29,0xe2e05,0xe3936,0xe3b05,
         0xece19,0xed279,0xed2f9,0xed3bb,0xed489,0xed6f1,0xed8ca,0xedab1,
         0x12a909,0x12aaf6,0x12ac39,0x12acb9,0x12b501,0x12b745,0x12ba27,0x12bc39,0x12be07}};
#endif
    static_assert(sizeof(std::string)==32);
    Resolve native{};
#if defined(STARTUP_PREPARE)
    startup::ready::Client pending{"StartupForms"};
#else
    SKSE::Trampoline calls{"StartupForms"};
#endif

    struct Game {
        using Record=Form*;
        struct Binding {
            Handler* owner;
            const File* file;
            names::Slot slot;
            names::ID id;
            std::string filename;
        };
        static Record original(const std::string& key) { return native(key); }
        static Record lookup(const Binding& b) { return Form::LookupByID(b.id); }
        static bool live(const Binding& b) {
            auto* data=Handler::GetSingleton();
            if (!data || data!=b.owner) return false;
            const auto i=b.slot.index;
            const auto* files=b.slot.light?data->GetLoadedLightMods():data->GetLoadedMods();
            auto n=b.slot.light?data->GetLoadedLightModCount():data->GetLoadedModCount();
            if (!files || i>=n || files[i]!=b.file) return false;
            const auto* file=files[i];
            return file->IsLight()==b.slot.light && file->GetCompileIndex()==(b.slot.light?0xfe:i)
                && (!b.slot.light || i==file->GetSmallFileCompileIndex()) && file->GetFilename()==b.filename;
        }
        static std::optional<Binding> learn(names::Request request,Record actual) {
            auto* data=Handler::GetSingleton();
            if (!data) return {};
            const auto* f=data->LookupModByName(request.plugin);
            if (!f || f->GetCompileIndex()==0xff) return {};
            const names::Slot slot{static_cast<std::uint32_t>(f->IsLight()?f->GetSmallFileCompileIndex():f->GetCompileIndex()), f->IsLight()};
            auto id=slot.encode(request.local);
            if (!id || id!=actual->GetFormID()) return {};
            return Binding{data,f,slot,id,std::string(f->GetFilename())};
        }
    };
    std::optional<names::Index<Game>> cache;
    std::atomic_bool active{};
    std::atomic_uint32_t owner{},foreign{};
    thread_local bool busy{};
    bool audit{};
    std::uint64_t elapsedNS{};
#ifdef STARTUP_SUITE_MODULE
    std::mutex cacheMutex;
    std::atomic_uint64_t executed{};
#else
    std::uint64_t executed{};
#endif

    Form* resolve(const std::string& key) {
        if (!active.load(std::memory_order_acquire) || busy) return native(key);
        const auto id=GetCurrentThreadId();
        std::uint32_t none{};
        if (!owner.compare_exchange_strong(none,id) && none!=id) {
            ++foreign;
            return native(key);
        }
#ifdef STARTUP_SUITE_MODULE
        // The UI thread can end the session between the fast check and here.
        std::unique_lock lock(cacheMutex);
        if (!active.load(std::memory_order_acquire)) {
            lock.unlock();
            return native(key);
        }
#endif
        struct Guard { Guard(){ busy=true; } ~Guard(){ busy=false; } } guard;
        const auto enter=Clock::now();
        Game game;
        auto* result=cache->resolve(game,key);
        elapsedNS+=std::chrono::duration_cast<std::chrono::nanoseconds>(Clock::now()-enter).count();
        return result;
    }

    bool install(bool preparing=false) {
#ifdef STARTUP_SUITE_MODULE
        const bool verify=startup::suite::settings().audit(startup::suite::Module::SkyPatcherForms);
        if (native) return false;
#else
        const bool verify=std::filesystem::exists(L"Data\\SKSE\\Plugins\\SkyrimStartupForms.audit");
        const bool fast=std::filesystem::exists(L"Data\\SKSE\\Plugins\\SkyrimStartupForms.fast");
        if (verify==fast || native) return false;
#endif
#ifdef STARTUP_UNIVERSAL
        const auto& build = REL::Module::get().version() == SKSE::RUNTIME_SSE_1_5_97 ? seBuild : aeBuild;
#else
        const auto& build = aeBuild;
#endif
        const auto resolver = build.resolver;
        const auto& callers = build.callers;
        const auto base=startup::modules::confirmed(L"SkyPatcher.dll",build.fileHash,resolver,1070,build.functionHash);
        if (!base) return false;
        for (auto a:callers)
            if (!startup::modules::directCall(base+a,base+resolver)) return false;
        const std::uintptr_t destinations[]={reinterpret_cast<std::uintptr_t>(&resolve)};
#if defined(STARTUP_PREPARE)
        auto* choice=pending.choose(preparing,base,callers,destinations,base+callers[std::size(callers)-1]+64);
        if (preparing) return true;
        if (!choice) {
            SKSE::log::warn("StartupForms idle: preparation and normal storage unavailable");
            return false;
        }
        auto& calls=*choice;
#else
        if (preparing) return false;
#endif
        startup::bridge::LocalRoute route(calls,base,callers,destinations);
        const bool local=startup::bridge::supportsLocalRoute(route);
#if defined(STARTUP_PREPARE)
        if (local!=startup::bridge::localRange(base,callers,destinations)) return false;
#else
        if (!local && (!startup::bridge::reserve(calls,base+callers[std::size(callers)-1]+64) ||
            !startup::bridge::acceptable(base,callers,reinterpret_cast<std::uintptr_t>(calls.allocate(0)),
                                        calls.allocated_size(),calls.free_size()))) {
            SKSE::log::warn("StartupForms idle: no compatible SKSE storage. Retaining original lookups.");
            return false;
        }
#endif
        audit=verify;
        cache.emplace(audit);
        native=reinterpret_cast<Resolve>(base+resolver);
        for (auto a:callers) {
            if (calls.write_call<5>(base+a,resolve)!=base+resolver) return false;
        }
        SKSE::log::info("FORM1 {} {} {}",GetCurrentProcessId(),audit,std::size(callers));
        SKSE::log::info("STARTUPLINK1 {} {} {}",GetCurrentProcessId(),local,calls.allocated_size());
        active.store(true,std::memory_order_release);
        return true;
    }
    void finishSession() {
        if (!active.exchange(false)) return;
#ifdef STARTUP_SUITE_MODULE
        std::lock_guard lock(cacheMutex);
#else
        if (owner.load() && owner.load()!=GetCurrentThreadId()) {
            SKSE::log::warn("Unexpected loader thread"); return;
        }
#endif
        const auto s=cache->counts;
        const auto disabled=cache->disabled();
        executed=s.fast;
        cache->release();
#ifdef STARTUP_SUITE_MODULE
        cache.reset();
#endif
        SKSE::log::info("FORMEND1 {} {} {} {} {} {} {} {} {} {} {} {} {}",
            s.calls,s.learned,s.reuse,s.checked,s.fast,s.fallback,s.stale,s.mismatch,s.failed,
            foreign.load(),disabled,owner.load(),elapsedNS);
    }
    void onMessage(SKSE::MessagingInterface::Message* message) {
        if (!message) return;
        using Msg=SKSE::MessagingInterface;
#if defined(STARTUP_PREPARE)
        if (message->type==Msg::kPostLoad) {
            try { (void)install(true); }
            catch (...) { SKSE::log::warn("Optional preparation unavailable, will try at normal startup"); }
            return;
        }
#endif
        if (message->type==Msg::kInputLoaded) {
            try {
                if (!install()) SKSE::log::warn("StartupForms idle: mode, module identity or call conflict");
            } catch (...) { SKSE::log::warn("StartupForms unavailable"); }
#ifndef STARTUP_SUITE_MODULE
        } else if (message->type==Msg::kDataLoaded) {
            finishSession();
#endif
        } else if (message->type==Msg::kPostLoadGame) {
            SKSE::log::info("FORMSAVE1 {} {}",active.load(),static_cast<std::uint64_t>(executed));
        }
    }
}

#ifdef STARTUP_SUITE_MODULE
namespace startup::suite::SkyPatcherForms {
    void onInputLoaded(Message* m) { onMessage(m); }
    void finish() { finishSession(); }
    void onPostLoadGame(Message* m) { onMessage(m); }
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
