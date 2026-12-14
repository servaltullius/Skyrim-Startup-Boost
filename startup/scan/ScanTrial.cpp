// Private SKSE main-thread measurements for the Skyrim startup scan.
#include "ScanSession.h"

namespace {
    constexpr char name[] = "SkyrimLoadTrace";
    constexpr REL::Version version{0,1,4,0};
    constexpr auto runtime=SKSE::RUNTIME_SSE_1_6_1170;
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
    *info={SKSE::PluginInfo::kVersion,name,version.pack()};
    return true;
}
SKSE_PLUGIN_LOAD(const SKSE::LoadInterface* skse)
{
    if (!skse || skse->IsEditor() || skse->RuntimeVersion()!=runtime) return false;
    SKSE::Init(skse,{.logName=name});
    const auto* bus=SKSE::GetMessagingInterface();
    return bus && bus->RegisterListener(StartupScan::onMessage);
}
