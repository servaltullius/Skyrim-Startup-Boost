// Diagnostic-only client. Observe the existing tkl.2-io query stream from
// SKSE post-load to input. Defer all formatting until data loading is done.
#include "PCH.h"
#include <chrono>
#include <map>
#include <sstream>
#include <Windows.h>
#include "LookupProfile.h"

namespace {
    constexpr char name[] = "SkyrimLoadTrace";
    constexpr REL::Version version{0, 1, 2, 0};
    constexpr auto runtime = SKSE::RUNTIME_SSE_1_6_1170;
    using Clock = std::chrono::steady_clock;
    using Ns = std::chrono::nanoseconds;
    Clock::time_point origin;
    unsigned failures{};
#include "LookupRows.inl"

    struct Mark {
        std::int64_t elapsed{}, epoch{};
        DWORD thread{};
        IO_COUNTERS io{};
        void capture()
        {
            elapsed = std::chrono::duration_cast<Ns>(Clock::now()-origin).count();
            epoch = std::chrono::duration_cast<Ns>(
                std::chrono::system_clock::now().time_since_epoch()).count();
            thread = GetCurrentThreadId();
            if (!GetProcessIoCounters(GetCurrentProcess(), &io)) ++failures;
        }
        void write(std::ostream& out, const char* label) const
        {
            out << "MARK\t" << label << '\t' << elapsed << '\t' << epoch << '\t' << thread
                << '\t' << io.ReadOperationCount << '\t' << io.ReadTransferCount
                << '\t' << io.WriteOperationCount << '\t' << io.OtherOperationCount << '\n';
        }
    } beginMark, postMark, endMark;

    void onMessage(SKSE::MessagingInterface::Message* m)
    {
        using Bus = SKSE::MessagingInterface;
        static unsigned stage{};
        if (!m) return;
        if (m->type == Bus::kPostLoad && stage == 0) {
            origin = Clock::now();
            beginMark.capture();
            startLookup();
            stage = 1;
        } else if (m->type == Bus::kPostPostLoad && stage == 1) {
            postMark.capture();
            stage = 2;
        } else if (m->type == Bus::kInputLoaded && stage == 2) {
            if (stopLookup) stopLookup();
            endMark.capture();
            stage = 3;
        } else if (m->type == Bus::kDataLoaded && stage == 3) {
            stage = 4;
            try {
                std::ostringstream out;
                beginMark.write(out,"start");
                postMark.write(out,"post");
                endMark.write(out,"input");
                lookupRows(out);
                SKSE::log::info("PRED3D1\t{}\n{}ENDD3D\t{}", GetCurrentProcessId(),
                    std::move(out).str(), failures + unsigned(!snapshot));
            } catch (...) { SKSE::log::error("Incomplete pre-D3D capture"); }
        }
    }
}

SKSE_PLUGIN_VERSION = [] {
    SKSE::PluginVersionData data{};
    data.PluginName(name);
    data.PluginVersion(version);
    data.CompatibleVersions({runtime});
    return data;
}();

SKSE_PLUGIN_QUERY(const SKSE::QueryInterface* skse, SKSE::PluginInfo* info)
{
    if (!skse || !info || skse->IsEditor() || skse->RuntimeVersion()!=runtime) return false;
    *info = {SKSE::PluginInfo::kVersion, name, version.pack()};
    return true;
}

SKSE_PLUGIN_LOAD(const SKSE::LoadInterface* skse)
{
    if (!skse || skse->IsEditor() || skse->RuntimeVersion()!=runtime) return false;
    SKSE::Init(skse,{.logName=name});
    const auto* messages = SKSE::GetMessagingInterface();
    return messages && messages->RegisterListener(onMessage);
}
