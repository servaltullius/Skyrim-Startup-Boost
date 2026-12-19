#include "PCH.h"
#include "../suite/SuiteModules.h"
#include "LiveSite.h"
#include "LiveDirectories.h"
#include "../suite/ScopedImport.h"
#include "../suite/Compatibility.h"
#include <intrin.h>

namespace startup::suite::LiveWalk {
    namespace {
        Site site;
        std::atomic<DWORD> owner{};
        std::mutex lifetime;
        std::unique_ptr<Walk> trial;
        std::shared_ptr<AnimationRead> hints;
        bool closed{};
        HANDLE WINAPI first(LPCSTR path,LPWIN32_FIND_DATAA out) {
            const auto error=GetLastError();
            if (owner.load(std::memory_order_acquire)==GetCurrentThreadId() &&
                reinterpret_cast<std::uintptr_t>(_ReturnAddress())==site.first) return trial->first(path,out,error);
            SetLastError(error);
            return FindFirstFileA(path,out);
        }
        BOOL WINAPI next(HANDLE h,LPWIN32_FIND_DATAA out) {
            const auto error=GetLastError();
            if (owner.load(std::memory_order_acquire)==GetCurrentThreadId() &&
                reinterpret_cast<std::uintptr_t>(_ReturnAddress())==site.next) return trial->next(h,out,error);
            SetLastError(error);
            return FindNextFileA(h,out);
        }
        BOOL WINAPI closeSearch(HANDLE h) {
            const auto error=GetLastError();
            if (owner.load(std::memory_order_acquire)==GetCurrentThreadId() &&
                reinterpret_cast<std::uintptr_t>(_ReturnAddress())==site.close) return trial->close(h,error);
            SetLastError(error);
            return FindClose(h);
        }
        ScopedImport calls[]{
            {"FindClose",reinterpret_cast<void*>(&closeSearch)},
            {"FindNextFileA",reinterpret_cast<void*>(&next)},
            {"FindFirstFileA",reinterpret_cast<void*>(&first)}
        };
        bool restore() {
            bool ok=true;
            for (auto& call:calls) if (call.attached && !call.change(false)) ok=false;
            return ok;
        }
        bool install(HMODULE image) {
            const std::uintptr_t slots[]{site.closeSlot,site.nextSlot,site.firstSlot};
            for (auto& call:calls) {
                if (!call.resolve(image,"KERNEL32.dll") ||
                    reinterpret_cast<std::uintptr_t>(call.slot)!=slots[&call-calls]) return false;
            }
            for (auto& call:calls) if (!call.change(true)) return false;
            return true;
        }
    }

    void start() {
        std::scoped_lock guard(lifetime);
        if (closed || trial) return;
        if (!REL::Module::IsAE()) {
            compat::walk.report("runtime");
            return;
        }
        auto image=GetModuleHandleW(L"CRDW.dll");
        site=Reader{{PluginImage::mapped(image)}}.find();
        char path[MAX_PATH]{};
        const auto n=GetModuleFileNameA(nullptr,path,MAX_PATH);
        if (!site || !n || n>=MAX_PATH || !std::strrchr(path,'\\')) {
            compat::walk.report("unsupported");
            SKSE::log::info("LIVE_WALK skipped=unsupported");
            return;
        }
        std::strrchr(path,'\\')[1]=0;
        auto work=std::make_unique<Walk>();
        work->init(path,settings().audit(Module::LiveWalk));
        if (!install(image)) {
            compat::walk.report("imports",0,0,0,!restore());
            SKSE::log::info("LIVE_WALK skipped=imports");
            return;
        }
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
            if (finalAttempt) compat::walk.report("busy",0,0,0,true);
            SKSE::log::warn("LIVE_WALK_BUSY final={}",finalAttempt);
            return;
        }
        closed=true;
        owner.store(0,std::memory_order_release);
        const auto restored=restore();
        auto w=std::move(trial);
        w->team.finish();
        if (w->fallback && !w->failed && !w->different && restored)
            compat::walk.report("unsupported_path",w->checked,w->used);
        else compat::walk.finish(w->audit,w->checked,w->used,w->different,w->failed || !restored);
        SKSE::log::info("LIVE_WALK_FALLBACK count={}",w->fallback);
        SKSE::log::info("LIVE_WALK_RESULT roots={} opens={} ends={} items={} files={} used={} checked={} parallel={} different={} failed={} restored={} sequence={:016x}",
            w->mask,w->opens,w->ends,w->items,w->files,w->used,w->checked,w->parallel,w->different,w->failed,int(restored),w->sequence);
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
