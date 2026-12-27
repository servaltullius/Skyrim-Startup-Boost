#include "../startup/missing/Install.h"
#include <TlHelp32.h>
#include <optional>
#include <chrono>
#include <cstdio>
#include <filesystem>
#include <fstream>
#include <process.h>
#include <random>
#include <thread>
#include <vector>

using namespace startup::suite;
using namespace startup::suite::MissingFiles;
namespace fs = std::filesystem;

struct Answer {
    BOOL found{};
    DWORD error{};
    WIN32_FILE_ATTRIBUTE_DATA data{};
    // The time of the last access is the only part that NTFS itself does not keep up to date.
    bool operator==(const Answer& o) const {
        auto a = data, b = o.data;
        a.ftLastAccessTime = b.ftLastAccessTime = {};
        return found == o.found && error == o.error && !std::memcmp(&a, &b, sizeof a);
    }
};
static bool sameFolder(const wchar_t* a, const wchar_t* b) {
    BY_HANDLE_FILE_INFORMATION rows[2]{};
    int i{};
    for (const auto path : {a, b}) {
        const auto h = CreateFileW(path, 0, 7, nullptr, OPEN_EXISTING, FILE_FLAG_BACKUP_SEMANTICS, nullptr);
        if (h == INVALID_HANDLE_VALUE) return false;
        const bool known = GetFileInformationByHandle(h, &rows[i++]);
        CloseHandle(h);
        if (!known) return false;
    }
    return rows[0].dwVolumeSerialNumber == rows[1].dwVolumeSerialNumber && rows[0].nFileIndexHigh == rows[1].nFileIndexHigh && rows[0].nFileIndexLow == rows[1].nFileIndexLow;
}
// Changes a file or folder: make, write, move over, replace, rename, delete, or open without sharing.
static bool change(std::wstring_view how, const fs::path& path) {
    const auto name = path.wstring(), other = name + L".other";
    const auto opens = [&](DWORD access, DWORD share, DWORD disposition, const std::wstring& at) {
        const auto h = CreateFileW(at.c_str(), access, share, nullptr, disposition, 0, nullptr);
        DWORD size;
        const bool done = h != INVALID_HANDLE_VALUE && (access != GENERIC_WRITE || WriteFile(h, "new", 3, &size, nullptr));
        if (h != INVALID_HANDLE_VALUE) CloseHandle(h);
        return done;
    };
    if (how == L"make") return opens(GENERIC_WRITE, 0, CREATE_NEW, name);
    if (how == L"write") return opens(GENERIC_WRITE, 0, TRUNCATE_EXISTING, name);
    if (how == L"alone") return opens(GENERIC_READ, 0, OPEN_EXISTING, name);
    if (how == L"over") return opens(GENERIC_WRITE, 0, CREATE_NEW, other) && MoveFileExW(other.c_str(), name.c_str(), MOVEFILE_REPLACE_EXISTING);
    if (how == L"replace") return opens(GENERIC_WRITE, 0, CREATE_NEW, other) && ReplaceFileW(name.c_str(), other.c_str(), nullptr, 0, nullptr, nullptr);
    if (how == L"rename") return MoveFileExW(name.c_str(), other.c_str(), 0);
    if (how == L"delete") return DeleteFileW(name.c_str()) || RemoveDirectoryW(name.c_str());
    return false;
}
// The same in another process.
static bool elsewhere(std::wstring_view how, const fs::path& path) {
    wchar_t program[1024];
    return GetModuleFileNameW(nullptr, program, 1024) && !_wspawnl(_P_WAIT, program, L"MissingFiles", L"change", how.data(), (L'"' + path.wstring() + L'"').c_str(), nullptr);
}
// Another process that makes one new file each time it is told to, and says so at once.
struct Maker {
    struct Word { std::atomic_int asked, made; };
    static constexpr auto end = -1;
    HANDLE memory{}, process{};
    Word* word{};
    // The other process. The names are the numbers from 1 on.
    static int work(const wchar_t* number, const fs::path& folder) {
        const auto memory = reinterpret_cast<HANDLE>(static_cast<std::uintptr_t>(std::stoull(number)));
        const auto word = static_cast<Word*>(MapViewOfFile(memory, FILE_MAP_ALL_ACCESS, 0, 0, 0));
        if (!word) return 1;
        for (int i = 1;; ++i) {
            while (word->asked < i) if (word->asked == end) return 0;
            if (!change(L"make", folder / (std::to_wstring(i) + L".json"))) return 1;
            word->made = i;
        }
    }
    explicit Maker(const fs::path& folder) {
        SECURITY_ATTRIBUTES inherited{sizeof inherited, nullptr, TRUE};
        memory = CreateFileMappingW(INVALID_HANDLE_VALUE, &inherited, PAGE_READWRITE, 0, sizeof(Word), nullptr);
        word = static_cast<Word*>(MapViewOfFile(memory, FILE_MAP_ALL_ACCESS, 0, 0, 0));
        wchar_t program[1024];
        GetModuleFileNameW(nullptr, program, 1024);
        auto line = L"MissingFiles maker " + std::to_wstring(reinterpret_cast<std::uintptr_t>(memory)) + L" \"" + folder.wstring() + L"\"";
        STARTUPINFOW start{sizeof start};
        PROCESS_INFORMATION made{};
        if (!CreateProcessW(program, line.data(), nullptr, nullptr, TRUE, 0, nullptr, nullptr, &start, &made)) return;
        CloseHandle(made.hThread);
        process = made.hProcess;
    }
    bool make(int i) {
        word->asked = i;
        while (word->made < i) if (WaitForSingleObject(process, 0) == WAIT_OBJECT_0) return false;
        return true;
    }
    ~Maker() {
        word->asked = end;
        WaitForSingleObject(process, 5000);
        CloseHandle(process);
        UnmapViewOfFile(word);
        CloseHandle(memory);
    }
};
// Stops the other threads of this process, so that no report of a change arrives. They must be idle.
struct Alone {
    std::vector<HANDLE> threads;
    Alone() {
        Sleep(20);
        const auto all = CreateToolhelp32Snapshot(TH32CS_SNAPTHREAD, 0);
        THREADENTRY32 row{sizeof row};
        for (BOOL more = Thread32First(all, &row); more; more = Thread32Next(all, &row))
            if (row.th32OwnerProcessID == GetCurrentProcessId() && row.th32ThreadID != GetCurrentThreadId())
                if (const auto thread = OpenThread(THREAD_SUSPEND_RESUME, FALSE, row.th32ThreadID)) threads.push_back(thread);
        CloseHandle(all);
        for (const auto thread : threads) SuspendThread(thread);
    }
    ~Alone() {
        for (const auto thread : threads) {
            ResumeThread(thread);
            CloseHandle(thread);
        }
    }
};
// Read the import again for every call, as the game does.
__declspec(noinline) static BOOL WINAPI gameQuery(LPCSTR path, GET_FILEEX_INFO_LEVELS level, LPVOID out) {
    return GetFileAttributesExA(path, level, out);
}
__declspec(noinline) static HANDLE WINAPI gameOpen(LPCSTR path, DWORD access, DWORD share, LPSECURITY_ATTRIBUTES security,
                                                   DWORD disposition, DWORD flags, HANDLE model) {
    return CreateFileA(path, access, share, security, disposition, flags, model);
}
__declspec(noinline) static BOOL WINAPI pluginQuery(LPCWSTR path, GET_FILEEX_INFO_LEVELS level, LPVOID out) {
    return GetFileAttributesExW(path, level, out);
}
struct Calls {
    decltype(&GetFileAttributesExA) query;
    decltype(&CreateFileA) open;
    decltype(&GetFileAttributesExW) queryWide;
    Answer attributes(const std::string& path) const {
        Answer a;
        std::memset(&a.data, 0x5a, sizeof a.data);
        SetLastError(12345);
        a.found = query(path.c_str(), GetFileExInfoStandard, &a.data);
        a.error = GetLastError();
        return a;
    }
    Answer wide(const std::string& path) const {
        wchar_t text[1024]{};
        MultiByteToWideChar(CP_ACP, 0, path.c_str(), -1, text, 1024);
        Answer a;
        std::memset(&a.data, 0x5a, sizeof a.data);
        SetLastError(12345);
        a.found = queryWide(text, GetFileExInfoStandard, &a.data);
        a.error = GetLastError();
        return a;
    }
    Answer opens(const std::string& path) const {
        Answer a;
        SetLastError(12345);
        const auto h = open(path.c_str(), GENERIC_READ, FILE_SHARE_READ | FILE_SHARE_WRITE, nullptr, OPEN_EXISTING, FILE_ATTRIBUTE_NORMAL, nullptr);
        a.error = GetLastError();
        a.found = h != INVALID_HANDLE_VALUE;
        if (a.found) CloseHandle(h);
        return a;
    }
    bool sees(const std::string& path) const { return attributes(path).found && wide(path).found && opens(path).found; }
    bool lacks(const std::string& path) const { return !attributes(path).found && !wide(path).found && !opens(path).found; }
};
static void write(const fs::path& path) { std::ofstream(path) << "x"; }
static BOOL WINAPI foreign(LPCSTR, GET_FILEEX_INFO_LEVELS, LPVOID) { return FALSE; }
static bool put(void** slot, void* value) {
    DWORD old;
    if (!VirtualProtect(slot, sizeof value, PAGE_READWRITE, &old)) return false;
    *slot = value;
    return VirtualProtect(slot, sizeof value, old, &old) != FALSE;
}
// SkyrimSE.exe has a second section named .text that holds data.
static bool secondText() {
    const auto base = reinterpret_cast<std::byte*>(GetModuleHandleW(nullptr));
    const auto nt = reinterpret_cast<IMAGE_NT_HEADERS64*>(base + reinterpret_cast<IMAGE_DOS_HEADER*>(base)->e_lfanew);
    auto* section = IMAGE_FIRST_SECTION(nt);
    for (unsigned i = 0; i < nt->FileHeader.NumberOfSections; ++i, ++section) {
        if (std::memcmp(section->Name, ".data\0\0", 8)) continue;
        DWORD old;
        if (!VirtualProtect(section, sizeof *section, PAGE_READWRITE, &old)) return false;
        std::memcpy(section->Name, ".text\0\0", 8);
        return VirtualProtect(section, sizeof *section, old, &old) != FALSE;
    }
    return false;
}

