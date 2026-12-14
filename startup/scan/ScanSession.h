#pragma once
#include "PCH.h"
#include <Windows.h>
#include <sstream>
#include <utility>
#include "ScanStats.h"

// The standalone and combined SKSE clients share a single scan lifecycle.
// Only the optional MO2 extension owns the returned counters.
namespace StartupScan {
    inline ScanStats::End finish{};
    inline void onMessage(SKSE::MessagingInterface::Message* m)
    {
        if (!m) return;
        using Bus=SKSE::MessagingInterface;
        if (m->type==Bus::kPostPostLoad && !finish) {
            const auto module=GetModuleHandleW(L"usvfs_x64.dll");
            if (!module) {
                SKSE::log::info("Startup scan inactive: no USVFS");
                return;
            }
            const auto start=reinterpret_cast<ScanStats::Begin>(
                GetProcAddress(module,"usvfsBeginStartupScanV1"));
            const auto end=reinterpret_cast<ScanStats::End>(
                GetProcAddress(module,"usvfsEndStartupScanV1"));
            if (start && end && start()) finish=end;
            else SKSE::log::info("Startup scan inactive: extension missing or not ready");
        } else if (m->type==Bus::kInputLoaded && finish) {
            const auto* view=std::exchange(finish,nullptr)();
            if (!view || view->tid!=GetCurrentThreadId()) {
                SKSE::log::error("No valid scan");
                return;
            }
            try {
                std::ostringstream out;
                for (const auto& g:view->group) {
                    out << "SCAN";
                    for (auto n:g.v) out << '\t' << n;
                    out << '\n';
                }
                SKSE::log::info("DIR1\t{}\t{}\t{}\n{}ENDDIR",GetCurrentProcessId(),
                                view->tid,view->mode,std::move(out).str());
            } catch (...) { SKSE::log::error("Incomplete scan"); }
        }
    }
}
