// Diagnostic build only. Both arms call the same native searches and preserve last error.
#pragma once
#include "WalkStudy.h"
#include <SKSE/IAT.h>
#include <future>

namespace walk_study {
    struct Trial {
        Trace live;
        DWORD owner{};
        bool ahead{}, installed{}, restored{};
        Clock::time_point start;
        std::future<Trace> task;
    };
    inline Trial* run{};
    inline void prepare(bool ahead) {
        char path[MAX_PATH]{};
        auto n = GetModuleFileNameA(nullptr, path, MAX_PATH);
        if (!n || n >= MAX_PATH) return;
        auto last = strrchr(path, '\\');
        if (!last) return;
        last[1] = 0;
        // Do not join an unfinished task from the DLL unload path.
        run = new Trial;
        run->owner = GetCurrentThreadId();
        run->ahead = ahead;
        run->start = Clock::now();
        if (ahead) run->task = std::async(std::launch::async, enumerate, std::string(path));
    }
    template<class Call, class Valid>
    auto capture(const char* path, WIN32_FIND_DATAA* out, Call call, Valid valid) {
        if (GetCurrentThreadId() != run->owner || run->live.failed) return call();
        const auto begin = Clock::now();
        const auto result = call();
        const auto error = GetLastError();
        const auto now = Clock::now();
        auto& trace = run->live;
        if (trace.rows.empty()) trace.first = begin;
        trace.done = now;
        trace.api += now-begin;
        try { trace.record(path, valid(result) ? out : nullptr, error); }
        catch (...) { trace.failed = true; }
#ifdef STARTUP_OVERLAP_STUDY
        if (!path && !result && trace.opens == trace.ends)
            startup::suite::OverlapStudy::rootEnd();
#endif
        SetLastError(error);
        return result;
    }

    HANDLE WINAPI first(LPCSTR path, LPWIN32_FIND_DATAA out) {
        return capture(path, out, [&] { return FindFirstFileA(path, out); },
                       [](HANDLE h) { return h != INVALID_HANDLE_VALUE; });
    }
    BOOL WINAPI next(HANDLE h, LPWIN32_FIND_DATAA out) {
        return capture(nullptr, out, [&] { return FindNextFileA(h, out); }, [](BOOL ok) { return ok != FALSE; });
    }

    struct Import {
        const char* name;
        void* observer;
        void** slot{};
        void* original{};
        bool attached{};
        bool change(bool enable) {
            DWORD old{}, ignored{};
            if (!VirtualProtect(slot, sizeof(void*), PAGE_READWRITE, &old)) return false;
            auto source = enable ? original : observer;
            auto target = enable ? observer : original;
            auto ok = InterlockedCompareExchangePointer(slot, target, source) == source;
            if (ok) attached = enable;
            return VirtualProtect(slot, sizeof(void*), old, &ignored) && ok;
        }
    };
    inline Import calls[] = {{"FindFirstFileA", (void*)first}, {"FindNextFileA", (void*)next}};
    inline void restore() {
        if (!run) return;
        run->restored = true;
        for (auto& item : calls)
            if (item.attached && !item.change(false)) run->restored = false;
    }
    inline void install() {
        auto image = reinterpret_cast<REX::W32::HMODULE>(GetModuleHandleW(L"CRDW.dll"));
        if (!image || !run) return;
        for (auto& item : calls) {
            item.slot = SKSE::GetIATPtr<void*>(image, "KERNEL32.dll", item.name);
            item.original = (void*)GetProcAddress(GetModuleHandleW(L"kernel32.dll"), item.name);
            if (!item.slot || !item.original || *item.slot != item.original) return;
        }
        for (auto& item : calls) if (!item.change(true)) { restore(); return; }
        run->installed = true;
    }

    inline auto us(Clock::duration d) { return std::chrono::duration_cast<std::chrono::microseconds>(d).count(); }
    inline void report() {
        if (!run || !run->restored || GetCurrentThreadId() != run->owner) return;
        auto& live = run->live;
        Trace early;
        bool complete = run->task.valid() && run->task.wait_for(std::chrono::seconds(0)) == std::future_status::ready;
        if (complete) early = run->task.get();
        size_t changed{}, errors{}, names{}, sizes{}, attrs{};
        for (size_t i = 0; i < std::min(live.rows.size(), early.rows.size()); ++i) {
            auto& a = live.rows[i];
            auto& b = early.rows[i];
            changed += a != b;
            names += a.query != b.query || a.name != b.name;
            errors += a.error != b.error;
            sizes += a.high != b.high || a.low != b.low;
            attrs += a.attributes != b.attributes;
        }
        SKSE::log::info("WALK_STUDY ahead={} installed={} restored={} failed={} ready={} live={} files={} opens={} ends={} wait_us={} live_us={} api_us={} prepared={} items={} worker_us={} lead_us={} changed={} names={} sizes={} attrs={} errors={}",
            int(run->ahead), int(run->installed), int(run->restored), int(early.failed || live.failed), int(complete),
            live.rows.size(),live.files,live.opens,live.ends,us(live.first-run->start),us(live.done-live.first),us(live.api),
            early.rows.size(),early.files,us(early.done-early.first),complete ? us(live.first-early.done) : 0,
            changed,names,sizes,attrs,errors);
        if (run->restored) { delete run; run = nullptr; }
    }
}
