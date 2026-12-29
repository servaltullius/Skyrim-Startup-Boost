#include "PCH.h"
#include "../suite/SuiteModules.h"
#include "LiveSite.h"
#include "GameSearch.h"
#include "LiveDirectories.h"
#include "../suite/ScopedImport.h"
#include "../suite/Compatibility.h"
#include <intrin.h>

namespace startup::suite::LiveWalk {
    namespace {
        std::atomic<DWORD> owner{};
        std::mutex lifetime;
        std::unique_ptr<Walk> trial;
        std::shared_ptr<AnimationRead> hints;
        bool closed{};

        HANDLE WINAPI first(LPCSTR path,LPWIN32_FIND_DATAA out);
        BOOL WINAPI next(HANDLE h,LPWIN32_FIND_DATAA out);
        BOOL WINAPI closeSearch(HANDLE h);
        BOOL WINAPI attributes(LPCSTR path,GET_FILEEX_INFO_LEVELS level,LPVOID out);

        // One of the two that can walk through the folders. CRDW puts its own search in the place of the
        // game's. The game searches by itself without CRDW and in the modes in which CRDW changes nothing.
        struct Walker {
            const compat::Feature& feature;
            ScopedImport calls[3]{
                {"FindClose",reinterpret_cast<void*>(&closeSearch)},
                {"FindNextFileA",reinterpret_cast<void*>(&next)},
                {"FindFirstFileA",reinterpret_cast<void*>(&first)}
            };
            std::uintptr_t from{};         // Where its search comes back from FindFirstFileA, once known.
            const char* idle{"imports"};   // Why it gets no answers from here, or null.
            bool kept{};                   // Windows is not back in the place of a function of this file.

            const void* closing() const noexcept { return calls[0].slot; }
            const void* reading() const noexcept { return calls[1].slot; }
            const void* opening() const noexcept { return calls[2].slot; }
            void restore() {
                for (auto& call:calls) if (call.attached && !call.change(false)) kept=true;
            }
            bool resolve(HMODULE image) {
                for (auto& call:calls) if (!call.resolve(image,"KERNEL32.dll")) return false;
                return true;
            }
            void install() {
                for (auto& call:calls) if (!call.change(true)) return restore();
                idle=nullptr;
            }
            void report(const char* reason) const { feature.report(idle?idle:reason,0,0,0,kept); }
        } mod{compat::walk},game{compat::folders};
        ScopedImport sizes{"GetFileAttributesExA",reinterpret_cast<void*>(&attributes)};

        // The game searches for other files with the same code. Its walk begins at one of the eight roots.
        bool gameWalks(std::uintptr_t back,LPCSTR path) {
            if (game.idle || !(trial->depth?trial->game:trial->root(path))) return false;
            if (!game.from) {
                if (!gameSearch(GetModuleHandleW(nullptr),back,game.opening(),game.reading())) {
                    game.idle="search";
                    return false;
                }
                game.from=back;
                trial->game=true;
            }
            return back==game.from;
        }
        bool walking() noexcept { return owner.load(std::memory_order_acquire)==GetCurrentThreadId(); }

        HANDLE WINAPI first(LPCSTR path,LPWIN32_FIND_DATAA out) {
            const auto error=GetLastError();
            const auto back=reinterpret_cast<std::uintptr_t>(_ReturnAddress());
            if (walking() && (back==mod.from || gameWalks(back,path))) return trial->first(path,out,error);
            SetLastError(error);
            return FindFirstFileA(path,out);
        }
        // Only the one that opened a search has its handle.
        BOOL WINAPI next(HANDLE h,LPWIN32_FIND_DATAA out) {
            const auto error=GetLastError();
            if (walking() && trial->holds(h)) return trial->next(h,out,error);
            SetLastError(error);
            return FindNextFileA(h,out);
        }
        BOOL WINAPI closeSearch(HANDLE h) {
            const auto error=GetLastError();
            if (walking() && trial->holds(h)) return trial->close(h,error);
            SetLastError(error);
            return FindClose(h);
        }
        BOOL WINAPI attributes(LPCSTR path,GET_FILEEX_INFO_LEVELS level,LPVOID out) {
            const auto error=GetLastError();
            if (walking() && level==GetFileExInfoStandard)
                if (const auto known=trial->size(path,static_cast<WIN32_FILE_ATTRIBUTE_DATA*>(out),error)) return *known;
            SetLastError(error);
            return reinterpret_cast<decltype(&GetFileAttributesExA)>(sizes.original)(path,level,out);
        }
        // MissingFiles may already stand here. It gets every question that has no answer in this file.
        // Behind the function of another mod the game asks for each size itself.
        void installSizes(HMODULE image) {
            if (!sizes.resolve(image,"KERNEL32.dll")) {
#ifdef STARTUP_MISSING_FILES
                if (!sizes.slot || !MissingFiles::owns(*sizes.slot)) return;
                sizes.original=*sizes.slot;
#else
                return;
#endif
            }
            sizes.change(true);
        }
        void installMod() {
            const auto image=GetModuleHandleW(L"CRDW.dll");
            const auto site=Reader{{PluginImage::mapped(image)}}.find();
            if (!site) {
                mod.idle="unsupported";
                return;
            }
            const auto at=[](const void* slot) { return reinterpret_cast<std::uintptr_t>(slot); };
            if (!mod.resolve(image) || at(mod.opening())!=site.firstSlot || at(mod.reading())!=site.nextSlot ||
                at(mod.closing())!=site.closeSlot) return;
            mod.install();
            if (!mod.idle) mod.from=site.first;
        }
        void installGame() {
            const auto image=GetModuleHandleW(nullptr);
            if (!game.resolve(image)) return;
            game.install();
            if (!game.idle) installSizes(image);
        }
        void restore() {
            if (sizes.attached && !sizes.change(false)) game.kept=true;
            game.restore();
            mod.restore();
        }
    }

