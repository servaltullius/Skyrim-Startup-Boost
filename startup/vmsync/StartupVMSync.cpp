// Serialize TESQuest::aliases replacement against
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

    struct Symbol { std::uint32_t id; std::uint32_t rva; };
    struct VmLayout {
        Symbol loadVMAD, construct, loadFile, clearBound;
        Symbol taskTable, dtor, run, finish, questTable, clearData, load;
        Symbol backgroundVM, dataHandler;
        std::uint32_t addSite, clearSite, constructSite, syncCheck;
        Word addBytes, clearBytes, constructBytes;
        std::array<Byte, 15> syncBytes;
    };

#ifdef STARTUP_RUNTIME_170104
    constexpr VmLayout kSteam104{
        {14654, 0x1e6640}, {13763, 0x1c1050}, {13760, 0x1c0c70}, {104183, 0x1489930},
        {187916, 0x17fa298}, {14696, 0x1e7780}, {14711, 0x1e80c0}, {14708, 0x1e7ce0},
        {195890, 0x1860910}, {24968, 0x3ce450}, {24971, 0x3ce9d0},
        {359275, 0x2078f28}, {400269, 0x219ded8},
        0x1e6808, 0x1c1336, 0x1c0ee1, 0x1e674d,
        {0xff, 0x90, 0x88, 0x00, 0x00, 0x00, 0xe9, 0x8b},
        {0xe8, 0xf5, 0x85, 0x2c, 0x01, 0x48, 0x8b, 0xcb},
        {0xe8, 0x6a, 0x01, 0x00, 0x00, 0x84, 0xc0, 0x75},
        {0x80, 0x3d, 0xd4, 0x27, 0xe9, 0x01, 0x00, 0x0f, 0x84, 0xb9, 0x00, 0x00, 0x00, 0x48, 0x8b}
    };
#endif

    constexpr VmLayout kAe1170{
        {14654, 0x1e0f80}, {13763, 0x1bbaa0}, {13760, 0x1bb6c0}, {104183, 0x141d920},
        {187916, 0x1780e18}, {14696, 0x1e20c0}, {14711, 0x1e2a00}, {14708, 0x1e2620},
        {195890, 0x17e6a40}, {24968, 0x3c7390}, {24971, 0x3c7910},
        {359275, 0x1fd5f28}, {400269, 0x20f6320},
        0x1e1148, 0x1bbd86, 0x1bb931, 0x1e108d,
        {0xff, 0x90, 0x88, 0x00, 0x00, 0x00, 0xe9, 0x8b},
        {0xe8, 0x95, 0x1b, 0x26, 0x01, 0x48, 0x8b, 0xcb},
        {0xe8, 0x6a, 0x01, 0x00, 0x00, 0x84, 0xc0, 0x75},
        {0x80, 0x3d, 0x94, 0x4e, 0xdf, 0x01, 0x00, 0x0f, 0x84, 0xb9, 0x00, 0x00, 0x00, 0x48, 0x8b}
    };

#ifdef STARTUP_UNIVERSAL
    // Steam SE: the LoadVMAD queue path calls the same IOManager slot and stores
    // the VM handle at task+0x30. The BSVMLoadTask and TESQuest slots match AE.
    constexpr VmLayout kSe1597{
        {14496, 0x195070}, {13654, 0x1703f0}, {13652, 0x1700e0}, {97378, 0x122d8e0},
        {231476, 0x153cac0}, {14522, 0x196360}, {14536, 0x196740}, {14534, 0x1965d0},
        {242059, 0x15a1c98}, {24452, 0x36e4e0}, {24455, 0x36e780},
        {501022, 0x1db2ef8}, {514141, 0x1ebe428},
        0x19525b, 0x1706db, 0x17027d, 0x19519e,
        {0xff, 0x90, 0x88, 0x00, 0x00, 0x00, 0xe9, 0x8c},
        {0xe8, 0x00, 0xd2, 0x0b, 0x01, 0x48, 0x8b, 0xcf},
        {0xe8, 0x6e, 0x01, 0x00, 0x00, 0x84, 0xc0, 0x75},
        {0x80, 0x3d, 0x53, 0xdd, 0xc1, 0x01, 0x00, 0x0f, 0x84, 0xbb, 0x00, 0x00, 0x00, 0x48, 0x8b}
    };
