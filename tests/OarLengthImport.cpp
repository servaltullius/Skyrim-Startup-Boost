// Offline compatibility check. Do not load plugins or execute their code.
#include "../startup/oar/LengthImport.h"
#include <cstdio>

int wmain(int argc, wchar_t** argv) {
    if (argc < 2) return 1;
    for (int i=1; i<argc; ++i) {
        const auto file = CreateFileW(argv[i], GENERIC_READ,
            FILE_SHARE_READ|FILE_SHARE_WRITE|FILE_SHARE_DELETE, nullptr, OPEN_EXISTING, 0, nullptr);
        if (file == INVALID_HANDLE_VALUE) return 2;
        const auto mapping = CreateFileMappingW(file, nullptr, PAGE_READONLY|SEC_IMAGE_NO_EXECUTE, 0, 0, nullptr);
        CloseHandle(file);
        if (!mapping) return 3;
        const auto base = MapViewOfFile(mapping, FILE_MAP_READ, 0, 0, 0);
        CloseHandle(mapping);
        if (!base) return 4;
        const auto match = startup::suite::OarStringLength::lengthImport(static_cast<HMODULE>(base));
        if (match.slot) std::printf("%s %llu\n", match.provider,
            static_cast<unsigned long long>(reinterpret_cast<std::uintptr_t>(match.slot)-
                                            reinterpret_cast<std::uintptr_t>(base)));
        else std::puts("unavailable");
        if (!UnmapViewOfFile(base)) return 5;
    }
}
