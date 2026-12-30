#include <Windows.h>
#include <cstring>
#include <filesystem>
#include <string>
#include <vector>

// What a plugin and the game do with a search. This file is also the plugin of the test, so that its searches
// go through an import table of its own.
struct Row {
    BOOL found;
    DWORD error;
    alignas(8) unsigned char data[sizeof(WIN32_FIND_DATAW)];
};
struct Functions {
    HANDLE (*first)(const wchar_t* path, int kind, Row* row);
    void (*next)(HANDLE search, int kind, Row* row);
    BOOL (*close)(HANDLE search);
    std::size_t (*count)(const wchar_t* folder);  // Through std::filesystem.
};
// Which function begins the search: the one of std::filesystem, of the game, and three with other requests.
enum Kind { plugin, game, standard, folders, large, kinds };

static HANDLE beginSearch(const wchar_t* path, int kind, Row* row) {
    std::memset(row->data, 0x5a, sizeof row->data);
    HANDLE search;
    if (kind == game) {
        char text[1024];
        WideCharToMultiByte(CP_ACP, 0, path, -1, text, sizeof text, nullptr, nullptr);
        SetLastError(12345);
        search = FindFirstFileA(text, reinterpret_cast<WIN32_FIND_DATAA*>(row->data));
    } else {
        SetLastError(12345);
        search = FindFirstFileExW(path, kind == standard ? FindExInfoStandard : FindExInfoBasic, row->data,
                                  kind == folders ? FindExSearchLimitToDirectories : FindExSearchNameMatch, nullptr,
                                  kind == large ? FIND_FIRST_EX_LARGE_FETCH : 0);
    }
    row->error = GetLastError();
    row->found = search != INVALID_HANDLE_VALUE;
    return search;
}
static void nextRow(HANDLE search, int kind, Row* row) {
    std::memset(row->data, 0x5a, sizeof row->data);
    SetLastError(12345);
    row->found = kind == game ? FindNextFileA(search, reinterpret_cast<WIN32_FIND_DATAA*>(row->data))
                              : FindNextFileW(search, reinterpret_cast<WIN32_FIND_DATAW*>(row->data));
    row->error = GetLastError();
}
static BOOL endSearch(HANDLE search) { return FindClose(search); }
static std::size_t countNames(const wchar_t* folder) {
    std::size_t n{};
    for (const auto& entry : std::filesystem::directory_iterator(folder)) n += entry.path().filename() != L"";
    return n;
}
static constexpr Functions own{&beginSearch, &nextRow, &endSearch, &countNames};

#ifdef PLUGIN
extern "C" __declspec(dllexport) const Functions* searchesOf() { return &own; }
extern "C" __declspec(dllexport) bool SKSEPlugin_Load() { return true; }
// A plugin can look for its files before the code that loads it goes on.
extern "C" __declspec(dllexport) std::size_t atOnce{};
BOOL WINAPI DllMain(HINSTANCE, DWORD reason, LPVOID) {
    if (reason == DLL_PROCESS_ATTACH && GetEnvironmentVariableW(L"LIST_AT_ONCE", nullptr, 0)) atOnce = countNames(L"Data");
    return TRUE;
}
#else
#include "../startup/missing/Install.h"
#include "FileChanges.h"
#include <chrono>
#include <cstdio>
#include <cstdlib>
#include <fstream>
#include <memory>
#include <random>
#include <thread>

using namespace startup::suite;
using namespace startup::suite::MissingFiles;
namespace fs = std::filesystem;

// This thread runs out of memory after so many more allocations.
static thread_local int allocations = -1;
void* operator new(std::size_t size) {
    if (allocations >= 0 && allocations-- == 0) throw std::bad_alloc();
    if (const auto at = std::malloc(size ? size : 1)) return at;
    throw std::bad_alloc();
}
void operator delete(void* at) noexcept { std::free(at); }
void operator delete(void* at, std::size_t) noexcept { std::free(at); }

struct Test {
    static inline std::atomic_bool begun{};  // Our own code runs.
    // The thread sleeps after so many rows, each time for so long.
    static inline std::atomic_int naps{};
    static inline std::atomic_bool asleep{};
    static inline DWORD nap{};
    bool made;  // Whether the folders are from here. If not, MO2's virtual folders bring the files into Data.
    fs::path top, base = top / "game", data = base / "Data", extra = top / "overwrite", library;
    HMODULE image{}, exe{};
    const Functions* mod{};     // Its imports are taken over like the ones of a plugin.
    const Functions* skyrim{};  // And these like the ones of the game.

