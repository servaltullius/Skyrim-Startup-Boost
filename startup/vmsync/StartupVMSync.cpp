// Skyrim AE 1.6.1170 only. Serialize TESQuest::aliases replacement against
// BSVMLoadTask readers (races A/B), and order ClearBoundInfo after pending
// work for the same VM handle (race C). The non-REFR formFlags |= 0x400000
// write retains vanilla behavior. This is not a general form-data lock.
#include <SKSE/SKSE.h>
#include "VmSyncCore.h"
#ifdef STARTUP_LOADER_STUDY
#include "LoaderStudy.h"
namespace study = startup::suite::LoaderStudy;
#endif
#ifdef STARTUP_SUITE_MODULE
#include "../suite/SuiteModules.h"
#endif

namespace {
    using namespace StartupVMSync;
    using Bus = SKSE::MessagingInterface;
    constexpr char kPlugin[] = "StartupVMSync";
    constexpr auto kRuntime = SKSE::RUNTIME_SSE_1_6_1170;
    constexpr REL::Version kPluginVersion{1, 0, 0, 0};

    using AddTaskFn = bool(void*, void*);
    using TaskFn = void (*)(void*);
    using TaskDtorFn = void* (*)(void*, std::uint32_t);
    using ClearBoundInfoFn = void (*)(void*, std::uint64_t);
    using ConstructObjectFn = bool (*)(void*, void*, bool, void*, bool);
    using ClearDataFn = void (*)(void*);
    using LoadFn = bool (*)(void*, void*);

    // Even an unsuccessful rollback can leave a forwarding hook in service.
    // Retain the originals, relays and coordinator through CRT teardown.
    VmSyncCoordinator* g_coord{};
    TaskDtorFn g_origTaskDtor{};
    TaskFn g_origTaskRun{};
    TaskFn g_origTaskFinish{};
    ClearBoundInfoFn g_origClearBoundInfo{};
    ConstructObjectFn g_origConstructObject{};
    ClearDataFn g_origClearData{};
    LoadFn g_origLoad{};

    bool callAddTask(void* ioMgr, void* task) {
        if (!ioMgr) return false;
        const auto vtable = *reinterpret_cast<const std::uintptr_t*>(ioMgr);
        if (!vtable) return false;
        const auto add = *reinterpret_cast<AddTaskFn* const*>(vtable + 0x88);
        return add && add(ioMgr, task);
    }

    bool onAddTask(void* ioMgr, void* task) {
#ifdef STARTUP_LOADER_STUDY
        if (tls_questDepth && study::current) {
            study::VmScope measure(&study::Work::quest);
            return g_coord->executeAddTask(ioMgr, task, callAddTask, g_origTaskRun, g_origTaskFinish, g_origTaskDtor);
        }
#endif
        return g_coord->executeAddTask(ioMgr, task, callAddTask, g_origTaskRun, g_origTaskFinish, g_origTaskDtor);
    }

    void onTaskRun(void* task) {
        g_coord->executeTaskRun(task, g_origTaskRun);
    }

    void* onTaskDtor(void* task, std::uint32_t flags) {
        return g_coord->executeTaskDtor(task, flags, g_origTaskDtor);
    }

    void onClearBoundInfo(void* policy, std::uint64_t handle) {
#ifdef STARTUP_LOADER_STUDY
        study::VmScope prepare(&study::Work::prepareClear);
#endif
        g_coord->beforeClearBoundInfo(handle, [](std::uint64_t h, unsigned timeouts) {
            SKSE::log::warn("StartupVMSync ClearBoundInfo waiting handle={:016X} timeouts={}", h, timeouts);
        });
#ifdef STARTUP_LOADER_STUDY
        prepare.stop();
        study::VmScope clear(&study::Work::clear);
#endif
        g_origClearBoundInfo(policy, handle);
    }

    bool onConstructObject(void* self, void* file, bool first, void* arg, bool last) {
        if (g_coord->armed.load(std::memory_order_acquire) && isQuestRecordFile(file)) {
            // Hold across ClearBoundInfo, ClearData, InitializeData and Load.
#ifdef STARTUP_LOADER_STUDY
            study::VmScope admission(&study::Work::admission);
#endif
            QuestWriteGuard write(*g_coord);
#ifdef STARTUP_LOADER_STUDY
            admission.stop();
#endif
            return g_origConstructObject(self, file, first, arg, last);
        }
        return g_origConstructObject(self, file, first, arg, last);
    }

    void onClearData(void* quest) {
        if (!g_coord->armed.load(std::memory_order_acquire)) return g_origClearData(quest);
        QuestWriteGuard write(*g_coord);
        g_origClearData(quest);
    }

