#pragma once

// OAR 3.0.2 (db3cf0b), Steam 1.5.97 only. Installed after SuiteOar's
// module and OnDataLoaded checks. These hooks outlive the startup hooks.
namespace startup::suite::OarExit {
    namespace {
        using Dummy = RE::Actor* (*)(void*, RE::TESNPC*);
        using Destroy = void (*)(void*);
        using Shutdown = void (*)();
        Dummy createDummy{};
        Destroy destroyProject{};
        Shutdown shutdownGame{};
        std::uintptr_t oar{}, game{};
        struct DummyRef {
            RE::ActorHandle handle;
            std::uintptr_t address{};
            RE::FormID form{};
        };
        DummyRef actors[2]{};
        std::atomic_bool stopped{};
        HANDLE evidence = INVALID_HANDLE_VALUE;

        // No logger, allocation or lock during the CRT's final destruction.
        template<std::size_t N>
        void mark(const char (&line)[N]) noexcept {
            DWORD written{};
            if (evidence != INVALID_HANDLE_VALUE)
                WriteFile(evidence, line, N-1, &written, nullptr);
        }

        RE::Actor* remember(void* owner, RE::TESNPC* npc) {
            auto caller = reinterpret_cast<std::uintptr_t>(_ReturnAddress()) - oar;
            auto actor = createDummy(owner, npc);
            if (actor && (caller == 0x19f3f2 || caller == 0x19f418)) {
                actors[caller == 0x19f418] = {actor->GetHandle(),
                    reinterpret_cast<std::uintptr_t>(actor), actor->GetFormID()};
                mark("dummy created\n");
            }
            return actor;
        }

        void shutdown() {
            // The dummy actors are kept alive by the engine's reference table.
            // Their normal late teardown would reach an already cleared singleton.
            if (*reinterpret_cast<void**>(game + 0x1e0ded0)) {
                mark("scene manager live\n");
                for (auto& ref : actors) {
                    if (!ref.address) continue;
                    auto actor = ref.handle.get();
                    if (!actor || reinterpret_cast<std::uintptr_t>(actor.get()) != ref.address ||
                        actor->GetFormID() != ref.form) {
                        mark("dummy unresolved\n");
                        continue;
                    }
                    if (actor->Get3D()) {
                        actor->Set3D(nullptr, false);
                        if (actor->Get3D()) mark("dummy still attached\n");
                        else mark("dummy detached\n");
                    } else mark("dummy already detached\n");
                }
            } else mark("scene manager missing\n");
            shutdownGame();
            stopped.store(true, std::memory_order_release);
            mark("engine stopped\n");
        }

        void destroy(void* project) {
            // Normal erases must release both hkRefPtrs. Only the singleton's
            // map destructor after engine teardown has no Havok heap left.
            if (stopped.load(std::memory_order_acquire) &&
                reinterpret_cast<std::uintptr_t>(_ReturnAddress()) == oar + 0xecca4) {
                // ReplacerProjectData::stringData and projectDBData. Do not
                // call reset() here: it would dereference the obsolete objects.
                std::memset(static_cast<std::byte*>(project) + 0x98, 0, 2 * sizeof(void*));
                mark("retired project\n");
            }
            destroyProject(project);
        }
    }

    inline bool install(std::uintptr_t image) {
        using namespace startup::modules;
        if (REL::Module::get().version() != SKSE::RUNTIME_SSE_1_5_97) return false;
        game = REL::Module::get().base();
        oar = image;
        auto same = [](std::uintptr_t addr, std::size_t size, std::string_view digest) {
            return modules::sha256(StartupShaders::View{
                reinterpret_cast<const StartupShaders::Byte*>(addr), size}) == digest;
        };
        if (!same(game + 0x5af560, 32, "4771D59DAA56FA4BFE5BF9F4274974D6D491A39A681607E8DE5BCEC418CE7C3F") ||
            !same(game + 0x5aff6c, 29, "82B581B95E27FAE24BEF88E9AD27C908EEAD6BB06CBE4DA2AE3A3B8B7CDCFD90") ||
            !same(oar + 0x18d0a0, 0xd3, "D6A4773BBBA6C966DF18565558A56BF68D962C358D0EDDBD1695DBFACEF07779") ||
            !same(oar + 0xeeb60, 0xaa, "B3F59B865768404F871358703A515BA752411EA12968AD1DABDD9B48B14AE344") ||
            !directCall(oar + 0xecc9f, oar + 0xeeb60) ||
            !directCall(game + 0x5acc05, game + 0x5af560)) return false;

        void* targets[3]{};
        auto hook = [&](int i, std::uintptr_t site, auto callback, auto& original) {
            targets[i] = reinterpret_cast<void*>(site);
            return MH_CreateHook(targets[i], reinterpret_cast<void*>(callback),
                reinterpret_cast<void**>(&original)) == MH_OK;
        };
        if (SuiteMinHook::initialize() != MH_OK ||
            !hook(0, oar + 0x18d0a0, remember, createDummy) ||
            !hook(1, oar + 0xeeb60, destroy, destroyProject) ||
            !hook(2, game + 0x5af560, shutdown, shutdownGame) ||
            SuiteMinHook::enableTargets(targets) != MH_OK) return false;

        // Process-lifetime diagnostic handle. The OS closes it after DLL detach.
        if (auto dir = SKSE::log::log_directory()) {
            evidence = CreateFileW((*dir / L"ActiveStartupSuite.exit.log").c_str(),
                GENERIC_WRITE, FILE_SHARE_READ, nullptr, CREATE_ALWAYS, FILE_ATTRIBUTE_NORMAL, nullptr);
        }
        mark("OAR exit armed\n");
        return true;
    }
}