    static void fill(const fs::path& folder, const fs::path& dll) {
        fs::create_directories(folder / "SKSE/Plugins");
        fs::create_directories(folder / L"\xd55c\xae00 \xd3f4\xb354");
        for (int i = 0; i < 300; ++i) std::ofstream(folder / ("Plugin number " + std::to_string(i) + (i % 3 ? ".esp" : "_DISTR.ini"))) << std::string(i, 'x');
        std::ofstream(folder / L"\xc77c\xbc18.esp") << "x";
        std::ofstream(folder / L"\u0141\u00f3d\u017a.ini") << "x";
        std::ofstream(folder / "[section].ini") << "[a]\nb=1\n";
        CreateHardLinkW((folder / "linked.ini").c_str(), (folder / "[section].ini").c_str(), nullptr);
        SetFileAttributesW((folder / "Plugin number 7.esp").c_str(), FILE_ATTRIBUTE_HIDDEN | FILE_ATTRIBUTE_READONLY);
        fs::copy_file(dll, folder / "SKSE/Plugins/Lister.dll");
    }
    // The core leaves the search to Windows if the code page lacks a letter of the game folder. So this name has letters
    // that the code page of this computer knows.
    static std::wstring name() {
        const bool utf8 = GetACP() == CP_UTF8;
        for (const auto name : {L"DataList-\xd55c\xae00-", L"DataList-\xe9t\xe9-"}) {
            BOOL lost{};
            WideCharToMultiByte(CP_ACP, utf8 ? 0 : WC_NO_BEST_FIT_CHARS, name, -1, nullptr, 0, nullptr, utf8 ? nullptr : &lost);
            if (!lost) return name;
        }
        return L"DataList-";
    }
    Test(const wchar_t* dll, const wchar_t* folders)
        : made(!folders), top(folders ? fs::path(folders) : fs::temp_directory_path() / (name() + std::to_wstring(GetCurrentProcessId()))), library(dll) {
        if (made) {
            fill(data, library);
            fs::create_directories(extra);
            fs::copy_file(library, base / "Game.dll");
        }
        fs::current_path(base);
    }
    ~Test() {
        std::error_code e;
        for (const auto dll : {image, exe}) if (dll) FreeLibrary(dll);
        fs::current_path(top.parent_path(), e);
        if (!made) return;
        SetFileAttributesW((data / "Plugin number 7.esp").c_str(), FILE_ATTRIBUTE_NORMAL);
        fs::remove_all(top, e);
    }
    static const Functions* functions(HMODULE dll) { return reinterpret_cast<const Functions*(*)()>(GetProcAddress(dll, "searchesOf"))(); }
    static bool failed(const char* where) {
        std::printf("NOT STARTED %s, error %lu, plugins %zu\n", where, GetLastError(), searches.size());
        return false;
    }
    // As the core does it when SKSE loads it. The plugin comes later.
    bool start(bool audit) {
        begun = true;
        // The plugin is in a mod if MO2 brings the files.
        const auto place = LoadLibraryExW((data / "SKSE/Plugins/Lister.dll").c_str(), nullptr, DONT_RESOLVE_DLL_REFERENCES);
        const auto mods = modsOf(place, extra.wstring());
        FreeLibrary(place);
        std::error_code e;
        if (made ? !mods.empty() : !fs::equivalent(mods, top / "mods", e)) return failed("mods");
        if (!session.prepare(base.wstring() + L"\\", audit) || !session.share({extra.wstring()}, mods)) return failed("share");
        while (naps && !asleep) Sleep(1);
        searches.begin();
        if (!ImageNotice::subscribe(&pluginLoaded)) return failed("notice");
        const auto begin = GetTickCount64();
        image = LoadLibraryW((data / "SKSE/Plugins/Lister.dll").c_str());
        loading = GetTickCount64() - begin;
        if (searches.size() != 1) return failed("plugin");
        exe = LoadLibraryW((base / "Game.dll").c_str());
        if (searches.size() != 1 || !searches.add(exe, true) || searches.size() != 2) return failed("game");
        // Other parts of the core serve these two.
        for (const auto name : {L"CRDW.dll", L"openanimationreplacer.dll"}) {
            fs::copy_file(library, data / "SKSE/Plugins" / name);
            const auto other = LoadLibraryW((data / "SKSE/Plugins" / name).c_str());
            if (!other || searches.size() != 2) return failed("others");
            FreeLibrary(other);
        }
        mod = functions(image);
        skyrim = functions(exe);
        // The thread reads the folder twice, once for each kind of search.
        const bool all = serves();
        lastReads = session.listStats().reads;
        return all;
    }
    const Functions& of(int kind) const { return kind == game ? *skyrim : *mod; }
    // Whether the next search gets the rows, or in an audit is compared with them.
    bool used(int kind) const {
        const auto count = [] {
            const auto s = session.listStats();
            return session.audit ? s.checked : s.used + s.game;
        };
        const auto before = count();
        same(L"Data\\*", kind);
        return count() > before;
    }
    // Waits until both kinds of search get the rows.
    bool serves() const {
        for (const auto until = GetTickCount64() + 30000; GetTickCount64() < until; Sleep(1)) if (used(plugin) && used(game)) return true;
        const auto s = session.listStats();
        std::printf("NOT SERVED reads %llu late %llu different %llu changed \"%ls\" ended \"%ls\"\n", s.reads, s.late, s.different, s.changed.c_str(), s.cause.c_str());
        return false;
    }
    static bool equal(Row a, Row b) {
        const auto mask = [&](Row& row) {
            if (!row.found) return;
            // Both structures begin alike.
            auto& found = reinterpret_cast<WIN32_FIND_DATAA&>(row.data);
            found.ftLastAccessTime = {};
            if (!(found.dwFileAttributes & FILE_ATTRIBUTE_REPARSE_POINT)) found.dwReserved0 = 0;
            found.dwReserved1 = 0;
        };
        mask(a);
        mask(b);
        return a.found == b.found && a.error == b.error && !std::memcmp(a.data, b.data, sizeof a.data);
    }
    // Every byte that the search leaves, the errors, and the order must be the ones of Windows.
    bool same(const std::wstring& path, int kind) const {
        Row a, b;
        const auto mine = of(kind).first(path.c_str(), kind, &a), native = own.first(path.c_str(), kind, &b);
        bool all = equal(a, b);
        while (all && a.found) {
            of(kind).next(mine, kind, &a);
            own.next(native, kind, &b);
            all = equal(a, b);
        }
        if (mine != INVALID_HANDLE_VALUE && !of(kind).close(mine)) all = false;
        if (native != INVALID_HANDLE_VALUE) own.close(native);
        if (!all) std::printf("DIFFERENT %ls kind %d\n", path.c_str(), kind);
        return all;
    }
    bool same() const { return same(L"Data\\*", plugin) && same(L"DATA\\\\*", game) && mod->count(L"Data") == own.count(L"Data"); }
    // After a change the answers are the ones of Windows at once. Soon the rows serve again. They were read again only if
    // there are other names. If a file has another size, time or attribute, only its row changed.
    enum Renews { no, yes, either, row };
    bool after(int renews) const {
        const auto reads = lastReads, renewed = lastRenewed;
        if (!same()) return false;
        const bool all = serves() && same();
        const auto now = session.listStats();
        lastReads = now.reads;
        lastRenewed = now.renewed;
        if (!all || renews == either) return all;
        return (now.reads > reads) == (renews == yes) && (renews == yes || (now.renewed > renewed) == (renews == row));
    }
    // Nobody gets the rows any more.
    bool ended() const { return !session.listStats().cause.empty() && same() && !used(plugin) && !used(game); }
    mutable std::uint64_t lastReads{}, lastRenewed{};
    std::uint64_t loading{};  // Milliseconds.
};

