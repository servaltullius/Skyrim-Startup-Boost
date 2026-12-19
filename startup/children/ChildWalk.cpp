// Profile the EnableParent path during data loading.
// Default and .audit always call the engine. .fast is for an isolated trial.
#include "PCH.h"
#include <RE/E/ExtraEnableStateChildren.h>
#include <Windows.h>
#include <chrono>
#include <atomic>
#include <filesystem>
#include "LiveWalk.h"
#ifdef STARTUP_SUITE_MODULE
#include "../suite/SuiteModules.h"
#endif

namespace {
    using Clock=std::chrono::steady_clock;
    using List=RE::BSSimpleList<RE::ObjectRefHandle>;
    using Node=List::Node;
    using Extra=RE::ExtraDataList;
    using Children=RE::ExtraEnableStateChildren;
    using Handle=RE::ObjectRefHandle;
    using Add=void(*)(Extra*,const Handle*);
    using Result=childwalk::Result;
    constexpr auto runtime=SKSE::RUNTIME_SSE_1_6_1170;
    constexpr char name[]="SkyrimChildWalk";
    constexpr REL::Version version{0,1,0,0};
    static_assert(sizeof(Handle)==4 && sizeof(List)==16 && sizeof(Node)==16);
    static_assert(std::is_standard_layout_v<List> && std::is_standard_layout_v<Node>);
    static_assert(offsetof(Node,item)==0 && offsetof(Node,next)==8);
    static_assert(offsetof(RE::TESObjectREFR,extraList)==0x70);

    enum class Mode { reference, audit, fast };
    struct Stats {
        std::uint64_t calls{},player{},zero{},checks{},present{},added{},direct{};
        std::uint64_t mismatches{},steps{},engineNS{},searchNS{},playerNS{},totalNS{};
    } stats;
    Mode mode{};
    Add original{};
    std::atomic_bool active{},disabled{};
    std::atomic_uint owner{},foreign{};
    thread_local bool busy=false;
    childwalk::Order<Node> order;
    const Node* anchor{};
    std::uint32_t firstID{};
    std::size_t count{};

    std::uint64_t since(Clock::time_point t) {
        return std::chrono::duration_cast<std::chrono::nanoseconds>(Clock::now()-t).count();
    }
    // The native getter also takes a read lock, as it does inside the original writer.
    RE::BSReadWriteLock& lockFor(Extra* p) {
        return REL::RelocateMemberIfNewer<RE::BSReadWriteLock>(SKSE::RUNTIME_SSE_1_6_629,p,0x10,0x18);
    }
    Node* headOf(Children* c) {
        if (!c || c->children.empty()) return nullptr;
        return reinterpret_cast<Node*>(std::addressof(c->children));
    }
    void stopOptimizing() {
        ++stats.mismatches;
        disabled.store(true);
    }
    void engine(Extra* p,const Handle* id) {
        const auto start=Clock::now();
        original(p,id);
        stats.engineNS+=since(start);
    }
    // Check that the engine's prepend moved the original head to a new node.
    // No pointer retained from the previous call is dereferenced here.
    void record(Node* after,Node* oldSecond,std::uint32_t id,bool inserted) {
        if (!after || (anchor && after!=anchor)) return stopOptimizing();
        if (!inserted) {
            if (after->item.native_handle()!=firstID || after->next!=oldSecond) stopOptimizing();
            return;
        }
        if (after->item.native_handle()!=id) return stopOptimizing();
        if (!anchor) {
            if (after->next) return stopOptimizing();
            anchor=after;
        } else {
            auto* moved=after->next;
            if (!moved || moved==oldSecond || moved->item.native_handle()!=firstID ||
                moved->next!=oldSecond || !order.room()) return stopOptimizing();
            order.prepend(moved);
        }
        firstID=id;
        ++stats.added;
        ++count;
    }
    void playerCall(Extra* p,const Handle* id) {
        ++stats.player;
        if (!id || !id->native_handle()) {
            ++stats.zero;
            return engine(p,id);
        }
        if (disabled.load()) return engine(p,id);
        const auto key=id->native_handle();
        Node* oldSecond{};
        bool inserted=true;
        {
            RE::BSWriteLockGuard lock(lockFor(p));
            auto* info=p->GetByType<Children>();
            auto* head=headOf(info);
            if (head!=anchor || (head && head->item.native_handle()!=firstID)) {
                stopOptimizing();
            } else if (head) {
                oldSecond=head->next;
                if (mode!=Mode::reference) {
                    const auto start=Clock::now();
                    const auto decision=order.search(head,key);
                    stats.searchNS+=since(start);
                    ++stats.checks;
                    if (decision==Result::changed) stopOptimizing();
                    if (decision==Result::present) {
                        ++stats.present;
                        inserted=false;
                    }
                    // Nothing can change between search and prepend while the
                    // list write lock is held. Only verified misses qualify.
                    if (mode==Mode::fast && decision==Result::absent && count>=256 &&
                        order.room() && !disabled.load()) {
                        info->children.push_front(*id);
                        ++stats.direct;
                        record(headOf(info),oldSecond,key,true);
                        return;
                    }
                }
            }
        }
        engine(p,id);
        if (!disabled.load()) {
            RE::BSWriteLockGuard lock(lockFor(p));
            auto* after=headOf(p->GetByType<Children>());
            if (mode==Mode::reference && anchor && after && after->next==oldSecond) {
                inserted=false;
                ++stats.present;
            }
            record(after,oldSecond,key,inserted);
        }
    }

