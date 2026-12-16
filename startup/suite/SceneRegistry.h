#pragma once
#include "../combo/MatchModule.h"
#include "SceneAssignments.h"
#include "SuiteMinHook.h"

namespace startup::suite::SceneRegistry {
    using Package = void (*)(void*);
    using Insert = Result* (*)(void*, Result*, void*);
    inline Package parse{};
    inline Insert emplace{};
    inline Registry registry;
    inline std::atomic_uint packages{}, outside{};
    inline std::array<void*, 2> targets{};
    inline bool active{};

    inline void onePackage(void* closure) {
        Worker worker;
        parse(closure);
        ++packages;
    }

    inline Result* addScene(void* map, Result* slot, void* key) {
        auto* worker = Worker::current;
        if (!worker) {
            ++outside;
            return emplace(map, slot, key);
        }
        return registry.assign(*worker, slot, [&] { return emplace(map, slot, key); });
    }

    inline void start() {
        constexpr auto library = L"SexLabUtil.dll";
        if (active || !GetModuleHandleW(library)) return;
        constexpr std::uint32_t packageRva = 0xDB030, insertRva = 0xD30C0;
        try {
            using namespace startup::modules;
            const auto base = confirmed(library,
                "95F3A0AE2FBFA9BA14F0C90A370F5C40B17840393AF17305009EAF3C30987291",
                packageRva, 2168, "3AD1010D28DD18F94FA1344C1D3D6FC5189155EFB132F74787E8409327D69F89");
            if (!base || sha256({reinterpret_cast<const unsigned char*>(base + insertRva),453}) !=
                    "897D1435CEC8998F30A9C96F2C07A54526CA650D3B1D26428413B40CFA2606F4" ||
                sha256({reinterpret_cast<const unsigned char*>(base + 0xDB52F),29}) !=
                    "BF48A8E3CA00C67FFE356BF3BA6691212B5928BFFABFECEC8A34855C86C3BF78" ||
                !directCall(base + 0xDB540, base + insertRva)) {
                SKSE::log::warn("SCENE_REGISTRY unsupported build or function changed");
                return;
            }
            targets = {reinterpret_cast<void*>(base + packageRva), reinterpret_cast<void*>(base + insertRva)};
            auto status = SuiteMinHook::initialize();
            if (status == MH_OK)
                status = MH_CreateHook(targets[0], reinterpret_cast<void*>(&onePackage), reinterpret_cast<void**>(&parse));
            if (status == MH_OK)
                status = MH_CreateHook(targets[1], reinterpret_cast<void*>(&addScene), reinterpret_cast<void**>(&emplace));
            if (status == MH_OK) status = SuiteMinHook::enableTargets(targets);
            active = status == MH_OK;
            if (!active) SKSE::log::error("SCENE_REGISTRY start failed {}", MH_StatusToString(status));
            else SKSE::log::info("SCENE_REGISTRY enabled NG 2.17.1");
        } catch (const std::exception& e) {
            SKSE::log::error("SCENE_REGISTRY verification failed {}", e.what());
        }
    }

    inline void finish() {
        if (!active) return;
        const auto status = SuiteMinHook::disableTargets(targets);
        active = status != MH_OK;
        std::lock_guard lock(registry.tree);
        SKSE::log::info("SCENE_REGISTRY packages={} inserted={} existing={} invalid={} outside={} restored={}",
            packages.load(), registry.inserted, registry.existing, registry.invalid, outside.load(), !active);
    }
}
