// SPDX-License-Identifier: GPL-3.0-or-later
// Private controller, no game process, no hooks. Reads live source directories.
#include <usvfs.h>
#include <fstream>
#include <iostream>
#include <chrono>

int main(int argc, char** argv)
try {
    if (argc != 3 && argc != 4) throw std::runtime_error("expected roots.tsv dump");
    std::locale loc(std::locale(), new fs::detail::utf8_codecvt_facet);
    fs::path::imbue(loc);
    const auto id = "Optional_" + std::to_string(GetCurrentProcessId()) + "_test";
    if (argc == 4) usvfsInitLogging(true);
    auto params = usvfsCreateParameters();
    usvfsSetInstanceName(params, id.c_str());
    if (!usvfsConnectVFS(params)) throw std::runtime_error("connect");
    usvfsFreeParameters(params);
    usvfsAddSkipDirectory(L".git");
    usvfsAddSkipFileSuffix(L".mohidden");
    if (argc == 4 && std::string(argv[3]) == "historical")
        usvfsAddSkipDirectory(L"SSEEdit Cache");
    std::ifstream in(argv[1], std::ios::binary);
    std::string line;
    int count = 0;
    auto start = std::chrono::steady_clock::now();
    while (std::getline(in, line)) {
        auto sep = line.find('\t', 2);
        if (sep == std::string::npos) throw std::runtime_error("invalid command");
        auto source = fs::path(line.substr(sep+1));
        auto dest = fs::path(line.substr(2,sep-2));
        const auto kind = line[0];
        bool ok = true;
        switch (kind) {
        case 'L': usvfsClearVirtualMappings(); break;
        case 'S': usvfsClearSkipFileSuffixes(); break;
        case 'T': usvfsClearSkipDirectories(); break;
        case 'F': ok = usvfsVirtualLinkFile(source.c_str(), dest.c_str(), 0); break;
        default:
            ok = usvfsVirtualLinkDirectoryStatic(source.c_str(), dest.c_str(),
                LINKFLAG_RECURSIVE | (kind == 'C' ? LINKFLAG_CREATETARGET :
                kind == 'E' ? LINKFLAG_FAILIFEXISTS : kind == 'K' ? LINKFLAG_FAILIFSKIPPED : 0));
        }
        const auto error = GetLastError();
        if (kind == 'X' ? ok || error != ERROR_PATH_NOT_FOUND :
            kind == 'E' ? ok || error != ERROR_FILE_EXISTS : kind == 'K' ? ok : !ok)
            throw std::runtime_error("unexpected mapping result at " + std::to_string(count) +
                                     " error=" + std::to_string(error));
        ++count;
    }
    if (!in.eof() || !count) throw std::runtime_error("empty input");
    char name[256] = {};
    usvfsGetCurrentVFSName(name, sizeof(name));
    double ms = std::chrono::duration<double,std::milli>(std::chrono::steady_clock::now()-start).count();
    size_t n = 0;
    usvfsCreateVFSDump(nullptr, &n);
    if (!n) throw std::runtime_error("empty dump");
    std::vector<char> buf(n+1);
    ++n;
    if (!usvfsCreateVFSDump(buf.data(), &n)) throw std::runtime_error("dump");
    std::ofstream out(argv[2], std::ios::binary);
    out.exceptions(std::ios::badbit | std::ios::failbit);
    out.write(buf.data(), n);
    out.close();
    usvfsDisconnectVFS();
    std::cout << count << " mappings, " << n << " bytes, " << ms << " ms\n";
    return 0;
} catch (const std::exception& e) {
    std::cerr << e.what() << '\n';
    return 1;
}