static int spellings(Test& t) {
    if (!t.start(false)) return 1;
    const auto root = t.base.wstring();
    for (const auto& path : {std::wstring(L"Data\\*"), std::wstring(L"Data/*"), std::wstring(L".\\Data\\*"), std::wstring(L"data/\\*"), std::wstring(L"DATA\\\\*"),
                             root + L"\\Data\\*", root + L"/data\\/*"})
        for (const int kind : {plugin, game}) {
            if (!t.same(path, kind)) return 2;
            const auto before = session.listStats();
            t.same(path, kind);
            const auto now = session.listStats();
            if (now.used + now.game != before.used + before.game + 1) {
                std::printf("NOT USED %ls kind %d\n", path.c_str(), kind);
                return 3;
            }
        }
    const auto before = session.listStats();
    std::wstring dots;  // With these, the mask begins after the length that Windows allows for most paths.
    while (dots.size() < 254) dots += L".\\";
    for (const auto& path : {dots + L"Data\\*.ini", dots + L"Data\\*", std::wstring(L".\\Data*"), std::wstring(L"./Data*"), std::wstring(L"Data\\*.*"), std::wstring(L"Data\\*.ini"), std::wstring(L"Data"), std::wstring(L"Data\\"), std::wstring(L"Data*"), std::wstring(L"Data\\SKSE\\*"),
                             std::wstring(L"Data\\?*"), std::wstring(L"Data\\none\\*"), std::wstring(L"none\\*"), std::wstring(L"*"), std::wstring(L""), std::wstring(L"\\Data\\*"),
                             std::wstring(L".*"), std::wstring(L"..\\*"), std::wstring(L"Data\\..\\Data\\*"), L"\\\\?\\" + root + L"\\Data\\*", root + L"\\*", root + L"x\\Data\\*"})
        for (const int kind : {plugin, game}) if (!t.same(path, kind) && !t.same(path, kind)) return 4;
    for (const int kind : {standard, folders, large}) if (!t.same(L"Data\\*", kind)) return 5;
    fs::current_path(t.data);
    if (!t.same(L"*", plugin) || !t.same(L"Data\\*", plugin) || !t.same(L"Data\\*", game)) return 6;
    fs::current_path(t.base);
    const auto now = session.listStats();
    if (now.used + now.game != before.used + before.game) return 7;
    if (now.different || now.reads != t.lastReads || !now.cause.empty()) return 8;
    // Plugins ask for the attributes of every file that such a search finds.
    std::size_t files{};
    for (const auto& entry : fs::directory_iterator("Data")) files += entry.is_regular_file() && entry.file_size() != 1000;
    return t.mod->count(L"Data") >= files ? 0 : 9;
}

static bool isOwn(HMODULE image, const char* name, const char* from = "KERNEL32.dll") {
    ScopedImport call{name, nullptr};
    return call.resolve(image, from);
}
// Whether a DLL has the functions of Windows again.
static bool restored(HMODULE dll, int kind) {
    for (const auto name : {"FindClose", "FindNextFileA", "FindNextFileW", kind == game ? "FindFirstFileA" : "FindFirstFileExW"})
        if (!isOwn(dll, name)) return false;
    return true;
}
// Windows goes on with a search in either kind of text, whatever kind began it.
static int mixed(Test& t, bool audit) {
    if (!t.start(audit)) return 1;
    const auto all = own.count(L"Data") + 2;
    for (const int kind : {plugin, game})
        for (const std::size_t turn : {std::size_t{1}, std::size_t{2}, std::size_t{100}, all, all + 1}) {
            Row a, b;
            const auto mine = t.of(kind).first(L"Data\\*", kind, &a), native = own.first(L"Data\\*", kind, &b);
            if (!Test::equal(a, b)) return 2;
            for (std::size_t i = 1; i < all + 3; ++i) {
                const int now = i < turn || i > turn + 5 ? kind : kind == game ? plugin : game;
                t.of(kind).next(mine, now, &a);
                own.next(native, now, &b);
                if (!Test::equal(a, b)) {
                    std::printf("DIFFERENT kind %d row %zu turn %zu\n", kind, i, turn);
                    return 3;
                }
            }
            if (!t.of(kind).close(mine) || !own.close(native)) return 4;
        }
    const auto s = session.listStats();
    return s.different || !s.cause.empty() || !t.used(plugin) ? 5 : 0;
}
static int handles(Test& t) {
    if (!t.start(false)) return 1;
    // More searches at once than there are places. Each one gets all rows.
    struct Open { HANDLE search; int kind; std::size_t rows; };
    std::vector<Open> open;
    const auto all = own.count(L"Data") + 2;
    Row row;
    for (int i = 0; i < 80; ++i) {
        const int kind = i % 2 ? game : plugin;
        open.push_back({t.of(kind).first(L"Data\\*", kind, &row), kind, 1});
        if (!row.found) return 2;
    }
    for (bool more = true; more;) {
        more = false;
        for (auto& each : open) {
            t.of(each.kind).next(each.search, each.kind, &row);
            each.rows += row.found;
            more |= row.found != FALSE;
            if (!row.found && row.error != ERROR_NO_MORE_FILES) return 3;
        }
    }
    for (const auto& each : open) if (each.rows != all || !t.of(each.kind).close(each.search)) return 4;
    if (!t.used(plugin)) return 5;
    // A handle that is closed is no handle.
    const auto search = t.mod->first(L"Data\\*", plugin, &row);
    if (!t.mod->close(search)) return 6;
    t.mod->next(search, plugin, &row);
    if (row.found || row.error != ERROR_INVALID_HANDLE || t.mod->close(search) || GetLastError() != ERROR_INVALID_HANDLE) return 7;

    // A search that goes on when all of this ends still gets the rest and can be closed.
    const auto last = t.mod->first(L"Data\\*", plugin, &row);
    std::size_t rows = 1;
    if (session.close() || session.idle || restore()) return 8;
    for (;; ++rows) {
        t.mod->next(last, plugin, &row);
        if (!row.found) break;
    }
    if (rows != all || restored(t.image, plugin) || !t.mod->close(last)) return 9;
    if (!restored(t.image, plugin) || !restored(t.exe, game)) return 11;
    const auto used = session.listStats().used;
    if (!t.same() || session.listStats().used != used) return 10;
    return 0;
}

// Every import is back at the end, also of the game, and a DLL that is gone is forgotten.
static int endings(Test& t) {
    if (!t.start(false)) return 1;
    void* slots[2][3];
    int i{};
    for (const auto dll : {t.image, t.exe}) {
        int j{};
        for (const auto name : {"FindClose", i ? "FindNextFileA" : "FindNextFileW", i ? "FindFirstFileA" : "FindFirstFileExW"}) {
            ScopedImport call{name, nullptr};
            if (!call.locate(dll, "KERNEL32.dll") || *call.slot == GetProcAddress(GetModuleHandleW(L"KERNEL32.dll"), name)) return 2;
            slots[i][j++] = call.slot;
        }
        ++i;
    }
    if (searches.add(t.image) || searches.add(t.exe, true) || searches.size() != 2) return 3;  // Not twice.
    t.mod = nullptr;
    FreeLibrary(std::exchange(t.image, nullptr));
    if (searches.size() != 1) return 4;
    if (session.close() || !session.idle || restore()) return 5;
    for (int j = 0; j < 3; ++j)
        if (*static_cast<void**>(slots[1][j]) != GetProcAddress(GetModuleHandleW(L"KERNEL32.dll"), j ? j == 1 ? "FindNextFileA" : "FindFirstFileA" : "FindClose")) return 6;
    // A plugin that comes later keeps its own.
    t.image = LoadLibraryW((t.data / "SKSE/Plugins/Lister.dll").c_str());
    return t.image && searches.size() == 1 ? 0 : 7;
}

