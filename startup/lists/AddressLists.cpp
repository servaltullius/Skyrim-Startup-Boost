#include "PCH.h"
#include "../suite/SuiteModules.h"
#include "../suite/Compatibility.h"
#include "Lists.h"

namespace startup::suite::AddressLists {
    namespace {
        // Plugins whose blocks an audit has watched, from their load to the main menu.
        constexpr ImageKey builds[]{
            {0x6327743e, 0x57000, 0x98b19d0222d05c94},  // BetterJumpingSE
            {0x6575af8e, 0x72000, 0x03f0fcba22dbdd6b},  // EquipEnchantmentFix
            {0x6575b58c, 0x581000, 0xa3ed18aaf4f12539},  // ImmersiveEquipmentDisplays
            {0x632762a2, 0x54000, 0x9abb37b445d7b0cc},  // MRCrashFix
            {0x65a9fc3a, 0x166000, 0xf14f0e30a17ffa08},  // PapyrusUtil
            {0x6356780a, 0x64000, 0x0fd2cdd5cf1eaf7f},  // RememberLockpickAngle
            {0x6575a380, 0x90000, 0x47df875eb7044160},  // SimpleDualSheath
            {0x6575a51a, 0x62000, 0xcf2200244df8bb59}   // SSMT_Fix
        };
        bool installed;
    }

    void start() {
        watched = builds;
        installed = install(settings().audit(Module::AddressLists));
        if (!installed) compat::lists.report("notification");
    }

    void finish() {
        if (!std::exchange(installed, false)) return;
        const auto s = restore();
        if (!watch) compat::lists.finish(false, 0, s.taken, 0);
        SKSE::log::info("LISTS_RESULT audit={} plugins={} users={} others={} lists={} used={} held={} kept={}",
            int(watch != nullptr), s.plugins, s.users, s.others, s.lists, s.taken, s.held, s.kept);
        plugins.readers([](const std::wstring& name, const ImageKey& key) {
            SKSE::log::info("LISTS_IMAGE name={} time={:08x} size={:x} code={:016x} watched={}",
                SKSE::stl::utf16_to_utf8(name).value_or(""), key.time, key.size, key.code, int(key.in(watched)));
        });
    }

    void finishAudit() {
        if (!watch) return;
        const auto w = watch->finish();
        compat::lists.finish(true, w.seen, 0, w.different);
        SKSE::log::info("LISTS_AUDIT checked={} held={} different={}", w.seen, w.held, w.different);
    }
}