static int run(const wchar_t* prefix) {
    const auto kernel = GetModuleHandleW(L"KERNEL32.dll");
    const Calls real{reinterpret_cast<decltype(&GetFileAttributesExA)>(GetProcAddress(kernel, "GetFileAttributesExA")),
                     reinterpret_cast<decltype(&CreateFileA)>(GetProcAddress(kernel, "CreateFileA")),
                     reinterpret_cast<decltype(&GetFileAttributesExW)>(GetProcAddress(kernel, "GetFileAttributesExW"))};
    const Calls game{&gameQuery, &gameOpen, &pluginQuery};
    const auto top = fs::temp_directory_path() / (prefix + std::to_wstring(GetCurrentProcessId()));
    // Deep enough that "..\\.." does not reach the folder that other programs keep changing.
    const auto base = top / "1" / "2" / "3";
    struct Remove {
        fs::path path;
        ~Remove() { std::error_code e; fs::current_path(path.parent_path(), e); fs::remove_all(path, e); }
    } remove{top};
    const auto mods = base / "Data/SKSE/Plugins/Mod";
    fs::create_directories(mods / "Sub");
    fs::create_directories(base / L"Data/한글 폴더");
    write(base / "Data/Skyrim.esm");
    write(mods / "a.json");
    write(mods / "Sub/old.json");
    fs::create_directories(mods / "Rare");
    for (int i = 1; i <= 6; ++i) fs::create_directories(base / "Data" / ("Own " + std::to_string(i)));
    write(mods / "Rare/old.json");
    write(mods / "two words.ini");
    write(mods / L"파일.json");
    write(mods / L"f\u0131le.json");
    write(mods / L"\u017a.json");  // The low byte is a z.
    fs::current_path(base);
    write(base / L"Data/\uc77c\ubc18.esp");
    const auto root = base.string() + "\\";
    const std::string in = "Data\\SKSE\\Plugins\\Mod\\";

    // This program also takes the part of a plugin.
    const auto self = GetModuleHandleW(nullptr);
    attachPlugins(self);
    if (!asks.empty()) return 57;
    attach(self);
    if (asks.size() != 1 || !secondText() || PluginImage::mapped(self).base) return 1;
    if (!session.prepare(base.wstring() + L"\\", false) || !install()) return 2;
    for (auto* list : {answers, observers}) for (int i = 0; i < 2; ++i) if (!list[i].attached) return 3;
    // Where new files go. Without MO2 that is the folder itself.
    const auto extra = top / "MO2" / "overwrite";
    fs::create_directories(extra);
    const auto where = newFiles(extra.wstring() + L"\\");
    if (!sameFolder(where.c_str(), extra.c_str()) || !fs::is_empty(extra)) return 68;
    if (!newFiles((top / "nowhere").wstring() + L"\\").empty()) return 69;
    {
        // More changes than Windows can keep for us.
        std::atomic_bool wait{true}, lost{};
        std::atomic_int names{};
        Changes changes;
        if (!changes.start({base.wstring(), where}, [&](std::wstring_view) { ++names; while (wait) Sleep(1); }, [&] { lost = true; })) return 80;
        for (int i = 0; i < 1500; ++i) change(L"make", extra / (std::string(80, 'x') + std::to_string(i)));
        wait = false;
        for (int i = 0; i < 2000 && !lost; ++i) Sleep(1);
        if (!lost || !names) return 81;
        changes.stop();
        if (changes.start({extra.wstring(), (top / "nowhere").wstring()}, [](std::wstring_view) {}, [] {})) return 82;
        for (const auto& file : fs::directory_iterator(extra)) fs::remove(file);
    }
    if (!session.open({where})) return 3;

    {
        // The listing says that this file is missing. If Windows says otherwise, the session ends.
        const auto wrong = std::make_unique<Session>();
        if (!wrong->prepare(base.wstring() + L"\\", false) || !wrong->open()) return 60;
        wrong->getAttributes = [](LPCSTR path, GET_FILEEX_INFO_LEVELS level, LPVOID out) {
            return GetFileAttributesExA(std::strstr(path, "unseen") ? "Data\\Skyrim.esm" : path, level, out);
        };
        WIN32_FILE_ATTRIBUTE_DATA data;
        for (int i = 0; i < 8; ++i) if (wrong->query("Data\\none.json", GetFileExInfoStandard, &data)) return 32;
        if (!wrong->query("Data\\unseen.json", GetFileExInfoStandard, &data) || wrong->active() || wrong->stats().different != 1) return 32;
    }

    // Every spelling must give the answer, the error and the untouched buffer of Windows.
    const std::vector<std::string> words{"Data", "SKSE", "skse", "Plugins", "Mod", "Sub", "a.json", "A.JSON", "b.json", "two words.ini",
        "none", "Skyrim.esm", "file.json", ".", "..", "x.", "x ", " x", "NUL", "nul.txt", "COM1", "PLUGIN~1", "a?b", "a*", "a:b",
        "\xc7\xd1", "", "one.esp", "SKSE.", "Mod "};
    const std::vector<std::string> gaps{"\\", "/", "\\\\", "/\\", "\\"};
    Sleep(50);
    const auto known = session.stats().created;
    std::mt19937 random(7);
    for (int i = 0; i < 60000; ++i) {
        auto path = random() % 3 == 0 ? std::string{} : random() % 50 ? root : root.substr(0, random() % root.size());
        if (random() % 4 == 0) for (auto& c : path) c = c == '\\' && random() % 2 ? '/' : static_cast<char>(random() % 2 ? toupper(static_cast<unsigned char>(c)) : c);
        for (unsigned n = random() % 7, k = 0; k <= n; ++k) {
            // Prefer the real folders so that the deep ones are reached.
            const char* chain[]{"Data", "SKSE", "Plugins", "Mod", "Sub"};
            path += k < 5 && random() % 4 ? std::string(chain[k]) : words[random() % words.size()];
            if (k != n || random() % 12 == 0) path += gaps[random() % gaps.size()];
        }
        const auto separator = [&](std::size_t at) { return path[at] == '\\' || path[at] == '/'; };
        if (path.size() > 1 && separator(0) && separator(1)) continue;  // A server on the network.
        if (!(game.attributes(path) == real.attributes(path)) || !(game.wide(path) == real.wide(path)) || !(game.opens(path) == real.opens(path))) {
            std::printf("DIFFERENT %s\n", path.c_str());
            return 4;
        }
    }
    auto s = session.stats();
    if (!session.active() || s.different || s.created != known || s.used < 5000 || s.opens < 5000 || s.asked < 5000 || s.listings > 6) {
        std::printf("used %llu opens %llu asked %llu different %llu created %llu listed %llu\n", s.used, s.opens, s.asked, s.different, s.created, s.listings);
        return 5;
    }

    // Plugins can name files with any letter.
    for (int i = 0; i < 6; ++i) {
        WIN32_FILE_ATTRIBUTE_DATA data;
        for (const auto name : {L"\u017a.json", L"\ud30c\uc77c.json"})
            if (!game.queryWide((L"Data\\SKSE\\Plugins\\Mod\\" + std::wstring(name)).c_str(), GetFileExInfoStandard, &data)) return 59;
        if (!game.lacks(in + "z.json")) return 59;
    }

    // A folder is read only for the names that it lacks.
    for (int i = 0; i < 20; ++i) if (!game.sees(in + "Rare\\old.json")) return 9;
    if (session.stats().listings != s.listings) return 9;
    for (int i = 0; i < 20; ++i) if (!game.lacks(in + "Rare\\new.json")) return 9;
    if (session.stats().listings != s.listings + 1) return 9;

    // A relative path means the game's folder only while that is the current one.
    fs::current_path(base / "Data");
    if (!game.sees("Skyrim.esm") || !game.lacks("Data\\Skyrim.esm")) return 6;
    fs::current_path(base);
    if (!game.sees("Data\\Skyrim.esm") || !game.lacks("Skyrim.esm")) return 7;
    // Only an existing file opened for reading is answered here.
    const auto written = gameOpen((in + "written.json").c_str(), GENERIC_WRITE, 0, nullptr, CREATE_ALWAYS, 0, nullptr);
    if (written == INVALID_HANDLE_VALUE || !CloseHandle(written) || !game.sees(in + "written.json")) return 8;

    // A new name must be seen at once, however it was made and by whatever thread.
    const auto answered = [&](const std::string& path) {
        const auto before = session.stats();
        for (int i = 0; i < 6; ++i) if (!game.lacks(path)) return false;
        const auto after = session.stats();
        return after.used + after.opens > before.used + before.opens + 2;
    };
    const auto seen = [&](const std::string& name, auto make) {
        if (!answered(name) || !answered(root + name)) return false;
        make(fs::path(root + name));
        return game.sees(name) && game.sees(root + name);
    };
    if (!seen(in + "stream.json", [](const fs::path& p) { write(p); })) return 10;
    if (!seen(in + "copy.json", [&](const fs::path& p) { CopyFileW((mods / "a.json").c_str(), p.c_str(), TRUE); })) return 11;
    if (!seen(in + "move.json", [&](const fs::path& p) { MoveFileExW((mods / "copy.json").c_str(), p.c_str(), 0); })) return 12;
    if (!seen(in + "link.json", [&](const fs::path& p) { CreateHardLinkW(p.c_str(), (mods / "a.json").c_str(), nullptr); })) return 13;
    if (!seen(in + "named.json", [](const fs::path& p) { write(p.wstring() + L":part"); })) return 14;
    if (!seen("Data\\New\\Inner\\deep.json", [](const fs::path& p) { fs::create_directories(p.parent_path()); write(p); })) return 15;
    if (!seen("Data\\moved\\old.json", [&](const fs::path& p) { fs::rename(mods / "Sub", p.parent_path()); })) return 16;
    if (!seen("Data\\SKSE\\relative.json", [](const fs::path&) { write("Data/SKSE/relative.json"); })) return 17;
    if (!seen(in + "thread.json", [](const fs::path& p) { std::thread([&] { write(p); }).join(); })) return 18;
    if (!answered(in + "later.json")) return 19;

    // A removed file, a removed folder and a removed name of a folder.
    fs::remove(mods / "stream.json");
    fs::remove(mods / "two words.ini");
    fs::remove_all(base / "Data/moved");
    for (const auto name : {"Data\\SKSE\\Plugins\\Mod\\stream.json", "Data\\SKSE\\Plugins\\Mod\\two words.ini", "Data\\moved\\old.json"})
        if (!game.lacks(name) || !(game.attributes(name) == real.attributes(name))) return 20;

    // The absent files of a folder give another error once the folder itself is gone.
    const auto gone = [&](const std::string& name, auto remove) {
        const auto file = "Data\\" + name + "\\none.json";
        const auto same = [&] {
            return game.attributes(file) == real.attributes(file) && game.wide(file) == real.wide(file) && game.opens(file) == real.opens(file);
        };
        if (!answered(file) || real.attributes(file).error != ERROR_FILE_NOT_FOUND) return false;
        const Alone alone;
        return remove(base / "Data" / name) && same() && real.attributes(file).error == ERROR_PATH_NOT_FOUND;
    };
    if (!gone("Own 1", [](const fs::path& p) { return change(L"delete", p); })) return 71;
    if (!gone("Own 2", [](const fs::path& p) { return change(L"rename", p); })) return 72;
    if (!gone("Own 3", [](const fs::path& p) {
        const auto h = CreateFileW(p.c_str(), DELETE, 7, nullptr, OPEN_EXISTING, FILE_FLAG_BACKUP_SEMANTICS | FILE_FLAG_DELETE_ON_CLOSE, nullptr);
        return CloseHandle(h) != FALSE;
    })) return 73;
    if (!gone("Own 4", [](const fs::path& p) { return elsewhere(L"delete", p); })) return 74;
    if (!gone("Own 5", [](const fs::path& p) { return elsewhere(L"rename", p); })) return 75;

    // What other programs make shows as well, also what MO2 keeps in another folder.
    if (!seen(in + "outside.json", [](const fs::path& p) { elsewhere(L"make", p); })) return 76;
    if (!seen("Data\\Own 6\\none.json", [](const fs::path& p) { elsewhere(L"make", p); })) return 77;
    if (!answered(in + "virtual.json") || !elsewhere(L"make", extra / "virtual.json")) return 78;
    s = session.stats();
    game.attributes(in + "virtual.json");
    if (session.stats().renewed != s.renewed + 1 || !session.active() || session.stats().different) return 79;

    {
        // Whoever learns from another program that a file is there must also find it.
        Maker maker(base / "Data" / "Own 6");
        if (!maker.process || !answered("Data\\Own 6\\0.json")) return 83;
        int missed{};
        std::optional<Alone> alone;
        for (int i = 1; i <= 3000; ++i) {
            if (i == 2900) alone.emplace();
            if (!maker.make(i)) return 84;
            missed += !game.attributes("Data\\Own 6\\" + std::to_string(i) + ".json").found;
        }
        if (missed) {
            std::printf("missed %d of 3000 files of another program\n", missed);
            return 85;
        }
    }

    // Many readers while one thread keeps adding files.
    std::atomic_bool stop{};
    std::atomic_int wrong{};
    std::vector<std::thread> readers;
    for (int t = 0; t < 4; ++t) readers.emplace_back([&] {
        while (!stop) for (const auto name : {"Data\\SKSE\\Plugins\\Mod\\never.json", "Data\\SKSE\\Plugins\\none\\x.json", "Data\\a.esp.json"})
            if (!game.lacks(name)) ++wrong;
    });
    for (int i = 0; i < 300; ++i) {
        const auto path = in + "busy" + std::to_string(i) + ".json";
        game.attributes(path);
        write(path);
        if (!game.sees(path)) ++wrong;
    }
    stop = true;
    for (auto& r : readers) r.join();
    s = session.stats();
    if (wrong || !session.active() || s.different) return 21;

    // What one answer costs.
    const auto cost = [&](const auto& call) {
        const auto begin = std::chrono::steady_clock::now();
        for (int i = 0; i < 20000; ++i) call(in + std::to_string(i) + ".esp.json");
        return std::chrono::duration<double, std::micro>(std::chrono::steady_clock::now() - begin).count() / 20000;
    };
    const double native[]{cost([&](const std::string& p) { real.attributes(p); }), cost([&](const std::string& p) { real.opens(p); })};
    const double mine[]{cost([&](const std::string& p) { game.attributes(p); }), cost([&](const std::string& p) { game.opens(p); })};

    if (!session.active() || session.stats().different) return 30;
    // After the end, Windows answers and every import is back.
    if (!session.close() || session.close() || restore()) return 33;
    const auto last = session.stats().calls;
    if (!game.lacks(in + "nothing.json") || session.stats().calls != last) return 34;
    const auto original = [] {
        for (auto* list : {answers, observers})
            for (int i = 0; i < 2; ++i) if (list[i].attached || *list[i].slot != list[i].original) return false;
        return !asks[0].attached && *asks[0].slot == asks[0].original;
    };
    if (!original()) return 35;
    // A plugin with an unusual image keeps its own calls.
    attach(self);
    if (asks.size() != 1 || !original()) return 58;

    // Another module that holds one of the game's calls keeps it, and the other call still works.
    const auto slot = answers[attributes].slot;
    if (!put(slot, reinterpret_cast<void*>(&foreign)) || !install()) return 36;
    if (answers[attributes].attached || !answers[opening].attached || *slot != reinterpret_cast<void*>(&foreign)) return 37;
    if (restore() || *slot != reinterpret_cast<void*>(&foreign) || !put(slot, answers[attributes].original) || !original()) return 38;
    // Without both observers nothing is answered.
    const auto observed = observers[1].slot;
    if (!put(observed, observers[0].original) || install() || restore()) return 39;
    if (!put(observed, observers[1].original) || !original()) return 40;
    // A function that another module put above one of these is left there.
    const auto covered = answers[opening].slot;
    if (!install() || !put(covered, reinterpret_cast<void*>(&foreign)) || restore() != 1 || *covered != reinterpret_cast<void*>(&foreign)) return 42;
    answers[opening].attached = false;
    if (!put(covered, answers[opening].original) || !original()) return 43;
    // The end of the session is also the end of the list of new names.
    const auto names = session.stats().created;
    session.named(L"\\??\\C:\\late.json");
    if (session.stats().created != names) return 44;

    Session other;
    if (other.prepare(L"\\\\server\\share\\", false) || other.prepare(L"C:\\\xd801\\", false)) return 41;
    std::printf("PASS missing files in %ls folder: 60000 spellings, every way to make a file, changes by other programs, five threads, attributes %.2f us instead of %.2f us, opens %.2f us instead of %.2f us\n",
        *prefix == L'M' ? L"an ASCII" : L"a local", mine[0], native[0], mine[1], native[1]);
    return 0;
}

int wmain(int count, wchar_t** arguments) {
    if (count > 3 && arguments[1] == std::wstring_view(L"maker")) return Maker::work(arguments[2], arguments[3]);
    if (count > 3) return !change(arguments[2], arguments[3]);
    if (count > 1) return run(arguments[1]);
    if (const int code = run(L"MissingFiles-test-")) return code;
    // Again below a folder whose name has letters of the local code page, if it knows one of these.
    for (const auto name : {L"\xc5c6\xb294 \xd30c\xc77c-", L"\xe9t\xe9-"}) {
        BOOL lost{};
        const bool utf8 = GetACP() == CP_UTF8;
        WideCharToMultiByte(CP_ACP, utf8 ? 0 : WC_NO_BEST_FIT_CHARS, name, -1, nullptr, 0, nullptr, utf8 ? nullptr : &lost);
        if (!lost) return static_cast<int>(_wspawnl(_P_WAIT, arguments[0], L"MissingFiles", (L'"' + std::wstring(name) + L'"').c_str(), nullptr));
    }
    return 0;
}
