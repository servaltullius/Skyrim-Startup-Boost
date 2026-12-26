#include "PCH.h"
#include "../suite/SuiteModules.h"
#include "../suite/SuiteMinHook.h"
#include "../combo/MatchModule.h"
#include <intrin.h>

namespace startup::suite::CompassWait {
    namespace {
        using Wait=void(*)(const std::int64_t*);
        Wait native{};
        void* target{};
        uintptr_t returnSite{};
        std::atomic<bool> pending{};
        std::atomic_uint hits{};
        bool installed{},loadedFirst{};
        HMODULE borrowed{};
        constexpr auto library=L"CompassNavigationOverhaul.dll";
        constexpr auto supported="4449723B381FA111FA8F21BFDE4E899DCE53001308F0CC1920C55033BF0F51BA";

#ifdef STARTUP_RUNTIME_170104
        // CNO 2.2.0 on SE stores two managed display objects in static storage.
        // Its CRT thunks can run after Scaleform has already dismantled the HUD.
        // Only retire those two references during process termination. Keep the
        // original destructors for FreeLibrary, normal HUD changes and other types.
        using ShutdownQuery = BOOLEAN (NTAPI*)();
        using Cleanup = void (*)();
        ShutdownQuery shuttingDown{};
        Cleanup cleanups[2]{};
        std::uintptr_t compassImage{};
        HANDLE exitLog{INVALID_HANDLE_VALUE};

        template<unsigned I>
        void cleanup() {
            static_assert(I < 2);
            const auto value = compassImage + (I == 0 ? 0x1b3c28 : 0x1b3c48);
            if (!shuttingDown() || *reinterpret_cast<const std::uint32_t*>(value + 8) != 0x48) {
                cleanups[I]();
                return;
            }
            if (exitLog != INVALID_HANDLE_VALUE) {
                constexpr char line[] = "retired display object\n";
                DWORD written{};
                WriteFile(exitLog, line, sizeof(line)-1, &written, nullptr);
            }
        }

        bool protectShutdown() {
            shuttingDown = reinterpret_cast<ShutdownQuery>(
                GetProcAddress(GetModuleHandleW(L"ntdll.dll"), "RtlDllShutdownInProgress"));
            if (!shuttingDown) return false;
            // The two LEA/JMP pairs address +1b3c28 and +1b3c48 respectively.
            const auto image = modules::confirmed(library, supported, 0x1415d0, 28,
                "07713AE78ACB10911DD6D83D673EE9BD5A9F656A62EB441F74D998FD24035F93");
            if (!image || modules::sha256(StartupShaders::View{
                reinterpret_cast<const StartupShaders::Byte*>(image + 0x57cb0), 24}) !=
                "693E2F93497EB6FA319698E5C269F921C5C452BD60A72BF9D0B21D7CA6E1BFBE") return false;
            compassImage = image;
            void* thunks[]{reinterpret_cast<void*>(image + 0x1415d0), reinterpret_cast<void*>(image + 0x1415e0)};
            if (SuiteMinHook::initialize() != MH_OK ||
                MH_CreateHook(thunks[0], reinterpret_cast<void*>(&cleanup<0>), reinterpret_cast<void**>(&cleanups[0])) != MH_OK ||
                MH_CreateHook(thunks[1], reinterpret_cast<void*>(&cleanup<1>), reinterpret_cast<void**>(&cleanups[1])) != MH_OK ||
                SuiteMinHook::enableTargets(thunks) != MH_OK) return false;
            // Avoid the C++ logger and allocation in CRT teardown.
            if (auto dir = SKSE::log::log_directory())
                exitLog = CreateFileW((*dir / L"ActiveStartupSuite.compass.log").c_str(),
                    GENERIC_WRITE, FILE_SHARE_READ, nullptr, CREATE_ALWAYS, FILE_ATTRIBUTE_NORMAL, nullptr);
            return true;
        }
#endif