static bool reopen(const fs::path& path, DWORD access, auto&& then) {
    const auto file = CreateFileW(path.c_str(), access, 7, nullptr, OPEN_EXISTING, 0, nullptr);
    if (file == INVALID_HANDLE_VALUE) return false;
    const bool done = then(file);
    return CloseHandle(file) && done;
}
static bool append(HANDLE file) {
    DWORD size;
    SetFilePointer(file, 0, nullptr, FILE_END);
    return WriteFile(file, "more", 4, &size, nullptr) != FALSE;
}
struct Change {
    const char* name;
    int renews;  // Whether the rows are read again after it, or one of them is renewed. With MO2 a new file in another folder is not always in the one that is listed.
    bool (*make)(const Test&);
};
static const Change changes[]{
    {"nothing", false, [](const Test&) { return true; }},
    {"read", false, [](const Test& t) { return change(L"alone", t.data / "linked.ini"); }},
    // po3_LockVariations opens its INI files this way and leaves them as they are.
    {"open to write", false, [](const Test& t) { return reopen(t.data / "linked.ini", GENERIC_READ | GENERIC_WRITE, [](HANDLE) { return true; }); }},
    {"open to write by a relative path", false, [](const Test&) { return reopen("Data\\linked.ini", GENERIC_READ | GENERIC_WRITE, [](HANDLE) { return true; }); }},
    {"write", Test::row, [](const Test& t) { return reopen(t.data / "Plugin number 5.esp", GENERIC_WRITE, &append); }},
    {"write by a relative path", Test::row, [](const Test&) { return reopen("data/plugin NUMBER 5.esp", GENERIC_WRITE, &append); }},
    {"write a file in another folder", false, [](const Test& t) { std::ofstream(t.data / "SKSE/Plugins/log.txt") << "x"; return true; }},
    {"write a file of the game folder", Test::row, [](const Test&) { std::ofstream("log.txt") << "x"; return true; }},
    {"write a file with other letters", true, [](const Test& t) { return reopen(t.data / L"\u0141\u00f3d\u017a.ini", GENERIC_WRITE, &append); }},
    {"truncate", Test::row, [](const Test& t) { return change(L"write", t.data / "Plugin number 5.esp"); }},
    {"INI value", Test::row, [](const Test& t) { return WritePrivateProfileStringW(L"a", L"c", L"longer", (t.data / "[section].ini").c_str()) != FALSE; }},
    {"INI value of a new file", true, [](const Test& t) { return WritePrivateProfileStringW(L"a", L"c", L"longer", (t.data / "new.ini").c_str()) != FALSE; }},
    {"attributes", Test::row, [](const Test& t) { return SetFileAttributesW((t.data / "Plugin number 5.esp").c_str(), FILE_ATTRIBUTE_HIDDEN) != FALSE; }},
    {"time", Test::row, [](const Test& t) {
        return reopen(t.data / "Plugin number 5.esp", FILE_WRITE_ATTRIBUTES, [](HANDLE file) { const FILETIME time{1, 20000000}; return SetFileTime(file, nullptr, nullptr, &time) != FALSE; });
    }},
    {"make", true, [](const Test& t) { return change(L"make", t.data / "new.esp"); }},
    {"make a folder", true, [](const Test&) { return fs::create_directory("Data\\new"); }},
    {"make a folder for a moment", true, [](const Test&) { return fs::create_directory("Data\\new") && fs::remove("Data\\new"); }},
    {"make a folder that is there", false, [](const Test&) { return !fs::create_directory(L"Data\\\xd55c\xae00 \xd3f4\xb354"); }},
    {"make in another folder", Test::either, [](const Test&) { return fs::create_directory("Data\\SKSE\\new"); }},
    {"copy", true, [](const Test& t) { return CopyFileW((t.data / "linked.ini").c_str(), (t.data / "copy.ini").c_str(), TRUE) != FALSE; }},
    {"link", true, [](const Test& t) { return CreateHardLinkW((t.data / "copy.ini").c_str(), (t.data / "linked.ini").c_str(), nullptr) != FALSE; }},
    {"move over", true, [](const Test& t) { return change(L"over", t.data / "linked.ini"); }},
    {"replace", true, [](const Test& t) { return change(L"replace", t.data / "linked.ini"); }},
    {"rename", true, [](const Test& t) { return change(L"rename", t.data / "linked.ini"); }},
    {"delete", true, [](const Test& t) { return change(L"delete", t.data / "linked.ini"); }},
    {"delete when closed", true, [](const Test& t) {
        const auto file = CreateFileW((t.data / "linked.ini").c_str(), DELETE, 7, nullptr, OPEN_EXISTING, FILE_FLAG_DELETE_ON_CLOSE, nullptr);
        return file != INVALID_HANDLE_VALUE && CloseHandle(file);
    }},
    {"delete elsewhere", false, [](const Test& t) { std::ofstream(t.top / "other.txt") << "x"; return change(L"delete", t.top / "other.txt"); }},
    {"delete a file with a name of this folder", false, [](const Test& t) { std::ofstream(t.top / "linked.ini") << "x"; return change(L"delete", t.top / "linked.ini"); }},
    {"other program makes", true, [](const Test& t) { return elsewhere(L"make", t.data / "new.esp"); }},
    {"other program deletes", true, [](const Test& t) { return elsewhere(L"delete", t.data / "linked.ini"); }},
    {"other program renames", true, [](const Test& t) { return elsewhere(L"rename", t.data / "linked.ini"); }},
    {"other program reads", false, [](const Test& t) { return elsewhere(L"alone", t.data / "linked.ini"); }},
    {"other program writes", Test::row, [](const Test& t) { return elsewhere(L"write", t.data / "Plugin number 5.esp"); }},
    {"other program hides", Test::row, [](const Test& t) { return elsewhere(L"hide", t.data / "Plugin number 5.esp"); }},
    {"other program writes in another folder", false, [](const Test& t) { return elsewhere(L"make", t.data / "SKSE/Plugins/log.txt"); }},
    {"other program makes for MO2", true, [](const Test& t) { return elsewhere(L"make", t.extra / "new.esp"); }},
};
static int changed(Test& t, int which) {
    const auto& change = changes[which];
    if (!t.start(false)) return 1;
    if (!change.make(t)) return 2;
    if (!t.after(change.renews)) return 3;
    return session.listStats().different ? 4 : 0;
}
static int deeper(Test& t) {
    fs::create_directory(t.extra / "SKSE");
    if (!t.start(false) || !elsewhere(L"make", t.extra / "SKSE" / "new.json")) return 1;
    return t.after(Test::either) ? 0 : 2;
}
// A file that stays open can change at any later moment, also one that is new.
static int later(Test& t) {
    if (!t.start(false)) return 1;
    const auto file = CreateFileW((t.data / "Plugin number 5.esp").c_str(), GENERIC_WRITE, 7, nullptr, OPEN_EXISTING, 0, nullptr);
    if (!t.after(Test::no) || !append(file) || !t.same() || !CloseHandle(file) || !t.after(Test::either)) return 2;
    const auto made = CreateFileW((t.data / "Plugin number 5.log").c_str(), GENERIC_WRITE, 7, nullptr, CREATE_NEW, 0, nullptr);
    if (!t.after(true) || !append(made) || !t.same() || !CloseHandle(made) || !t.after(Test::either)) return 3;
    // This one goes away when it is closed.
    const auto last = CreateFileW((t.data / "Plugin number 5.tmp").c_str(), GENERIC_WRITE | DELETE, 7, nullptr, CREATE_NEW, FILE_FLAG_DELETE_ON_CLOSE, nullptr);
    if (!t.after(true) || !CloseHandle(last) || !t.after(true)) return 4;
    // This one gets another name while it is open.
    const auto moved = CreateFileW((t.data / "Plugin number 8.esp").c_str(), GENERIC_WRITE, 7, nullptr, OPEN_EXISTING, 0, nullptr);
    if (!change(L"rename", t.data / "Plugin number 8.esp") || !t.after(true) || !append(moved) || !t.same() || !CloseHandle(moved) || !t.after(Test::either)) return 5;
    const auto reads = t.lastReads;
    // This one is written again and again. The folder is not read again for that.
    const auto log = CreateFileW((t.data / "Plugin number 5.esp").c_str(), GENERIC_WRITE, 7, nullptr, OPEN_EXISTING, 0, nullptr);
    for (int i = 0; i < 40; ++i) if (!append(log) || !t.same()) return 6;
    if (!CloseHandle(log) || !t.after(Test::either) || session.listStats().reads != reads) return 7;
    return 0;
}
// So can a file that a plugin opened before the core came.
static int earlier(Test& t) {
    const auto file = CreateFileW((t.data / "Plugin number 5.esp").c_str(), GENERIC_WRITE, 7, nullptr, OPEN_EXISTING, 0, nullptr);
    if (!t.start(false) || !append(file) || !t.same()) return 1;
    return CloseHandle(file) && t.after(Test::either) ? 0 : 2;
}
// Two threads search after two files changed. The first one stops after it has renewed the first row. The other one must
// not get the second row as it was.
struct Pause {
    static inline DWORD first{}, second{};
    static inline std::atomic_int asked[2]{};
    static inline HANDLE both{}, renewed{}, done{};
    static BOOL WINAPI attributes(LPCWSTR path, GET_FILEEX_INFO_LEVELS level, LPVOID out) {
        static const auto native = reinterpret_cast<decltype(&attributes)>(GetProcAddress(GetModuleHandleW(L"KERNEL32.dll"), "GetFileAttributesExW"));
        const auto me = GetCurrentThreadId();
        if (me == first) {
            const int turn = asked[0]++;
            if (turn == 0) WaitForSingleObject(both, 5000);
            if (turn == 1) SignalObjectAndWait(renewed, done, 5000, FALSE);
        } else if (me == second && asked[1]++ == 0) SignalObjectAndWait(both, renewed, 5000, FALSE);
        return native(path, level, out);
    }
};
static int partly(Test& t) {
    if (!t.start(false)) return 1;
    ScopedImport call{"GetFileAttributesExW", reinterpret_cast<void*>(&Pause::attributes)};
    if (!call.resolve(GetModuleHandleW(nullptr), "KERNEL32.dll") || !call.change(true)) return 10;
    int met{};
    for (int round = 0; round < 10 && met < 3; ++round) {
        if (!t.serves()) return 2;
        for (auto* event : {&Pause::both, &Pause::renewed, &Pause::done}) *event = CreateEventW(nullptr, FALSE, FALSE, nullptr);
        Pause::asked[0] = Pause::asked[1] = 0;
        for (const auto name : {"Plugin number 5.esp", "Plugin number 8.esp"}) if (!reopen(t.data / name, GENERIC_WRITE, &append)) return 3;
        bool good[2]{};
        std::atomic_bool go{};
        std::thread one([&] { while (!go) {} good[0] = t.same(L"Data\\*", plugin); });
        std::thread two([&] { while (!go) {} good[1] = t.same(L"Data\\*", plugin); SetEvent(Pause::done); });
        Pause::first = GetThreadId(one.native_handle());
        Pause::second = GetThreadId(two.native_handle());
        go = true;
        one.join();
        two.join();
        Pause::first = Pause::second = 0;
        if (!good[0] || !good[1]) return 4;
        met += Pause::asked[0] > 1 && Pause::asked[1] > 0;
        for (const auto event : {Pause::both, Pause::renewed, Pause::done}) CloseHandle(event);
    }
    return met && call.change(false) ? 0 : 5;
}
// Another folder gets the name Data.
static int exchanged(Test& t) {
    if (!t.made) return 0;  // MO2 does not let a program move the folder that it fills.
    fs::create_directory("Other");
    std::ofstream("Other/Only here.esp") << "x";
    if (!t.start(false)) return 1;
    std::error_code e;
    fs::rename("Data", "Before", e);
    if (!e) fs::rename("Other", "Data", e);
    if (e) return std::printf("RENAME %d\n", e.value()), 2;
    const bool all = t.after(true) && t.mod->count(L"Data") == 1;
    fs::rename("Data", "Other");
    fs::rename("Before", "Data");
    return all && t.after(Test::either) && t.mod->count(L"Data") > 300 ? 0 : 3;
}
// A folder that changes all the time is not read again and again.
static int restless(Test& t) {
    if (!t.start(false)) return 1;
    int served{};
    for (int i = 0; i < 40; ++i) {
        std::ofstream(t.data / ("New " + std::to_string(i) + ".txt")) << "x";
        if (!t.same()) return 2;
        for (int j = 0; j < 100 && session.listStats().cause.empty() && !t.used(plugin); ++j) Sleep(1);
        served += t.used(plugin);
    }
    return t.ended() && served > 5 && served < 40 ? 0 : 3;
}

