#include "PCH.h"
#include "SuiteModules.h"
#include "AsciiConversion.h"
#include "ScopedImport.h"
#include <mutex>

namespace startup::suite::text {
    namespace {
        // Each plugin has its own import slots, sampling and failure state.
        // A wrapper that outlives removal can always call the system API.
        template<Module Id> struct Route {
            inline static Conversion conversion;
            static int WINAPI widen(UINT cp,DWORD flags,LPCCH s,int n,LPWSTR d,int capacity) noexcept {
                return conversion.apply(cp,flags,s,n,d,capacity,[&] {
                    return MultiByteToWideChar(cp,flags,s,n,d,capacity);
                });
            }
            static int WINAPI narrow(UINT cp,DWORD flags,LPCWCH s,int n,LPSTR d,int capacity,
                                     LPCCH replacement,LPBOOL substituted) noexcept {
                auto native=[&] { return WideCharToMultiByte(cp,flags,s,n,d,capacity,replacement,substituted); };
                if (replacement || substituted) return native();
                return conversion.apply(cp,flags,s,n,d,capacity,native);
            }

            const char* name;
            const wchar_t* dll;
            HMODULE image{};
            ScopedImport read{"MultiByteToWideChar",reinterpret_cast<void*>(&widen)};
            ScopedImport write{"WideCharToMultiByte",reinterpret_cast<void*>(&narrow)};
            bool armed{},failure{};

            bool restore() noexcept {
                conversion.active.store(false,std::memory_order_release);
                if (GetModuleHandleW(dll)!=image) return false;
                const bool a=!read.attached || read.change(false);
                const bool b=!write.attached || write.change(false);
                return a && b;
            }
            void start(const Config& cfg) {
                if (!cfg.allows(Id)) return;
                const auto mod=GetModuleHandleW(dll);
                if (!mod || image) return;
                image=mod;
                // A new build may only import one direction. Each slot must
                // still be unique and point to the original Windows function.
                const bool canRead=read.resolve(mod,"kernel32.dll");
                const bool canWrite=write.resolve(mod,"kernel32.dll");
                if (!canRead && !canWrite) return;
                conversion.audit=cfg.audit(Id);
                conversion.ansi=ansiRoundTrip();
                if ((canRead && !read.change(true)) || (canWrite && !write.change(true))) {
                    failure=!restore();
                    return;
                }
                armed=true;
                conversion.active.store(true,std::memory_order_release);
            }
            void finish() noexcept {
                if (!image) return;
                const auto restored=restore() && !failure;
                const auto checks=conversion.checked.load(), uses=conversion.used();
                const auto differences=conversion.different.load();
                const char* status=!restored?"error":differences?"mismatch":uses?"active":
                    checks?"verified":armed?"unused":"unavailable";
                try {
                    SKSE::log::info("SUITE_TEXT feature={} state={} checked={} used={} different={} restored={}",
                        name,status,checks,uses,differences,int(restored));
                } catch (...) {}
            }
        };
        Route<Module::ModexCells> cells{"Modex",L"Modex.dll"};
        Route<Module::Images> photos{"PhotoMode",L"po3_PhotoMode.dll"};
        Route<Module::KidIndex> keywords{"KID",L"po3_KeywordItemDistributor.dll"};
        std::mutex lifecycle;
        bool closed{};
    }

    // Called only when the existing module rejected its specialized site.
    // Do not re-scan binaries or change a working integration.
    void start(Module module) {
        std::scoped_lock lock(lifecycle);
        if (closed) return;
        if (module==Module::ModexCells) cells.start(settings());
        if (module==Module::Images) photos.start(settings());
        if (module==Module::KidIndex) keywords.start(settings());
    }
    void finish() {
        std::scoped_lock lock(lifecycle);
        if (closed) return;
        closed=true;
        cells.finish();
        photos.finish();
        keywords.finish();
    }
}
