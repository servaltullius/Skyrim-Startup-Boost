#pragma once
#include "ExitGuard.h"
#include "../suite/PluginImage.h"

// Steam 1.5.97 only, for every build of Open Animation Replacer. Nothing in the
// plugin is hooked or read, only the engine functions that it calls. These hooks
// outlive the startup hooks.
namespace startup::suite::OarExit {
    namespace {
        constexpr std::uintptr_t MakeTemporary=0x194d20,ShutdownGame=0x5af560,
            RemoveReference=0x9c67f0,SceneManager=0x1e0ded0;
        std::uintptr_t game{};
        HANDLE evidence=INVALID_HANDLE_VALUE;

        // No logger, allocation or lock during the CRT's final destruction.
        template<std::size_t N> void mark(const char (&line)[N]) noexcept {
            DWORD written{};
            if (evidence!=INVALID_HANDLE_VALUE) WriteFile(evidence,line,N-1,&written,nullptr);
        }

        struct Engine {
            template<std::size_t N> static void note(const char (&line)[N]) noexcept { mark(line); }
            static bool isCharacter(void* form) {
                return static_cast<RE::TESForm*>(form)->GetFormType()==RE::FormType::ActorCharacter;
            }
            static std::uint32_t handle(void* form) {
                return static_cast<RE::Actor*>(static_cast<RE::TESForm*>(form))->GetHandle().native_handle();
            }
            static RE::NiPointer<RE::Actor> find(std::uint32_t handle) { return RE::Actor::LookupByHandle(handle); }
            static bool alive() { return *reinterpret_cast<void**>(game+SceneManager)!=nullptr; }
            static void detach(void* form) {
                auto* actor=static_cast<RE::Actor*>(static_cast<RE::TESForm*>(form));
                if (!actor->Get3D()) return mark("dummy already detached\n");
                actor->Set3D(nullptr,false);
                if (actor->Get3D()) mark("dummy still attached\n");
                else mark("dummy detached\n");
            }
            static void stopped() {
                void* late[]{reinterpret_cast<void*>(game+RemoveReference)};
                if (SuiteMinHook::enableTargets(late)==MH_OK) mark("engine stopped\n");
                else mark("engine stopped, references not covered\n");
            }
        };
    }

    inline bool install(HMODULE plugin) {
        if (REL::Module::get().version()!=SKSE::RUNTIME_SSE_1_5_97) return false;
        const auto image=PluginImage::mapped(plugin);
        if (!image.code.begin) return false;
        using Exit=Guard<Engine>;
        game=REL::Module::get().base();
        Exit::plugin={image.base+image.code.begin,image.base+image.code.end};
        const auto same=[](std::uintptr_t at,std::size_t size,std::string_view digest) {
            return modules::sha256(StartupShaders::View{
                reinterpret_cast<const StartupShaders::Byte*>(game+at),size})==digest;
        };
        if (!same(MakeTemporary,0x31,"5953EC4987B9D54217B39CB09ABF5A7BC54338A25EE08C1B6CC7887DBD0FC18D") ||
            !same(RemoveReference,0xf6,"7E81A195A9C1B660AB3DDF2750CA7BB59174A9AB86145634A4330319CA95ED9A") ||
            !same(ShutdownGame,32,"4771D59DAA56FA4BFE5BF9F4274974D6D491A39A681607E8DE5BCEC418CE7C3F") ||
            !same(0x5aff6c,29,"82B581B95E27FAE24BEF88E9AD27C908EEAD6BB06CBE4DA2AE3A3B8B7CDCFD90") ||
            !modules::directCall(game+0x5acc05,game+ShutdownGame)) return false;

        const auto hook=[](std::uintptr_t at,auto callback,auto& original) {
            return MH_CreateHook(reinterpret_cast<void*>(game+at),reinterpret_cast<void*>(callback),
                reinterpret_cast<void**>(&original))==MH_OK;
        };
        void* early[]{reinterpret_cast<void*>(game+MakeTemporary),reinterpret_cast<void*>(game+ShutdownGame)};
        if (SuiteMinHook::initialize()!=MH_OK || !hook(MakeTemporary,Exit::make,Exit::makeTemporary) ||
            !hook(ShutdownGame,Exit::shutdown,Exit::shutdownEngine) ||
            !hook(RemoveReference,Exit::release,Exit::releaseReference)) return false;
        Exit::late.take(reinterpret_cast<const void*>(game+RemoveReference));
        if (SuiteMinHook::enableTargets(early)!=MH_OK) return false;

        // Process-lifetime diagnostic handle. The OS closes it after DLL detach.
        if (auto dir=SKSE::log::log_directory())
            evidence=CreateFileW((*dir/L"ActiveStartupSuite.exit.log").c_str(),
                GENERIC_WRITE,FILE_SHARE_READ,nullptr,CREATE_ALWAYS,FILE_ATTRIBUTE_NORMAL,nullptr);
        mark("OAR exit armed\n");
        return true;
    }
}
