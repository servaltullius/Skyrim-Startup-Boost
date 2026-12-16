// SPDX-License-Identifier: GPL-3.0-or-later
// Standalone QA process. No import library keeps the DLL loaded.
#include <windows.h>
#include <string>
#include <iostream>
#include <stdexcept>

template <class T>
T api(HMODULE module, const char* name) {
    auto proc = GetProcAddress(module, name);
    if (!proc) throw std::runtime_error(name);
    return reinterpret_cast<T>(proc);
}

int wmain(int argc, wchar_t** argv)
try {
    if (argc != 3) throw std::runtime_error("expected DLL and fixture paths");
    auto source = std::wstring(argv[2]) + L"\\a";
    auto destination = std::wstring(argv[2]) + L"\\virtual";
    for (int i=0; i<32; ++i) {
        auto module = LoadLibraryW(argv[1]);
        if (!module) throw std::runtime_error("load");
        auto make = api<void*(__cdecl*)()>(module, "usvfsCreateParameters");
        auto release = api<void(__cdecl*)(void*)>(module, "usvfsFreeParameters");
        auto set = api<void(__cdecl*)(void*,const char*)>(module, "usvfsSetInstanceName");
        auto connect = api<BOOL(WINAPI*)(const void*)>(module,
            sizeof(void*)==8 ? "usvfsConnectVFS" : "_usvfsConnectVFS@4");
        auto disconnect = api<void(WINAPI*)()>(module,
            sizeof(void*)==8 ? "usvfsDisconnectVFS" : "_usvfsDisconnectVFS@0");
        auto link = api<BOOL(WINAPI*)(LPCWSTR,LPCWSTR,unsigned)>(module,
            sizeof(void*)==8 ? "usvfsVirtualLinkDirectoryStatic" : "_usvfsVirtualLinkDirectoryStatic@12");
        auto dump = api<BOOL(WINAPI*)(char*,size_t*)>(module,
            sizeof(void*)==8 ? "usvfsCreateVFSDump" : "_usvfsCreateVFSDump@8");
        auto p = make();
        const auto name = "Lifetime_" + std::to_string(GetCurrentProcessId()) + "_test";
        set(p,name.c_str());
        if (!connect(p)) throw std::runtime_error("connect");
        for (int j=0;j<32;++j)
            if (!link(source.c_str(), destination.c_str(), 8)) throw std::runtime_error("link");
        if (i%2 == 0) {
            size_t size=0;
            dump(nullptr,&size);
            if (size < 1024) throw std::runtime_error("dump before disconnect");
        }
        if (i%4 == 3 && !connect(p)) throw std::runtime_error("reconnect");
        release(p);
        disconnect();
        if (!FreeLibrary(module) || GetModuleHandleW(argv[1])) throw std::runtime_error("unload");
    }
    std::cout << "PASS 32 unloads, 16 parallel, 8 pending disconnect, 8 pending reconnect\n";
    return 0;
} catch (const std::exception& e) {
    std::cerr << e.what() << '\n';
    return 1;
}
