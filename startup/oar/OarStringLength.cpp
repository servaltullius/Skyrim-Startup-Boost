#include "PCH.h"
#include "../suite/SuiteModules.h"
#include "../vmsync/VmSyncCore.h"
#include "StringLength.h"
#include "LengthImport.h"
#include <mutex>
#include <optional>

namespace startup::suite::OarStringLength {
    namespace {
        std::mutex lifecycle;
        std::optional<StartupVMSync::VtablePatchSite> site;
        bool closed{}, audit{};

        bool restore() {
            const bool ok = site->rollback();
            if (!ok) {
                // A failed protection restore is remembered by the site. Retry
                // it, but never turn a failed first attempt into a clean run.
                const bool recovered = site->rollback();
                SKSE::log::error("OAR_LENGTH rollback_failed=1 recovered={}", recovered);
            }
            return ok;
        }
    }

    void start() {
        std::scoped_lock lock(lifecycle);
        if (closed || site) return;
        // Never compete with the directory walker for an import page.
        if (settings().allows(Module::OarProjects) || settings().allows(Module::OarBatch)) {
            SKSE::log::info("OAR_LENGTH skipped=other_adapter");
            return;
        }
        const auto oar = GetModuleHandleW(L"OpenAnimationReplacer.dll");
        const auto crt = GetModuleHandleW(L"ucrtbase.dll");
        if (!oar || !crt) {
            SKSE::log::info("OAR_LENGTH skipped=absent");
            return;
        }
        const auto [slot, provider] = lengthImport(oar);
        const auto native = reinterpret_cast<Length>(GetProcAddress(crt, "strlen"));
        const auto find = reinterpret_cast<Search>(GetProcAddress(crt, "strchr"));
        MEMORY_BASIC_INFORMATION info{};
        if (!slot || !native || !find ||
            reinterpret_cast<std::uintptr_t>(slot) % alignof(void*) ||
            VirtualQuery(slot, &info, sizeof(info)) != sizeof(info) || info.AllocationBase != oar ||
            info.Type != MEM_IMAGE || info.State != MEM_COMMIT ||
            (info.Protect != PAGE_READONLY && info.Protect != PAGE_READWRITE) ||
            *slot != reinterpret_cast<void*>(native)) {
            SKSE::log::info("OAR_LENGTH skipped=import");
            return;
        }
        audit = settings().audit(Module::OarStringLength);
        original.store(native, std::memory_order_release);
        search.store(find, std::memory_order_release);
        site.emplace(reinterpret_cast<std::uintptr_t>(slot), reinterpret_cast<std::uintptr_t>(native),
                     reinterpret_cast<std::uintptr_t>(audit ? &auditLength : &length));
        if (!site->install()) {
            const bool restored = restore();
            SKSE::log::warn("OAR_LENGTH install_failed=1 restored={}", restored);
            return;
        }
        SKSE::log::info("OAR_LENGTH installed=1 audit={} import={} avx2={}", audit,
            provider, IsProcessorFeaturePresent(PF_AVX2_INSTRUCTIONS_AVAILABLE) != FALSE);
    }

    void finish() {
        std::scoped_lock lock(lifecycle);
        if (closed) return;
        closed = true;
        if (!site) return;
        const bool restored = restore();
        const auto pending = closeAudit();
        SKSE::log::info("OAR_LENGTH_RESULT seen={} checked={} different={} pending={} restored={}",
                        seen.load(), checked.load(), different.load(), pending, restored);
    }
}