// Windows does not report what another program does with the content of a file. The comparisons notice it.
static BOOL WINAPI deaf(HANDLE folder, LPVOID rows, DWORD size, BOOL below, DWORD, LPDWORD got, LPOVERLAPPED io, LPOVERLAPPED_COMPLETION_ROUTINE then) {
    return ReadDirectoryChangesExW(folder, rows, size, below, Changes::names, got, io, then, ReadDirectoryNotifyInformation);
}
static int unnoticed(Test& t, bool audit) {
    ScopedImport reports{"ReadDirectoryChangesW", reinterpret_cast<void*>(&deaf)};
    if (!reports.resolve(GetModuleHandleW(nullptr), "KERNEL32.dll") || !reports.change(true)) return 10;
    if (!audit) {
        if (!t.start(false) || !elsewhere(L"write", t.data / "Plugin number 5.esp")) return 1;
        // One answer in eight makes the thread compare the rows.
        for (int i = 0; i < 9; ++i) t.mod->count(L"Data");
        for (int i = 0; i < 3000 && session.listStats().cause.empty(); ++i) Sleep(1);
        const auto s = session.listStats();
        return s.different == 1 && t.ended() ? 0 : 2;
    }
    if (!t.start(true)) return 3;
    auto s = session.listStats();
    for (const int kind : {plugin, game}) if (!t.same(L"Data\\*", kind)) return 4;
    auto now = session.listStats();
    if (now.used || now.game || now.different || now.checked != s.checked + 2 || !now.cause.empty()) return 5;
    for (const int kind : {plugin, game})
        if (!t.same(L".\\Data*", kind) || !t.same(L"./Data*", kind) || !t.same(L".\\Data\\*", kind) || !t.same(L"none\\*", kind)) return 9;
    if (!elsewhere(L"write", t.data / "Plugin number 5.esp") || !t.same(L"Data\\*", plugin)) return 6;
    now = session.listStats();
    if (now.different != 1 || now.cause.empty() || !t.same()) return 7;
    return !session.close() && session.idle && !restore() ? 0 : 8;
}