#endif

    const VmLayout* layout(REL::Version version) noexcept {
        if (version == kRuntime) return &kAe1170;
#ifdef STARTUP_RUNTIME_170104
        if (version == SKSE::RUNTIME_SSE_1_7_104) return &kSteam104;
#endif
#ifdef STARTUP_UNIVERSAL
        if (version == SKSE::RUNTIME_SSE_1_5_97) return &kSe1597;
#endif
        return nullptr;
    }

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

    bool verify(std::uintptr_t base, const VmLayout& vm, InstallState& state) {
        const Symbol symbols[]{
            vm.backgroundVM, vm.dataHandler, vm.loadVMAD, vm.construct, vm.loadFile, vm.clearBound,
            vm.taskTable, vm.dtor, vm.run, vm.finish, vm.questTable, vm.clearData, vm.load
        };
        for (const auto& sym : symbols) {
            const auto address = REL::ID(sym.id).address();
            if (address != base + sym.rva || !accessible(reinterpret_cast<const void*>(address), 1)) {
                state.error = sym.id;
                return false;
            }
            if (sym.rva == vm.backgroundVM.rva) state.bgVm = *reinterpret_cast<const Byte*>(address);
        }
        if (!matches(base + vm.addSite, vm.addBytes)) state.error = vm.addSite;
        else if (!checkCall(base + vm.clearSite, vm.clearBytes, base + vm.clearBound.rva)) state.error = vm.clearSite;
        else if (!checkCall(base + vm.constructSite, vm.constructBytes, base + vm.construct.rva)) state.error = vm.constructSite;
        if (state.error) return false;

        struct Slot { std::uint32_t rva; std::uintptr_t target; };
        const Slot slots[]{
            {vm.taskTable.rva + 0 * 8, vm.dtor.rva}, {vm.taskTable.rva + 1 * 8, vm.run.rva}, {vm.taskTable.rva + 6 * 8, vm.finish.rva},
            {vm.questTable.rva + 5 * 8, vm.clearData.rva}, {vm.questTable.rva + 6 * 8, vm.load.rva}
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

    bool prepareCalls(std::uintptr_t base, const VmLayout& vm, Calls& calls) {
        struct Relay { std::uintptr_t site; std::uintptr_t target; Byte* call; };
        const Relay relays[]{
            {base + vm.addSite, reinterpret_cast<std::uintptr_t>(&onAddTask), calls.add},
            {base + vm.clearSite, reinterpret_cast<std::uintptr_t>(&onClearBoundInfo), calls.clear},
            {base + vm.constructSite, reinterpret_cast<std::uintptr_t>(&onConstructObject), calls.construct}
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

    void tryFallback(std::uintptr_t base, const VmLayout& vm, InstallState& state) noexcept {
        if (state.rollbackFailedMask) return;
        if (!matches(base + vm.syncCheck, vm.syncBytes)) return;
        // Preserve the CMP and the native JE destination when making the branch unconditional.
        Word branch{};
        std::memcpy(branch.data(), vm.syncBytes.data() + 7, branch.size());
        std::int32_t rel{};
        std::memcpy(&rel, branch.data() + 2, sizeof(rel));
        ++rel;  // JMP rel32 is one byte shorter than JE rel32.
        Byte jump[]{0xe9, 0, 0, 0, 0, 0x90};
        std::memcpy(jump + 1, &rel, sizeof(rel));
        TextPatchSite fallback{base + vm.syncCheck + 7, branch, jump};
        state.fallbackSync = fallback.install();
        if (!state.fallbackSync && !fallback.rollback()) state.rollbackFailedMask |= 1u << 7;
    }

    void install(const VmLayout& vm, InstallState& state) noexcept {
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
            if (!verify(base, vm, state)) {
                tryFallback(base, vm, state);
                return;
            }
            if (!prepareCalls(base, vm, calls)) {
                state.error = 3;
                tryFallback(base, vm, state);
                return;
            }
        } catch (...) {
            state.error = 4;
            return;
        }

        g_origTaskDtor = reinterpret_cast<TaskDtorFn>(base + vm.dtor.rva);
        g_origTaskRun = reinterpret_cast<TaskFn>(base + vm.run.rva);
        g_origTaskFinish = reinterpret_cast<TaskFn>(base + vm.finish.rva);
        g_origClearBoundInfo = reinterpret_cast<ClearBoundInfoFn>(base + vm.clearBound.rva);
        g_origConstructObject = reinterpret_cast<ConstructObjectFn>(base + vm.construct.rva);
        g_origClearData = reinterpret_cast<ClearDataFn>(base + vm.clearData.rva);
        g_origLoad = reinterpret_cast<LoadFn>(base + vm.load.rva);
        g_coord->armed.store(false, std::memory_order_release);

        // kPostPostLoad precedes file loading and execution of these unaligned
        // call sites. CAS guards against changes between verification and write.
        TextPatchSite code[]{
            {base + vm.addSite, vm.addBytes, calls.add},
            {base + vm.clearSite, vm.clearBytes, calls.clear},
            {base + vm.constructSite, vm.constructBytes, calls.construct}
        };
        VtablePatchSite slots[]{
            {base + vm.taskTable.rva + 0 * 8, base + vm.dtor.rva, reinterpret_cast<std::uintptr_t>(&onTaskDtor)},
            {base + vm.taskTable.rva + 1 * 8, base + vm.run.rva, reinterpret_cast<std::uintptr_t>(&onTaskRun)},
            {base + vm.questTable.rva + 5 * 8, base + vm.clearData.rva, reinterpret_cast<std::uintptr_t>(&onClearData)},
            {base + vm.questTable.rva + 6 * 8, base + vm.load.rva, reinterpret_cast<std::uintptr_t>(&onLoad)}
        };
        const auto result = installSites(code, slots);
        if (result.failedSite) {
            state.error = 10 + result.failedSite;
            state.rollbackFailedMask = result.rollbackFailedMask;
            if (!state.rollbackFailedMask) tryFallback(base, vm, state);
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
            if (const auto* vm = layout(REL::Module::get().version())) install(*vm, state);
            else state.error = 5;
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
