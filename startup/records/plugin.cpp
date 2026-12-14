// Same descriptor as CommonLibSSE-NG's plugin rule for Modex v2.2.1.
#include <SKSE/SKSE.h>
using namespace std::literals;
SKSEPluginInfo(
    .Version = { 2, 0, 0, 0 },
    .Name = "Modex"sv,
    .Author = "Patchuli"sv,
    .SupportEmail = ""sv,
    .StructCompatibility = SKSE::StructCompatibility::Independent,
    .RuntimeCompatibility = SKSE::VersionIndependence::AddressLibrary
)