// The USVFS of MO2 can make a thread sleep in a search for 0.8 seconds.
static BOOL WINAPI sleepy(HANDLE search, WIN32_FIND_DATAW* out) {
    // The import of this program leads here. The first call comes from the main thread.
    static const auto next = reinterpret_cast<decltype(&sleepy)>(GetProcAddress(GetModuleHandleW(L"KERNEL32.dll"), "FindNextFileW"));
    static const auto main = GetCurrentThreadId();
    if (GetCurrentThreadId() != main && Test::naps > 0) {
        --Test::naps;
        Test::asleep = true;
        Sleep(Test::nap);
    }
    return next(search, out);
}
// While SKSE loads the plugins, one of them lists the folder at once.
static int early(Test& t, int naps, DWORD nap) {
    SetEnvironmentVariableW(L"LIST_AT_ONCE", L"1");
    ScopedImport next{"FindNextFileW", reinterpret_cast<void*>(&sleepy)};
    if (naps) {
        WIN32_FIND_DATAW none;
        sleepy(INVALID_HANDLE_VALUE, &none);
        Test::nap = nap;
        Test::naps = naps;
        if (!next.resolve(GetModuleHandleW(nullptr), "KERNEL32.dll") || !next.change(true)) return 5;
    }
    if (!t.start(false)) return 1;
    const auto atOnce = reinterpret_cast<std::size_t*>(GetProcAddress(t.image, "atOnce"));
    if (*atOnce != own.count(L"Data")) return 2;
    std::printf("loading %llu ms\n", t.loading);
    if (t.loading > (naps > 1 ? 2000 : t.made ? 400 : 1500)) return 3;  // It must not wait for a thread that waits for it or hangs.
    if (naps > 1 && t.loading < 300) return 6;  // But it waits for one that is slow.
    return t.after(false) ? 0 : 4;
}

