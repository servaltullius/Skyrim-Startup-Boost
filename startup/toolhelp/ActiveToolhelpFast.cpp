#ifndef ACTIVE_TOOLHELP_FAST_TEST
#include <SKSE/SKSE.h>
#endif
#include "ToolhelpCache.h"
#ifdef STARTUP_SUITE_MODULE
#include "../suite/SuiteMinHook.h"
#include "../suite/SuiteModules.h"
#else
#include <MinHook.h>
#endif
#include <chrono>
#include <new>

namespace {
    using namespace ToolhelpFast;
    using Clock = std::chrono::steady_clock;

    // MinHook can leave a prefix of the hooks enabled on failure. Keep the
    // trampolines and cache for process lifetime, including during CRT teardown.
    ToolhelpApi g_original{};
    SnapshotCache* g_cache{};
    std::atomic<bool> g_armed{false};

    HANDLE WINAPI onCreateSnapshot(DWORD flags, DWORD pid) {
        if (!g_armed.load(std::memory_order_acquire) || !(flags & TH32CS_SNAPTHREAD)) {
            return g_original.create(flags, pid);
        }
        const HANDLE h = g_original.create(flags, pid);
        if (!validHandle(h)) {
#ifdef STARTUP_SUITE_MODULE
            const auto error=GetLastError();
            startup::suite::lastSnapshotFailure=error;
            SetLastError(error);
#endif
            return h;
        }
        const DWORD savedErr = GetLastError();
        g_cache->stats.snapsTotal.fetch_add(1, std::memory_order_relaxed);
        g_cache->insert(h);
        SetLastError(savedErr);
        return h;
    }

    BOOL enumerate(HANDLE h, LPTHREADENTRY32 out, bool first) {
        const bool armed = g_armed.load(std::memory_order_acquire);
        const auto origFn = first ? g_original.first : g_original.next;
        if (!armed || !out || out->dwSize != sizeof(THREADENTRY32) || !validHandle(h)) {
            return origFn(h, out);
        }
        const DWORD savedErr = GetLastError();
        auto* slot = g_cache->tryAcquireByHandle(h);
        const int outcome = slot ? enumWithSeh(*g_cache, *slot, h, out, first) : -1;
        if (outcome == 0) {
            SetLastError(ERROR_NO_MORE_FILES);
            return FALSE;
        }
        SetLastError(savedErr);
        if (outcome == 1) return TRUE;
        return origFn(h, out);
    }

    BOOL WINAPI onThreadFirst(HANDLE h, LPTHREADENTRY32 out) {
        return enumerate(h, out, true);
    }

    BOOL WINAPI onThreadNext(HANDLE h, LPTHREADENTRY32 out) {
        return enumerate(h, out, false);
    }

    BOOL WINAPI onCloseHandle(HANDLE h) {
        if (!g_armed.load(std::memory_order_acquire) || !validHandle(h) ||
            g_cache->liveCount.load(std::memory_order_acquire) == 0) {
            return g_original.close(h);
        }
        const DWORD savedErr = GetLastError();
        const auto n = g_cache->detachByHandle(h);
        if (n) g_cache->stats.closeDetaches.fetch_add(n, std::memory_order_relaxed);
        SetLastError(savedErr);
        return g_original.close(h);
    }