    void addChild(Extra* p,const Handle* id) {
        if (!active.load(std::memory_order_acquire)) return original(p,id);
        auto tid=GetCurrentThreadId();
        unsigned missing=0;
        owner.compare_exchange_strong(missing,tid);
        if (busy || owner.load()!=tid) {
            disabled.store(true);
            ++foreign;
            return original(p,id);
        }
        busy=true;
        const auto enter=Clock::now();
        ++stats.calls;
        auto* player=RE::PlayerCharacter::GetSingleton();
        if (player && p==std::addressof(player->extraList)) {
            playerCall(p,id);
            stats.playerNS+=since(enter);
        } else {
            original(p,id);
        }
        stats.totalNS+=since(enter);
        busy=false;
    }


    std::uint64_t block(std::uintptr_t address,unsigned length) noexcept {
        const auto* bytes=reinterpret_cast<const unsigned char*>(address);
        std::uint64_t hash=0xcbf29ce484222325ull;
        for (unsigned i=0;i<length;++i) hash=(hash^bytes[i])*0x100000001b3ull;
        return hash;
    }

    bool install() {
        const auto& module=REL::Module::get();
        const auto image=module.base();
        std::uintptr_t fn{}, call{};
        bool compatible{};
#ifdef STARTUP_UNIVERSAL
        if (module.version()==SKSE::RUNTIME_SSE_1_5_97) {
            fn=REL::ID(11603).address();
            call=REL::ID(11450).address()+0x552;
            // The SE caller likewise passes the parent's ExtraDataList and the child's handle.
            compatible=fn==image+0x115220 && call==image+0x10bc92 &&
                block(fn,0x1a6)==0x460169590bc44c40ull &&
                block(call-10,32)==0x006eaeed444737f1ull;
        } else
#endif
#ifdef STARTUP_RUNTIME_170104
        if (module.version()==SKSE::RUNTIME_SSE_1_7_104) {
            fn=REL::ID(11749).address();
            call=REL::ID(11596).address()+1339;
            compatible=fn==image+0x165940 && call==image+0x15db8b &&
                block(fn,400)==0x10f7f8add6bb5a3bull &&
                block(call-10,32)==0xf7f9764a965b89b8ull;
        } else
#endif
        if (module.version()==runtime) {
            fn=REL::ID(11749).address();
            call=REL::ID(11596).address()+1339;
            compatible=fn==image+0x1603b0 && call==image+0x1585fb &&
                block(fn,400)==0xc4be98e3d74a45c5ull;
        }
        if (!compatible) {
            SKSE::log::warn("ChildWalk inactive: unexpected runtime or plugin conflict");
            return false;
        }
        std::int32_t relative{};
        std::memcpy(&relative,reinterpret_cast<void*>(call+1),sizeof(relative));
        if (*reinterpret_cast<const unsigned char*>(call)!=0xe8 ||
            call+5+relative!=fn) {
            SKSE::log::warn("ChildWalk inactive: unexpected runtime or plugin conflict");
            return false;
        }
#ifdef STARTUP_SUITE_MODULE
        mode=startup::suite::settings().audit(startup::suite::Module::ChildWalk)?Mode::audit:Mode::fast;
#else
        const bool audit=std::filesystem::exists(L"Data\\SKSE\\Plugins\\SkyrimChildWalk.audit");
        const bool fast=std::filesystem::exists(L"Data\\SKSE\\Plugins\\SkyrimChildWalk.fast");
        if (audit && fast) return false;
        mode=audit?Mode::audit:fast?Mode::fast:Mode::reference;
#endif
        order.reserve(131072);
        original=reinterpret_cast<Add>(fn);
#ifndef STARTUP_SUITE_MODULE
        SKSE::AllocTrampoline(32);
#endif
        SKSE::GetTrampoline().write_call<5>(call,addChild);
        SKSE::log::info("CHILD1 {} {}",GetCurrentProcessId(),static_cast<unsigned>(mode));
        active.store(true,std::memory_order_release);
        return true;
    }
    void onMessage(SKSE::MessagingInterface::Message* m) {
        using Bus=SKSE::MessagingInterface;
        if (!m) return;
        if (m->type==Bus::kInputLoaded) {
            try { install(); } catch (...) { SKSE::log::warn("Could not start ChildWalk"); }
        } else if (m->type==Bus::kDataLoaded && active.exchange(false)) {
            const auto& s=stats;
            SKSE::log::info("CHILDEND1 {} {} {} {} {} {} {} {} {} {} {} {} {} {} {} {}",
                s.calls,s.player,s.zero,s.checks,s.present,s.added,s.direct,s.mismatches,
                foreign.load(),disabled.load(),s.engineNS,s.searchNS,s.playerNS,s.totalNS,
                count,owner.load());
        } else if (m->type==Bus::kPostLoadGame) {
            SKSE::log::info("CHILDSAVE1 {} {}",active.load(),stats.direct);
        }
    }
}

#ifdef STARTUP_SUITE_MODULE
namespace startup::suite::ChildWalk {
    void onInputLoaded(Message* m) { onMessage(m); }
    void onDataLoaded(Message* m) { onMessage(m); }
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