// Whatever fails after the first function is replaced, in the end all are the ones of Windows again.
static std::uintptr_t noThread(void*, unsigned, unsigned(__stdcall*)(void*), void*, unsigned, unsigned*) { return 0; }
static HANDLE WINAPI noThreadOfWindows(LPSECURITY_ATTRIBUTES, SIZE_T, LPTHREAD_START_ROUTINE, LPVOID, DWORD, LPDWORD) { return nullptr; }
static int failures(Test& t) {
    if (!t.start(false)) return 1;
    const auto self = GetModuleHandleW(nullptr), base = GetModuleHandleW(L"KERNELBASE.dll");
    const auto back = [&] {
        return isOwn(base, "NtCreateFile", "ntdll.dll") && isOwn(base, "NtSetInformationFile", "ntdll.dll") && isOwn(self, "GetFileAttributesExA") &&
               isOwn(self, "CreateFileA") && isOwn(t.image, "GetFileAttributesExW") && restored(t.image, plugin) && restored(t.exe, game);
    };
    const auto attempt = [&](int memory) {
        const std::vector others{t.extra.wstring()};
        const char* failed{"exception"};
        allocations = memory;
        try { failed = begin(self, others); }
        catch (...) {}
        allocations = -1;
        if (failed && session.close()) return "opened";
        return failed;
    };
    ScopedImport threads[]{{"_beginthreadex", reinterpret_cast<void*>(&noThread)}, {"CreateThread", reinterpret_cast<void*>(&noThreadOfWindows)}};
    const bool either = threads[0].resolve(self, "api-ms-win-crt-runtime-l1-1-0.dll") ? threads[0].change(true) : threads[1].resolve(self, "KERNEL32.dll") && threads[1].change(true);
    if (!either) return 2;
    if (const auto failed = attempt(-1); !failed || std::strcmp(failed, "memory") || !back()) return std::printf("NO THREAD %s\n", failed ? failed : ""), 3;
    for (auto& call : threads) if (call.attached) call.change(false);
    int at = 0;
    for (;; ++at) {
        const auto failed = attempt(at);
        if (!failed) break;
        if (at > 1000 || std::strcmp(failed, "memory") || !back()) return std::printf("ALLOCATION %d %s\n", at, failed), 4;
    }
    if (at < 5 || isOwn(base, "NtCreateFile", "ntdll.dll") || isOwn(t.image, "GetFileAttributesExW")) return 5;
    return session.close() && !restore() && back() ? 0 : 6;
}
// Windows calls the core in the middle of each load and unload of a DLL. Here threads load and free plugins, which search at
// once and later, while the folder is read again and while all of this ends.
static int loads(Test& t) {
    constexpr int plugins = 6;
    const auto copy = [&](int i) { return t.data / "SKSE/Plugins" / ("Load " + std::to_string(i) + ".dll"); };
    for (int i = 0; i < plugins; ++i) fs::copy_file(t.library, copy(i));
    if (!t.start(false)) return 1;
    SetEnvironmentVariableW(L"LIST_AT_ONCE", L"1");
    const auto all = own.count(L"Data");
    std::atomic_int wrong{}, turns{};
    std::atomic_bool stop{};
    std::vector<std::thread> pool;
    for (int i = 0; i < plugins; ++i) pool.emplace_back([&, i] {
        while (!stop) {
            const auto dll = LoadLibraryW(copy(i).c_str());
            if (!dll || *reinterpret_cast<std::size_t*>(GetProcAddress(dll, "atOnce")) < all || Test::functions(dll)->count(L"Data") < all) ++wrong;
            if (dll) FreeLibrary(dll);
            ++turns;
        }
    });
    pool.emplace_back([&] { while (!stop) if (t.skyrim->count(L"Data") < all) ++wrong; });
    const auto go = [&](int more) { for (const auto until = turns + more; turns < until;) Sleep(1); };
    for (int i = 0; i < 5; ++i) {
        std::ofstream(t.data / ("While loading " + std::to_string(i) + ".ini")) << "x";
        go(60);
    }
    session.close();
    const auto kept = restore();
    go(60);
    stop = true;
    for (auto& thread : pool) thread.join();
    std::printf("loads %d, idle %d\n", turns.load(), session.idle);
    return kept || wrong || searches.size() != 2 || !restored(t.image, plugin) || !restored(t.exe, game);
}
// Several threads list the folder when all of this ends.
static int threads(Test& t) {
    if (!t.start(false)) return 1;
    const auto all = own.count(L"Data");
    std::atomic_int wrong{}, lists{};
    std::atomic_bool stop{};
    std::vector<std::thread> pool;
    for (int i = 0; i < 6; ++i) pool.emplace_back([&, i] {
        while (!stop) {
            Row row;
            const int kind = i % 2 ? game : plugin;
            const auto search = t.of(kind).first(L"Data\\*", kind, &row);
            std::size_t rows{};
            for (; row.found; ++rows) t.of(kind).next(search, kind, &row);
            if (rows != all + 2 || !t.of(kind).close(search)) ++wrong;
            ++lists;
        }
    });
    Sleep(200);
    session.close();
    const auto kept = restore();
    const auto until = lists + 50;
    while (lists < until) Sleep(1);
    stop = true;
    for (auto& thread : pool) thread.join();
    std::printf("threads %d lists, idle %d\n", lists.load(), session.idle);
    return kept || wrong;
}