    bool onLoad(void* quest, void* file) {
        if (!g_coord->armed.load(std::memory_order_acquire)) return g_origLoad(quest, file);
        QuestWriteGuard write(*g_coord);
        return g_origLoad(quest, file);
    }

    constexpr std::uintptr_t kLoadVMAD = 0x1e0f80;
    constexpr std::uintptr_t kConstruct = 0x1bbaa0;
    constexpr std::uintptr_t kLoadFile = 0x1bb6c0;
    constexpr std::uintptr_t kClearBound = 0x141d920;
    constexpr std::uintptr_t kTaskTable = 0x1780e18;
    constexpr std::uintptr_t kDtor = 0x1e20c0;
    constexpr std::uintptr_t kRun = 0x1e2a00;
    constexpr std::uintptr_t kFinish = 0x1e2620;
    constexpr std::uintptr_t kQuestTable = 0x17e6a40;
    constexpr std::uintptr_t kClearData = 0x3c7390;
    constexpr std::uintptr_t kLoad = 0x3c7910;
    constexpr std::uintptr_t kBackgroundVM = 0x1fd5f28;
    constexpr std::uintptr_t kDataHandler = 0x20f6320;

    constexpr std::uintptr_t kAddSite = kLoadVMAD + 0x1c8;
    constexpr std::uintptr_t kClearSite = kConstruct + 0x2e6;
    constexpr std::uintptr_t kConstructSite = kLoadFile + 0x271;
    constexpr Word kAddBytes{0xff, 0x90, 0x88, 0x00, 0x00, 0x00, 0xe9, 0x8b};
    constexpr Word kClearBytes{0xe8, 0x95, 0x1b, 0x26, 0x01, 0x48, 0x8b, 0xcb};
    constexpr Word kConstructBytes{0xe8, 0x6a, 0x01, 0x00, 0x00, 0x84, 0xc0, 0x75};

    struct InstallState {
        std::uint32_t error{};  // Address Library ID, site RVA or setup stage.
        std::uint32_t rollbackFailedMask{};
        int bgVm{-1};
        bool fallbackSync{};
    };

    bool matches(std::uintptr_t address, std::span<const Byte> bytes) noexcept {
        const auto p = reinterpret_cast<const void*>(address);
        return accessible(p, bytes.size()) && std::memcmp(p, bytes.data(), bytes.size()) == 0;
    }

    bool checkCall(std::uintptr_t site, const Word& expected, std::uintptr_t target) noexcept {
        if (!matches(site, expected)) return false;
        std::int32_t rel{};
        std::memcpy(&rel, reinterpret_cast<const void*>(site + 1), sizeof(rel));
        return site + 5 + rel == target;
    }

    bool verify(std::uintptr_t base, InstallState& state) {
        struct Symbol { std::uint32_t id; std::uintptr_t rva; };
        constexpr Symbol symbols[]{
            {359275, kBackgroundVM}, {400269, kDataHandler},
            {14654, kLoadVMAD}, {13763, kConstruct}, {13760, kLoadFile}, {104183, kClearBound},
            {187916, kTaskTable}, {14696, kDtor}, {14711, kRun},
            {195890, kQuestTable}, {24968, kClearData}, {24971, kLoad}
        };
        for (const auto& sym : symbols) {
            const auto address = REL::ID(sym.id).address();
            if (address != base + sym.rva || !accessible(reinterpret_cast<const void*>(address), 1)) {
                state.error = sym.id;
                return false;
            }
            if (sym.rva == kBackgroundVM) state.bgVm = *reinterpret_cast<const Byte*>(address);
        }
        if (!matches(base + kAddSite, kAddBytes)) state.error = kAddSite;
        else if (!checkCall(base + kClearSite, kClearBytes, base + kClearBound)) state.error = kClearSite;
        else if (!checkCall(base + kConstructSite, kConstructBytes, base + kConstruct)) state.error = kConstructSite;
        if (state.error) return false;

        struct Slot { std::uint32_t rva; std::uintptr_t target; };
        constexpr Slot slots[]{
            {kTaskTable + 0 * 8, kDtor}, {kTaskTable + 1 * 8, kRun}, {kTaskTable + 6 * 8, kFinish},
            {kQuestTable + 5 * 8, kClearData}, {kQuestTable + 6 * 8, kLoad}
        };
        for (const auto& slot : slots) {
            const auto p = reinterpret_cast<const std::uintptr_t*>(base + slot.rva);
            if (!accessible(p, sizeof(*p)) || *p != base + slot.target) {
                state.error = slot.rva;
                return false;
            }
        }
        return true;
    }

