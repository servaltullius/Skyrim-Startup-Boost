// Linked only into a temporary MSVC instrumented DLL. The calling SKSE
// client identifies the first main menu. pgobootrun binds per module.
#include <pgobootrun.h>

extern "C" __declspec(dllexport) void ZStartupProfileMenuV1() noexcept {
    PogoAutoSweepW(L"Startup");
}
