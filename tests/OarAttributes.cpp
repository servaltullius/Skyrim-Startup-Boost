#include "../startup/oar/EntryAttributes.h"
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
    std::puts("PASS OAR iterator lifetime, nested paths, timestamps, unicode and reparse points");
}