    struct Calls {
        Byte add[6]{0, 0, 0, 0, 0, 0x90};
        Byte clear[5]{};
        Byte construct[5]{};
    };

    bool prepareCalls(std::uintptr_t base, Calls& calls) {
        struct Relay { std::uintptr_t site; std::uintptr_t target; Byte* call; };
        const Relay relays[]{
            {base + kAddSite, reinterpret_cast<std::uintptr_t>(&onAddTask), calls.add},
            {base + kClearSite, reinterpret_cast<std::uintptr_t>(&onClearBoundInfo), calls.clear},
            {base + kConstructSite, reinterpret_cast<std::uintptr_t>(&onConstructObject), calls.construct}
        };
        // Allocate all three FF 25 [rip+0] + absolute target stubs together.
        constexpr std::size_t size = 14 * std::size(relays);
        auto& tramp = SKSE::GetTrampoline();
        if (tramp.free_size() < size) return false;
        auto* block = static_cast<Byte*>(tramp.allocate(size));
        if (!block) return false;
        auto* stub = block;
        for (const auto& relay : relays) {
            const auto diff = reinterpret_cast<std::intptr_t>(stub) - static_cast<std::intptr_t>(relay.site + 5);
            if (diff < INT32_MIN || diff > INT32_MAX) return false;
            Byte jump[14]{0xff, 0x25};
            std::memcpy(jump + 6, &relay.target, sizeof(relay.target));
            std::memcpy(stub, jump, sizeof(jump));
            const auto rel = static_cast<std::int32_t>(diff);
            relay.call[0] = 0xe8;
            std::memcpy(relay.call + 1, &rel, sizeof(rel));
            stub += sizeof(jump);
        }
        return FlushInstructionCache(GetCurrentProcess(), block, size) != FALSE;
    }

    void tryFallback(std::uintptr_t base, InstallState& state) noexcept {
        if (state.rollbackFailedMask) return;
        constexpr Byte expected[]{
            0x80, 0x3d, 0x94, 0x4e, 0xdf, 0x01, 0x00,
            0x0f, 0x84, 0xb9, 0x00, 0x00, 0x00, 0x48, 0x8b
        };
        if (!matches(base + 0x1e108d, expected)) return;
        // Preserve the cmp and branch to the existing synchronous path at +0x1e1153.
        constexpr Byte jump[]{0xe9, 0xba, 0x00, 0x00, 0x00, 0x90};
        Word branch{};
        std::memcpy(branch.data(), expected + 7, branch.size());
        TextPatchSite fallback{base + 0x1e1094, branch, jump};
        state.fallbackSync = fallback.install();
        if (!state.fallbackSync && !fallback.rollback()) state.rollbackFailedMask |= 1u << 7;
    }

    void install(InstallState& state) noexcept {
        try {
            g_coord = new (std::nothrow) VmSyncCoordinator();
            if (!g_coord) {
                state.error = 1;
                return;
            }
            g_coord->reserve(4096);
        } catch (...) {
            state.error = 2;
            return;
        }

        std::uintptr_t base{};
        Calls calls;
        try {
            base = REL::Module::get().base();
            if (!verify(base, state)) {
                tryFallback(base, state);
                return;
            }
            if (!prepareCalls(base, calls)) {
                state.error = 3;
                tryFallback(base, state);
                return;
            }
        } catch (...) {
            state.error = 4;
            return;
        }

        g_origTaskDtor = reinterpret_cast<TaskDtorFn>(base + kDtor);
        g_origTaskRun = reinterpret_cast<TaskFn>(base + kRun);
        g_origTaskFinish = reinterpret_cast<TaskFn>(base + kFinish);
        g_origClearBoundInfo = reinterpret_cast<ClearBoundInfoFn>(base + kClearBound);
        g_origConstructObject = reinterpret_cast<ConstructObjectFn>(base + kConstruct);
        g_origClearData = reinterpret_cast<ClearDataFn>(base + kClearData);
        g_origLoad = reinterpret_cast<LoadFn>(base + kLoad);
        g_coord->armed.store(false, std::memory_order_release);

        // kPostPostLoad precedes file loading and execution of these unaligned
        // call sites. CAS guards against changes between verification and write.
        TextPatchSite code[]{
            {base + kAddSite, kAddBytes, calls.add},
            {base + kClearSite, kClearBytes, calls.clear},
            {base + kConstructSite, kConstructBytes, calls.construct}
        };
        VtablePatchSite slots[]{
            {base + kTaskTable + 0 * 8, base + kDtor, reinterpret_cast<std::uintptr_t>(&onTaskDtor)},
            {base + kTaskTable + 1 * 8, base + kRun, reinterpret_cast<std::uintptr_t>(&onTaskRun)},
            {base + kQuestTable + 5 * 8, base + kClearData, reinterpret_cast<std::uintptr_t>(&onClearData)},
            {base + kQuestTable + 6 * 8, base + kLoad, reinterpret_cast<std::uintptr_t>(&onLoad)}
        };
        const auto result = installSites(code, slots);
        if (result.failedSite) {
            state.error = 10 + result.failedSite;
            state.rollbackFailedMask = result.rollbackFailedMask;
            if (!state.rollbackFailedMask) tryFallback(base, state);
            return;
        }
        g_coord->active.store(true, std::memory_order_release);
        g_coord->armed.store(true, std::memory_order_release);
    }

