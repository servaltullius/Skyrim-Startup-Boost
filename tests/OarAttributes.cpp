#include "../startup/oar/EntryAttributes.h"
#ifdef STARTUP_PHASE3
#include "../startup/oar/Discovery.h"
#endif
#include <cstdio>
#include <stdexcept>

using startup::suite::OarProjects::EntryAttributes;
#define CHECK(expr) do { if (!(expr)) throw std::runtime_error(#expr); } while (false)

int main() {
    EntryAttributes entries;
    WIN32_FIND_DATAW file{};
    file.dwFileAttributes = FILE_ATTRIBUTE_ARCHIVE;
    file.nFileSizeHigh = 3;
    file.ftLastWriteTime.dwLowDateTime = 123;
    wcscpy_s(file.cFileName, L"한글.hkx");
    auto dir = file;
    dir.dwFileAttributes = FILE_ATTRIBUTE_DIRECTORY;
    wcscpy_s(dir.cFileName, L"actors");
    const HANDLE a = &file, b = &dir;
    constexpr auto root = L"data\\meshes\\*";
    constexpr auto path = L"data\\meshes\\actors\\한글.hkx";
    dir.nFileSizeLow = 4096;
    entries.open(a, root, &dir);
    CHECK(!entries.take(L"data\\meshes\\actors"));
    entries.open(b, L"data\\meshes\\actors\\*", &file);
    const auto* hit = entries.take(path);
    CHECK(hit);
    auto cached = *hit;
    CHECK(!entries.take(path));
    CHECK(cached.nFileSizeHigh == 3 && cached.ftLastWriteTime.dwLowDateTime == 123);
    auto other = cached;
    CHECK(EntryAttributes::same(cached, other));
    ++other.ftLastAccessTime.dwHighDateTime;
    CHECK(!EntryAttributes::same(cached, other));
    entries.next(a, &file);
    CHECK(!entries.take(path));
    CHECK(!entries.take(L"data\\meshes\\한글.hkx"));
    entries.next(b, &file);
    entries.close(b);
    entries.next(b, &file);
    CHECK(!entries.take(path));
    entries.next(a, &dir);
    entries.next(a, nullptr);
    CHECK(!entries.take(L"data\\meshes\\actors"));
    entries.open(a, L"data\\other\\*", &file);
    CHECK(!entries.take(L"data\\other\\한글.hkx"));
    for (const auto* name : {L".", L"..", L"child\\file"}) {
        dir.dwFileAttributes = FILE_ATTRIBUTE_ARCHIVE;
        wcscpy_s(dir.cFileName, name);
        entries.open(a, root, &dir);
        CHECK(!entries.take(std::wstring(L"data\\meshes\\") + name));
    }
    for (DWORD flag : {FILE_ATTRIBUTE_REPARSE_POINT, FILE_ATTRIBUTE_OFFLINE}) {
        file.dwFileAttributes = flag;
        entries.open(a, root, &file);
        CHECK(!entries.take(L"data\\meshes\\한글.hkx"));
    }
#ifdef STARTUP_PHASE3
    namespace fs = std::filesystem;
    using startup::suite::OarProjects::Discovery;
    const auto tree = fs::temp_directory_path() / (L"OarDiscovery-" + std::to_wstring(GetCurrentProcessId()));
    CHECK(fs::create_directory(tree));
    const auto oar = tree / "actor" / "OpenAnimationReplacer";
    const auto dar = tree / "actor" / "legacy" / "DYNAMICANIMATIONREPLACER.ext";
    fs::create_directories(tree / "unrelated" / "deeper");
    fs::create_directories(tree / "skip.MOHIDDEN" / "OpenAnimationReplacer");
    CHECK(!Discovery(tree).valid(tree));
    fs::create_directories(oar / "example");
    fs::create_directories(dar);
    Discovery plan(tree);
    CHECK(plan.valid(tree) && !plan.valid(oar) && plan.expected() == 2);
    dir.dwFileAttributes = FILE_ATTRIBUTE_DIRECTORY;
    auto prefix = tree.native() + L"\\";
    wcscpy_s(dir.cFileName, L"unrelated");
    CHECK(plan.skip(prefix, dir));
    dir.dwFileAttributes |= FILE_ATTRIBUTE_REPARSE_POINT;
    CHECK(!plan.skip(prefix, dir));
    dir.dwFileAttributes = FILE_ATTRIBUTE_DIRECTORY;
    wcscpy_s(dir.cFileName, L"actor");
    CHECK(!plan.skip(prefix, dir));
    wcscpy_s(dir.cFileName, L"example");
    CHECK(!plan.skip(oar.native() + L"\\", dir));
    for (fs::recursive_directory_iterator it(tree), end; it != end; ++it) {
        if (it->path() == oar || it->path() == dar) plan.opened(it->path().native() + L"\\*");
    }
    CHECK(plan.matches());
    plan.opened(dar.native() + L"\\*");
    CHECK(!plan.matches());
    fs::remove(tree / "unrelated" / "deeper");
    CHECK(!plan.valid(tree));
    fs::remove_all(tree);
    std::puts("PASS discovery roots, hidden folders, changes and duplicate detection");
#endif
    std::puts("PASS OAR iterator lifetime, nested paths, timestamps, unicode and reparse points");
}