    const char* installHooks(double& probeMs) noexcept {
        NtApi nt;
        ToolhelpApi targets;
        const auto begin = Clock::now();
        const bool compatible = probeToolhelpSectionLayout(nt, targets);
        probeMs = std::chrono::duration<double, std::milli>(Clock::now() - begin).count();
        if (!compatible) return "layout-probe";
        g_cache = new (std::nothrow) SnapshotCache();
        if (!g_cache) return "cache-allocation";
        g_cache->nt = nt;

#ifdef STARTUP_SUITE_MODULE
        auto status = startup::suite::SuiteMinHook::initialize();
#else
        auto status = MH_Initialize();
#endif
        if (status != MH_OK) return MH_StatusToString(status);
        void* created[4]{};
        size_t count = 0;
        auto bind = [&]<class Fn>(Fn target, Fn detour, Fn& original) {
            void* prior{};
            auto* address = reinterpret_cast<void*>(target);
            if (!address) {
                status = MH_ERROR_NOT_EXECUTABLE;
                return false;
            }
            status = MH_CreateHook(address, reinterpret_cast<void*>(detour), &prior);
            if (status != MH_OK) return false;
            original = reinterpret_cast<Fn>(prior);
            created[count++] = address;
            return true;
        };
        if (!bind(targets.create, &onCreateSnapshot, g_original.create) ||
            !bind(targets.first, &onThreadFirst, g_original.first) ||
            !bind(targets.next, &onThreadNext, g_original.next) ||
            !bind(targets.close, &onCloseHandle, g_original.close)) {
            while (count) MH_RemoveHook(created[--count]);
            return MH_StatusToString(status);
        }

        // Publish originals for calls arriving while MinHook resumes threads.
        // Keep originals available even if MinHook can only roll back part of a batch.
        g_armed.store(false, std::memory_order_release);
#ifdef STARTUP_SUITE_MODULE
        status = startup::suite::SuiteMinHook::enableTargets({created, count});
#else
        for (size_t i = 0; i < count; ++i) {
            status = MH_QueueEnableHook(created[i]);
            if (status != MH_OK) break;
        }
        if (status == MH_OK) status = MH_ApplyQueued();
        if (status != MH_OK) {
            for (size_t i = 0; i < count; ++i) MH_QueueDisableHook(created[i]);
            MH_ApplyQueued();
        }
#endif
        if (status != MH_OK) return MH_StatusToString(status);
        g_armed.store(true, std::memory_order_release);
        return nullptr;
    }

#ifndef ACTIVE_TOOLHELP_FAST_TEST
    using Bus = SKSE::MessagingInterface;
    constexpr char kPlugin[] = "ActiveToolhelpFast";
    constexpr auto kRuntime = SKSE::RUNTIME_SSE_1_6_1170;
    constexpr REL::Version kPluginVersion{2, 2, 0, 0};

    void onMessage(Bus::Message* message) {
        if (!message || message->type != Bus::kDataLoaded) return;
        const bool armed = g_armed.load(std::memory_order_acquire);
        const Statistics zero{};
        const auto& s = armed ? g_cache->stats : zero;
        constexpr auto relaxed = std::memory_order_relaxed;
        try {
            SKSE::log::info("THFAST_DATA1 pid={} armed={} snaps={} cached={} firstHits={} nextHits={} "
                            "staleEvicts={} accessRejects={} fullMisses={} closeDetaches={} reclaims={} live={}",
                            GetCurrentProcessId(), int(armed), s.snapsTotal.load(relaxed), s.snapsCached.load(relaxed),
                            s.firstHits.load(relaxed), s.nextHits.load(relaxed), s.staleEvicts.load(relaxed),
                            s.accessRejects.load(relaxed), s.fullMisses.load(relaxed), s.closeDetaches.load(relaxed),
                            s.reclaims.load(relaxed), armed ? g_cache->liveCount.load(relaxed) : 0u);
        } catch (...) { /* Statistics are best effort. */ }
    }
#endif
}

#ifndef ACTIVE_TOOLHELP_FAST_TEST
#ifdef STARTUP_SUITE_MODULE
namespace startup::suite::ToolhelpFast {
void onDataLoaded(Message* m) { onMessage(m); }
void onLoad() {
    constexpr bool listening = true;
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
    SKSE::Init(skse, {.logName = kPlugin});
    const auto* bus = SKSE::GetMessagingInterface();
    const bool listening = bus && bus->RegisterListener(onMessage);
#endif
    double probeMs = 0;
    const char* error = listening ? installHooks(probeMs) : "listener";
    try {
        constexpr auto format = "THFAST_INIT1 pid={} armed={} error={} probeMs={}";
        const int armed = int(g_armed.load(std::memory_order_acquire));
        if (error) SKSE::log::error(format, GetCurrentProcessId(), armed, error, probeMs);
        else SKSE::log::info(format, GetCurrentProcessId(), armed, 0, probeMs);
    } catch (...) { /* A logging failure must never unload installed hooks. */ }
#ifdef STARTUP_SUITE_MODULE
}
#else
    return listening;
#endif
}
#endif