    void onMessage(Bus::Message* message) {
        if (!message) return;
        if (message->type == Bus::kPostPostLoad) {
            static std::atomic_flag attempted{};
            if (attempted.test_and_set()) return;
            InstallState state;
            install(state);
            const int armed = int(g_coord && g_coord->armed.load(std::memory_order_acquire));
            try {
                constexpr auto format = "VMSYNC_INIT1 pid={} armed={} fallbackSync={} rollbackFailed={} error={} bgVm={}";
                if (state.error) {
                    SKSE::log::error(format, GetCurrentProcessId(), armed, int(state.fallbackSync),
                                     state.rollbackFailedMask, state.error, state.bgVm);
                } else {
                    SKSE::log::info(format, GetCurrentProcessId(), armed, int(state.fallbackSync),
                                    state.rollbackFailedMask, state.error, state.bgVm);
                }
            } catch (...) { /* Never unload a partially installed hook for a logging failure. */ }
        } else if (message->type == Bus::kDataLoaded) {
            // End startup-phase write locking; armed remains true so any draining tasks or
            // post-load loadingFiles==1 hot-loads stay synchronized (normal gameplay never
            // hits LoadVMAD +0x1e1148 because TESDataHandler::loadingFiles == 0).
            if (g_coord) g_coord->active.store(false, std::memory_order_release);
            const Statistics zero{};
            const auto& s = g_coord ? g_coord->stats : zero;
            constexpr auto relaxed = std::memory_order_relaxed;
            try {
                SKSE::log::info("VMSYNC_DATA1 pid={} armed={} pendingTasks={} submitted={} completedRun={} "
                                "completedDtor={} addFailed={} syncQuest={} syncFallback={} nullTasks={} "
                                "waits={} timeouts={} unexpectedQuestPending={}",
                                GetCurrentProcessId(), int(g_coord && g_coord->armed.load(std::memory_order_acquire)),
                                g_coord ? g_coord->pendingTasks.load(std::memory_order_acquire) : 0,
                                s.submitted.load(relaxed), s.completedRun.load(relaxed), s.completedDtor.load(relaxed),
                                s.addFailed.load(relaxed), s.syncQuest.load(relaxed), s.syncFallback.load(relaxed),
                                s.nullTasks.load(relaxed), s.waits.load(relaxed), s.timeouts.load(relaxed),
                                s.unexpectedQuestPending.load(relaxed));
            } catch (...) { /* Statistics are best effort. */ }
        }
    }
}

#ifdef STARTUP_SUITE_MODULE
namespace startup::suite::VMSync {
    void onPostPostLoad(Message* m) { onMessage(m); }
    void onDataLoaded(Message* m) { onMessage(m); }
}
#else
SKSE_PLUGIN_VERSION = [] {
    SKSE::PluginVersionData v{};
    v.PluginName(kPlugin);
    v.PluginVersion(kPluginVersion);
    v.CompatibleVersions({kRuntime});
    return v;
}();

SKSE_PLUGIN_QUERY(const SKSE::QueryInterface* skse, SKSE::PluginInfo* info) {
    if (!skse || !info || skse->IsEditor() || skse->RuntimeVersion() != kRuntime) return false;
    *info = {SKSE::PluginInfo::kVersion, kPlugin, kPluginVersion.pack()};
    return true;
}

SKSE_PLUGIN_LOAD(const SKSE::LoadInterface* skse) {
    if (!skse || skse->IsEditor() || skse->RuntimeVersion() != kRuntime) return false;
    SKSE::Init(skse, {.logName = kPlugin, .trampoline = true, .trampolineSize = 256});
    const auto* bus = SKSE::GetMessagingInterface();
    return bus && bus->RegisterListener(onMessage);
}
#endif