    // MissingFiles starts first and ends last.
    void start() {
        std::scoped_lock guard(lifetime);
        if (closed || trial) return;
        char path[MAX_PATH]{};
        const auto n=GetModuleFileNameA(nullptr,path,MAX_PATH);
        const auto name=n && n<MAX_PATH?std::strrchr(path,'\\'):nullptr;
        auto work=std::make_unique<Walk>();
        if (name) {
            name[1]=0;
            work->init(path,settings().audit(Module::LiveWalk));
            // Everything that can fail with an exception is done. Now the import tables may change.
            installMod();
            installGame();
        }
        if (mod.idle && game.idle) {
            mod.report(nullptr);
            game.report(nullptr);
            SKSE::log::info("LIVE_WALK skipped=imports");
            return;
        }
        if (sizes.attached) work->attributes=reinterpret_cast<decltype(work->attributes)>(sizes.original);
        if (settings().allows(Module::OarNameScan) && GetModuleHandleW(L"OpenAnimationReplacer.dll"))
            work->team.hints=hints=AnimationRead::launch();
        trial=std::move(work);
        owner.store(GetCurrentThreadId(),std::memory_order_release);
        SKSE::log::info("LIVE_WALK installed=1 audit={} tid={}",trial->audit,owner.load());
    }

    static void stop(bool finalAttempt) {
        std::scoped_lock guard(lifetime);
        if (closed || !trial) return;
        if (GetCurrentThreadId()!=owner.load() || trial->depth) {
            if (finalAttempt) (trial->game?game:mod).feature.report("busy",0,0,0,true);
            SKSE::log::warn("LIVE_WALK_BUSY final={}",finalAttempt);
            return;
        }
        closed=true;
        owner.store(0,std::memory_order_release);
        const bool answers=sizes.attached;
        restore();
        auto w=std::move(trial);
        w->team.finish();
        const auto& walker=w->game?game:mod;
        const bool kept=mod.kept || game.kept;
        const auto checked=w->checked+w->sizes.checked,used=w->used+w->sizes.used;  // Folders and sizes.
        (w->game?mod:game).report("no_eligible_input");
        if (w->fallback && !w->failed && !w->different && !kept)
            walker.feature.report("unsupported_path",checked,used);
        else if (walker.idle) walker.report(nullptr);
        else walker.feature.finish(w->audit,checked,used,w->different,w->failed || kept);
        SKSE::log::info("LIVE_WALK_FALLBACK count={}",w->fallback);
        SKSE::log::info("LIVE_WALK_SIZES game={} attached={} used={} checked={} late={}",int(w->game),int(answers),w->sizes.used,w->sizes.checked,w->sizes.late);
        SKSE::log::info("LIVE_WALK_RESULT roots={} opens={} ends={} items={} files={} used={} checked={} parallel={} different={} failed={} restored={} sequence={:016x}",
            w->mask,w->opens,w->ends,w->items,w->files,w->used,w->checked,w->parallel,w->different,w->failed,int(!kept),w->sequence);
    }
    void inputLoaded() { stop(false); }
    void finish() {
        stop(true);
        std::scoped_lock guard(lifetime);
        if (auto job=std::move(hints)) {
            job->cancel();
            auto s=job->stats();
            SKSE::log::info("HKX_READ queued={} done={} bytes={} ms={} pending={}",s.queued,s.done,s.bytes,s.ms,s.pending);
        }
    }
}
