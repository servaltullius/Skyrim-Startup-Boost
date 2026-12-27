#include "PCH.h"
#include "../suite/SuiteModules.h"
#include "../suite/Compatibility.h"
#include "../suite/ImageKey.h"
#include "Heap.h"

namespace startup::suite::PluginMemory {
    namespace {
        // The builds whose blocks an audit has watched. An audit watches every build.
        struct Build {
            const wchar_t* name;
            ImageKey key;
        };
        constexpr Build builds[]{
            {L"PGLite.dll", {0x6b1b22bb, 0xcec000, 0xaa1ce445f64e9377}},                  // 2.6.0
            {L"po3_FloatingSubtitles.dll", {0x699d164f, 0x288000, 0xdae34b36c59395ef}}  // 3.2.0.1
        };
        Plugin plugins[std::size(builds)];
        int attached;
    }

    void start() {
        if (!begin(settings().audit(Module::PluginMemory))) return compat::memory.report("memory");
        int others{};
        for (std::size_t i = 0; i < std::size(builds); ++i) {
            const auto image = GetModuleHandleW(builds[i].name);
            if (!image) continue;
            const auto key = ImageKey::of(image);
            const bool known = key == builds[i].key;
            SKSE::log::info("MEMORY_IMAGE name={} time={:08x} size={:x} code={:016x} watched={}",
                SKSE::stl::utf16_to_utf8(builds[i].name).value_or(""), key.time, key.size, key.code, int(known));
            if (watch || known) attached += plugins[i].attach(image);
            else ++others;
        }
        if (!attached) {
            end();
            compat::memory.report(others ? "build" : "no_eligible_input");
        }
    }

    void finish() {
        if (!attached) return;
        const auto s = end();
        int kept{};
        for (auto& plugin : plugins) kept += plugin.detach(s.held != 0);
        if (watch) {
            const auto w = watch->finish();
            compat::memory.finish(true, w.seen, 0, w.different);
            SKSE::log::info("MEMORY_AUDIT checked={} held={} different={}", w.seen, w.held, w.different);
        } else compat::memory.finish(false, 0, s.taken, 0);
        SKSE::log::info("MEMORY_RESULT audit={} plugins={} used={} held={} committed={} kept={}",
            int(watch != nullptr), attached, s.taken, s.held, s.committed, kept);
    }
}