// MO2 shows what another program did in its folders a moment after Windows reports it. Rows from between the two
// must not serve.
static int busy(Test& t) {
    if (!t.start(false)) return 1;
    for (int i = 10; i < 25; ++i) {
        if (i % 3 == 0) continue;
        std::atomic_bool done{};
        std::thread lists([&] { while (!done) t.mod->count(L"Data"); });
        const bool renamed = elsewhere(L"rename", t.data / ("Plugin number " + std::to_string(i) + ".esp"));
        done = true;
        lists.join();
        if (!renamed) return 2;
        if (!t.after(true)) return 3;
    }
    return session.listStats().different ? 4 : 0;
}
// The rows are true only because Windows reports every change of a row before a listing shows it. This does random
// things to ten files, some through handles that stay open and some in another process, and looks at each step.
static int reported(Test& t) {
    Test::begun = true;
    std::mutex lock;
    std::vector<std::wstring> told;
    std::atomic_bool lost{};
    std::vector<std::wstring> folders{t.extra.wstring(), t.base.wstring()};
    if (!t.made) folders.push_back((t.top / "mods").wstring());
    Changes reports;
    if (!reports.start(folders, Changes::listings, [&](std::size_t place, DWORD, std::wstring_view path) {
            if (place) path.remove_prefix(path.find(L'\\') + 1);
            std::lock_guard guard(lock);
            told.emplace_back(path);
        }, [&] { lost = true; })) return 1;
    const std::atomic_bool stopping{};
    std::atomic_size_t seen{};
    const auto list = [&] {
        auto rows = std::make_unique<Rows<PluginSearch>>();
        rows->read(t.data.wstring() + L"\\*", stopping, seen);
        return rows;
    };
    const auto find = [](const Rows<PluginSearch>& rows, std::wstring_view name) {
        std::size_t i = 0;
        while (i < rows.size() && rows.name(i) != name) ++i;
        return i;
    };
    std::mt19937 random(7);
    std::vector<HANDLE> open;
    const auto access = GENERIC_READ | GENERIC_WRITE | DELETE;
    int changed{};
    auto before = list();
    for (int round = 0; round < (t.made ? 3000 : 150); ++round) {
        const auto name = [&] { return (t.data / ("Plugin number 1" + std::to_string(10 + random() % 10) + ".esp")).wstring(); };
        const auto a = name(), b = name();
        const auto file = open.empty() ? nullptr : open[random() % open.size()];
        const int act = random() % 19;
        if (act == 0 && open.size() < 6) {
            if (const auto h = CreateFileW(a.c_str(), access, 7, nullptr, OPEN_ALWAYS, 0, nullptr); h != INVALID_HANDLE_VALUE) open.push_back(h);
        } else if (act == 1 && file) append(file);
        else if (act == 2 && file) FlushFileBuffers(file);
        else if (act == 3 && file) {
            SetFilePointer(file, random() % 5000, nullptr, FILE_BEGIN);
            SetEndOfFile(file);
        } else if (act == 4 && file) {
            const FILETIME time{random(), 20000000 + random() % 1000000};
            SetFileTime(file, random() % 2 ? &time : nullptr, nullptr, &time);
        } else if (act == 5 && file) {
            FILE_BASIC_INFO basic{};
            basic.FileAttributes = random() % 2 ? FILE_ATTRIBUTE_HIDDEN : FILE_ATTRIBUTE_NORMAL;
            SetFileInformationByHandle(file, FileBasicInfo, &basic, sizeof basic);
        } else if (act == 6 && file) {
            CloseHandle(file);
            std::erase(open, file);
        } else if (act == 7) SetFileAttributesW(a.c_str(), random() % 2 ? FILE_ATTRIBUTE_HIDDEN : FILE_ATTRIBUTE_ARCHIVE);
        else if (act == 8) MoveFileExW(a.c_str(), b.c_str(), 0);
        else if (act == 9 && a != b) MoveFileExW(a.c_str(), b.c_str(), MOVEFILE_REPLACE_EXISTING);  // The USVFS loses a file that moves over itself.
        else if (act == 10) DeleteFileW(a.c_str());
        else if (act == 11) CloseHandle(CreateFileW(a.c_str(), DELETE, 7, nullptr, OPEN_EXISTING, FILE_FLAG_DELETE_ON_CLOSE, nullptr));
        else if (act == 12) std::ofstream(a, std::ios::app) << "x";
        else if (act == 13) CopyFileW(a.c_str(), b.c_str(), FALSE);
        else if (act == 14) WritePrivateProfileStringW(L"a", L"c", std::to_wstring(random()).c_str(), a.c_str());
        else if (act == 15) change(L"alone", a);
        else if (act == 16) std::ofstream(t.data / "SKSE" / std::to_string(random() % 5)) << "x";
        else if (act == 17) {
            const auto h = CreateFileW(a.c_str(), GENERIC_READ | GENERIC_WRITE, 7, nullptr, OPEN_EXISTING, 0, nullptr);
            const auto mapping = h == INVALID_HANDLE_VALUE ? nullptr : CreateFileMappingW(h, nullptr, PAGE_READWRITE, 0, 100, nullptr);
            CloseHandle(h);
            if (const auto view = mapping ? static_cast<char*>(MapViewOfFile(mapping, FILE_MAP_WRITE, 0, 0, 0)) : nullptr) {
                ++view[3];
                UnmapViewOfFile(view);
            }
            if (mapping) CloseHandle(mapping);
        } else if (act == 18) elsewhere(std::vector{L"make", L"write", L"hide", L"delete"}[random() % 4], a);
        auto now = list();
        reports.update();
        std::lock_guard guard(lock);
        const auto knows = [&](std::wstring_view what) { return std::ranges::any_of(told, [=](const auto& each) { return each == what; }); };
        const auto check = [&](const Rows<PluginSearch>& these, const Rows<PluginSearch>& others) {
            WIN32_FIND_DATAW row;
            for (std::size_t i = 0; i < these.size(); ++i) {
                these.copy(i, &row);
                if (these.name(i).starts_with(L'.') || others.same(find(others, these.name(i)), row)) continue;
                ++changed;
                if (knows(these.name(i))) continue;
                std::printf("NOT REPORTED %ls round %d act %d\n", row.cFileName, round, act);
                return false;
            }
            return true;
        };
        if (!check(*before, *now) || !check(*now, *before)) return 2;
        before = std::move(now);
        told.clear();
    }
    for (const auto file : open) CloseHandle(file);
    std::printf("reported %d changed rows\n", changed);
    return lost || changed < 50 ? 3 : 0;
}
static int cost(Test& t) {
    for (int i = 0; i < 7000; ++i) std::ofstream(t.data / ("Archive " + std::to_string(i) + ".bsa")) << "x";
    if (!t.start(false)) return 1;
    const auto time = [](const Functions& by) {
        const auto begin = std::chrono::steady_clock::now();
        for (int i = 0; i < 20; ++i) by.count(L"Data");
        return std::chrono::duration<double, std::milli>(std::chrono::steady_clock::now() - begin).count() / 20;
    };
    const auto native = time(own), mine = time(*t.mod);
    const auto s = session.listStats();
    std::printf("PASS list of Data: %zu changes, two kinds of search, six threads, %llu names in %.2f ms instead of %.2f ms %s MO2\n",
                std::size(changes), s.names, mine, native, GetModuleHandleW(L"usvfs_x64.dll") ? "with" : "without");
    return s.different || !s.cause.empty();
}

int wmain(int count, wchar_t** arguments) {
    if (count == 4 && arguments[1] == std::wstring_view(L"change")) return !change(arguments[2], arguments[3]);
    // The files of a mod, for a test in the virtual folders of MO2: "fill", the folder, the plugin.
    if (count == 4 && arguments[1] == std::wstring_view(L"fill")) return Test::fill(arguments[2], arguments[3]), 0;
    constexpr int others = 22;
    if (count == 3 || count == 4) {
        const int which = std::stoi(arguments[1]);
        // A test that hangs fails instead. The USVFS of MO2 2.5.2 can hang before our code runs.
        std::thread([] {
            for (int i = 0; i < 240 && (i < 20 || Test::begun); ++i) Sleep(1000);
            TerminateProcess(GetCurrentProcess(), Test::begun ? 99 : 98);
        }).detach();
        Test t(arguments[2], count == 4 ? arguments[3] : nullptr);
        switch (which) {
        case 0: return spellings(t);
        case 1: return handles(t);
        case 2: return endings(t);
        case 3: return later(t);
        case 4: return unnoticed(t, false);
        case 5: return unnoticed(t, true);
        case 6: return early(t, 0, 0);
        case 7: return threads(t);
        case 8: return deeper(t);
        case 9: return restless(t);
        case 10: return busy(t);
        case 11: return earlier(t);
        case 12: return reported(t);
        case 13: return early(t, 1, 3000);
        case 14: return early(t, 40, 15);
        case 15: return mixed(t, false);
        case 16: return mixed(t, true);
        case 17: return partly(t);
        case 18: return exchanged(t);
        case 19: return failures(t);
        case 20: return loads(t);
        case 21: return cost(t);
        }
        return changed(t, which - others);
    }
    if (count != 2) return 1;
    const auto dll = fs::absolute(arguments[1]).wstring();
    wchar_t program[1024];
    GetModuleFileNameW(nullptr, program, 1024);
    // Each case has its own process and folder. The last one of the others measures and runs alone.
    std::atomic_int next{}, failed{};
    const auto one = [&](int i) {
        const auto code = _wspawnl(_P_WAIT, program, L"test", std::to_wstring(i).c_str(), (L'"' + dll + L'"').c_str(), nullptr);
        if (code) std::printf("FAILED case %d (%s): %lld\n", i, i < others ? "" : changes[i - others].name, static_cast<long long>(code));
        failed += code != 0;
    };
    constexpr int measured = others - 1;
    {
        std::vector<std::jthread> pool;
        for (int i = 0; i < 4; ++i) pool.emplace_back([&] {
            for (int k; (k = next++) < others + static_cast<int>(std::size(changes));) if (k != measured) one(k);
        });
    }
    one(measured);
    return failed;
}
#endif
