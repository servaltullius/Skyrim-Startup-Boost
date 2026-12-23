// Offline screening only. Use known local DLLs and never run their entry points.
// Build with the same HDE64 object and include path as the suite tests.
#include "../startup/records/ModexSite.h"
#include "../startup/pixels/ImageSite.h"
#include "../startup/suite/RaceProbeSite.h"
#include "../startup/suite/ScopedImport.h"
#include "../startup/kid/PluginFilter.h"
#include "../startup/oar/NameScanSite.h"
#include "../startup/fonts/MenuSite.h"
#include "../startup/walkcache/LiveSite.h"
#include <cstdio>

using namespace startup::suite;

// An unresolved import still holds its own hint/name offset, which is unique per
// function. Use it where the live check compares against the kernel address.
static std::uintptr_t unresolved(HMODULE mod, const char* name) {
    ScopedImport call{name, nullptr};
    return call.locate(mod, "kernel32.dll") ? reinterpret_cast<std::uintptr_t>(*call.slot) : 0;
}

static int inspect(HMODULE mod, std::wstring_view feature) {
    auto image = PluginImage::mapped(mod);
    if (!image.base) return 6;
    bool match = false, resize = false;
    // The file contains absolute vtable entries relative to its preferred base.
    const auto preferred = static_cast<std::uintptr_t>(image.read<IMAGE_NT_HEADERS64>(
        image.read<DWORD>(offsetof(IMAGE_DOS_HEADER, e_lfanew))).OptionalHeader.ImageBase);
    if (feature == L"Modex") {
        // CRT imports are unresolved in an offline image.
        match = bool(ModexCells::Reader{{image}}.find(false));
    } else if (feature == L"PGLite") {
        ScopedImport call{"PathMatchSpecW", nullptr};
        match = call.locate(mod, "SHLWAPI.dll");
    } else if (feature == L"PhotoMode") {
        const Images::Reader reader{{image}};
        const auto photo = reader.photo();
        match = bool(photo);
        resize = bool(reader.cubic(photo));
    } else if (feature == L"Wheeler") {
        match = bool(Images::Reader{{image}}.wheel());
    } else if (feature == L"RaceSwapper") {
        image.base = preferred;
        match = bool(RaceModelProbe::Image{image}.find());
    } else if (feature == L"KID") {
        match = bool(KidFilter::Reader{{image}}.find());
    } else if (feature == L"OARNames") {
        match = bool(OarNameScan::Reader::inspect(mod, false).find());
    } else if (feature == L"OARRefresh") {
        const OarRefresh::Reader::Locks locks{unresolved(mod, "AcquireSRWLockShared"), unresolved(mod, "ReleaseSRWLockShared"),
                                              unresolved(mod, "AcquireSRWLockExclusive"), unresolved(mod, "ReleaseSRWLockExclusive")};
        image.base = preferred;
        const auto site = OarRefresh::Reader{image}.find(locks);
        match = bool(site);
        resize = match && site.partition;
    } else if (feature == L"MenuFonts") {
        match = bool(MenuFaces::Reader{{image}}.find());
    } else if (feature == L"CRDW") {
        match = bool(LiveWalk::Reader{{image}}.find()) && unresolved(mod, "FindFirstFileA") &&
                unresolved(mod, "FindNextFileA") && unresolved(mod, "FindClose");
    } else return 7;
    ScopedImport widen{"MultiByteToWideChar", nullptr}, narrow{"WideCharToMultiByte", nullptr};
    const bool conversions = widen.locate(mod, "kernel32.dll") && narrow.locate(mod, "kernel32.dll");
    std::printf("site=%d resize=%d text_imports=%d\n", int(match), int(resize), int(conversions));
    return 0;
}

int wmain(int argc, wchar_t** argv) {
    if (argc != 3) return 1;
    const auto file = CreateFileW(argv[2], GENERIC_READ, FILE_SHARE_READ | FILE_SHARE_DELETE,
                                  nullptr, OPEN_EXISTING, FILE_ATTRIBUTE_NORMAL, nullptr);
    if (file == INVALID_HANDLE_VALUE) return 2;
    const auto map = CreateFileMappingW(file, nullptr, PAGE_READONLY | SEC_IMAGE_NO_EXECUTE, 0, 0, nullptr);
    CloseHandle(file);
    if (!map) return 3;
    const auto base = MapViewOfFile(map, FILE_MAP_READ, 0, 0, 0);
    CloseHandle(map);
    if (!base) return 4;
    const int result = inspect(static_cast<HMODULE>(base), argv[1]);
    return UnmapViewOfFile(base) ? result : 5;
}
