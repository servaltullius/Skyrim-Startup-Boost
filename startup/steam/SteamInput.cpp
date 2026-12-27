#include "PCH.h"
#include "../suite/SuiteModules.h"
#include "../suite/Compatibility.h"
#include "Install.h"

namespace startup::suite::SteamInput {
    namespace { bool active; }

    void start() {
        // Skyrim before 1.6.1130 does not use Steam Input.
        if (REL::Module::IsSE()) return compat::steam.report("runtime");
        // An audit leaves the calls where they are and only times them.
        if (settings().audit(Module::SteamInput)) later.wait();
        active = install();
        if (!active) {
            restore();
            compat::steam.report("imports");
        } else SKSE::log::info("STEAM_START audit={}", int(settings().audit(Module::SteamInput)));
    }

    void finish() {
        if (!std::exchange(active, false)) return;
        later.wait();
        const auto kept = restore();
        const auto s = later.stats();
        const auto audit = settings().audit(Module::SteamInput);
        compat::steam.report(s.moved ? "applied" : s.strange ? "caller" : audit ? "timed" : "no_eligible_input", 0, s.moved);
        SKSE::log::info("STEAM_RESULT moved={} direct={} strange={} steam_ms={} waited_ms={} kept={}",
            s.moved, s.direct, int(s.strange), s.busy / 1000, s.blocked / 1000, kept);
    }
}
