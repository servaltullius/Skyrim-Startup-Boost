// SPDX-License-Identifier: GPL-3.0-or-later
// Only link this executable to the fault-injection DLL, never to MO2.
#include <windows.h>
#include <usvfs.h>
#include <filesystem>
#include <iostream>
#include <stdexcept>
#include <vector>

static void check(bool ok, const char* what)
{
    if (!ok) throw std::runtime_error(what);
}

int wmain(int argc, wchar_t** argv)
try {
    check(argc == 2, "expected private fixture directory");
    const auto root = std::filesystem::absolute(argv[1]);
    check(std::filesystem::create_directories(root / "source"), "use a fresh fixture");
    auto p = usvfsCreateParameters();
    auto instance = "Recovery_" + std::to_string(GetCurrentProcessId()) + "_test";
    usvfsSetInstanceName(p, instance.c_str());
    check(usvfsConnectVFS(p), "connect");
    auto enqueue = [&](const wchar_t* leaf) {
        return usvfsVirtualLinkDirectoryStatic((root / "source").c_str(),
            (root / leaf).c_str(), LINKFLAG_RECURSIVE);
    };
    for (auto fault : {L"throw-here", L"sync-here"}) {
        for (int reset = 0; reset < 4; ++reset) {
            check(enqueue(L"partial") && enqueue(fault), "enqueue");
            size_t count = 0;
            SetLastError(0);
            if (reset == 0) {
                char name[256] = {};
                usvfsGetCurrentVFSName(name, sizeof(name));
                check(!*name && GetLastError() == ERROR_INVALID_DATA, "void flush");
            } else {
                check(!usvfsGetVFSProcessList(&count, nullptr) &&
                      GetLastError() == ERROR_INVALID_DATA, "failed flush");
            }
            check(!usvfsGetVFSProcessList(&count, nullptr) &&
                  GetLastError() == ERROR_INVALID_DATA, "must block partial tree");
            check(!enqueue(L"ignored"), "link after failure");
            switch (reset) {
            case 0: usvfsClearVirtualMappings(); break;
            case 1: check(usvfsConnectVFS(p), "reconnect"); break;
            case 2: check(usvfsCreateVFS(p), "create"); break;
            case 3: usvfsDisconnectVFS(); check(usvfsConnectVFS(p), "disconnect"); break;
            }
            check(enqueue(L"recovered"), "new mapping");
            size_t n = 0;
            usvfsCreateVFSDump(nullptr, &n);
            check(n > 0, "empty tree");
            std::vector<char> data(++n);
            check(usvfsCreateVFSDump(data.data(), &n), "dump");
            const std::string tree(data.data(), n);
            check(tree.find("recovered") != tree.npos && tree.find("partial") == tree.npos,
                  "stale mapping");
            usvfsClearVirtualMappings();
        }
    }
    // Compare a normalized subtree to the original synchronous recursion.
    // FAILIFSKIPPED forces synchronous processing. There are no skip rules.
    const auto dest = root / "dest";
    const auto physical = dest / "LongDirectoryName";
    std::filesystem::create_directories(physical);
    wchar_t buf[32768];
    DWORD length = GetShortPathNameW(physical.c_str(), buf, 32768);
    check(length && length < 32768, "GetShortPathName");
    const auto alias = std::filesystem::path(buf).filename();
    check(alias.native().find(L'~') != std::wstring::npos, "need short names enabled");
    std::filesystem::create_directories(root / "source" / alias / "sync-here");
    std::filesystem::create_directories(root / "source" / alias / "sibling");
    std::string reference;
    for (unsigned flags : {LINKFLAG_RECURSIVE | LINKFLAG_FAILIFSKIPPED, LINKFLAG_RECURSIVE}) {
        check(usvfsVirtualLinkDirectoryStatic((root / "source").c_str(), dest.c_str(),
                                             flags), "nested link");
        size_t n = 0;
        usvfsCreateVFSDump(nullptr, &n);
        check(n > 0, "empty nested tree");
        std::vector<char> data(++n);
        check(usvfsCreateVFSDump(data.data(), &n), "nested dump");
        const std::string tree(data.data(), n);
        check(tree.find("sibling") != tree.npos && tree.find("sync-here") == tree.npos,
              "nested fault not reproduced");
        if (reference.empty()) reference = tree;
        else check(reference == tree, "different nested failure behavior");
        usvfsClearVirtualMappings();
    }
    std::cout << "KNOWN LIMIT nested FALSE ignored by both synchronous and batch paths\n";
    usvfsDisconnectVFS();
    usvfsFreeParameters(p);
    std::cout << "PASS 2 failure modes x 4 reset paths\n";
    return 0;
} catch (const std::exception& e) {
    std::cerr << e.what() << '\n';
    return 1;
}