        bool prepare() {
            if (GetModuleHandleW(library)) return true;
            // SKSE 2.2.8 maps each DLL just before its Load callback. Hold one
            // additional loader reference only for the verified virtual Data
            // file. SKSE still owns the sole invocation of SKSEPlugin_Load.
            const auto exe=imagePath(nullptr);
            if (!exe.is_absolute()) return false;
            auto path=exe.parent_path()/L"Data"/L"SKSE"/L"Plugins"/library;
            auto file=CreateFileW(path.c_str(),GENERIC_READ,FILE_SHARE_READ,nullptr,
                                  OPEN_EXISTING,FILE_ATTRIBUTE_NORMAL,nullptr);
            if (file==INVALID_HANDLE_VALUE) return false;
            struct Close { HANDLE value; ~Close() { CloseHandle(value); } } close{file};
            LARGE_INTEGER size{};
            if (!GetFileSizeEx(file,&size) || size.QuadPart!=1880576) return false;
            StartupShaders::Bytes bytes(static_cast<std::size_t>(size.QuadPart));
            DWORD n{};
            if (!ReadFile(file,bytes.data(),static_cast<DWORD>(bytes.size()),&n,nullptr) ||
                n!=bytes.size() || modules::sha256(bytes)!=supported) return false;
            borrowed=LoadLibraryExW(path.c_str(),nullptr,LOAD_LIBRARY_SEARCH_SYSTEM32);
            return borrowed!=nullptr;
        }

        void wait(const std::int64_t* seconds) {
            if (reinterpret_cast<uintptr_t>(_ReturnAddress())==returnSite &&
                seconds && *seconds==6 && pending.exchange(false)) {
                ++hits;
                return;
            }
            native(seconds);
        }
    }
    void start() {
        // Only the private std::this_thread::sleep_for<seconds> instantiation
        // at CNO's startup call. Never change OS waits or another caller.
        // SKSE loads the game folder before the files that MO2 adds. A CNO in
        // there has already waited when a core in MO2 gets here.
        loadedFirst=GetModuleHandleW(library)!=nullptr;
        if (!prepare()) {
            SKSE::log::info("CNO_WAIT skipped=absent_or_unsupported");
            return;
        }
        auto image=modules::confirmed(library,supported,0x64530,0x6b,
            "96FDB029837DAC1E3ECA93963993FBD6E73DE88E2E8AB2F78C2EB05B21117151");
        if (!image || (borrowed && image!=reinterpret_cast<uintptr_t>(borrowed)) ||
            !modules::directCall(image+0x64591,image+0x68e00) ||
            modules::sha256(StartupShaders::View{reinterpret_cast<const StartupShaders::Byte*>(image+0x68e00),30})
                !="BF6C0B9CED4A878C007EE3D498E11AD0822BAB26B85F804DE05DED953F438100") {
            SKSE::log::info("CNO_WAIT skipped=not_loaded_or_unsupported");
            return;
        }
        target=reinterpret_cast<void*>(image+0x68e00);
        returnSite=image+0x64596;
        installed=SuiteMinHook::initialize()==MH_OK &&
                  MH_CreateHook(target,reinterpret_cast<void*>(wait),reinterpret_cast<void**>(&native))==MH_OK &&
                  SuiteMinHook::enableTargets({&target,1})==MH_OK;
        pending=installed;
        SKSE::log::info("CNO_WAIT installed={}",installed);
    }
    void finish() {
        pending=false;
        if (installed) {
            auto status=SuiteMinHook::disableTargets({&target,1});
            SKSE::log::info("CNO_DONE skipped_waits={} disable={}{}",hits.load(),int(status),
                            loadedFirst && !hits ? " reason=loaded_first" : "");
            if (status!=MH_OK) return;
            installed=false;
        }
        if (borrowed) FreeLibrary(std::exchange(borrowed,nullptr));
#ifdef STARTUP_RUNTIME_170104
        if (REL::Module::get().version() == SKSE::RUNTIME_SSE_1_5_97 && GetModuleHandleW(library))
            SKSE::log::info("CNO_EXIT installed={}", protectShutdown());
#endif
    }
}
