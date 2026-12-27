#pragma once
#include <Windows.h>
#include <atomic>
#include <cstdint>
#include <memory>
#include <mutex>
#include <shared_mutex>
#include <string>
#include <string_view>
#include <unordered_map>
#include <unordered_set>

namespace startup::suite::MissingFiles {
    // What the game and, with wide characters, the plugins ask for. Windows may name
    // the reason of an absence differently for each.
    enum Use : unsigned { attributes, opening, wide, uses };

    struct NameHash {
        using is_transparent = void;
        std::size_t operator()(std::string_view s) const noexcept { return std::hash<std::string_view>{}(s); }
    };

    // A folder of the game as Windows lists it. The names only ever prove that a name
    // is absent. For one that is listed the caller asks Windows.
    struct Folder {
        struct Entry { std::unique_ptr<Folder> inside; };  // Empty for a file.
        using Names = std::unordered_map<std::string, Entry, NameHash, std::equal_to<>>;
        // Reading a folder costs about as much as this many absences.
        static constexpr unsigned worth = 4;
        Names names;
        bool listed{};
        std::atomic_uint absent{};  // The absences that Windows reported before the folder was read.
        // What Windows answers for an absent file, and for a file in an absent
        // folder. MO2 can turn the first into ERROR_PATH_NOT_FOUND.
        std::atomic<DWORD> error[uses][2]{};
    };

    // The upper case form that an ASCII request can match, as NTFS compares names.
    // The few other letters that some tables fold into ASCII count as a match too:
    // that only sends more requests to Windows. False if no ASCII name can match.
    inline bool upper(std::wstring_view name, std::string& out) {
        out.clear();
        for (wchar_t c : name) {
            if (c >= L'a' && c <= L'z') c -= 32;
            else if (c == 0x130 || c == 0x131) c = L'I';
            else if (c == 0x17f) c = L'S';
            else if (c == 0x212a) c = L'K';
            else if (c >= 128) return false;
            out.push_back(static_cast<char>(c));
        }
        return !out.empty();
    }

    // Splits a path below the game's folder into upper case names. Anything that Windows would
    // rewrite first (dots, trailing spaces, devices, short names) is refused.
    struct Parts {
        char text[MAX_PATH];
        std::string_view name[32];
        std::size_t count{};

        bool parse(std::string_view path) noexcept {
            count = 0;
            if (path.empty() || path.size() >= sizeof text) return false;
            std::size_t start = 0;
            for (std::size_t i = 0; i <= path.size(); ++i) {
                const char c = i < path.size() ? path[i] : '\\';
                if (c == '\\' || c == '/') {
                    if (i == start) {
                        if (i == path.size()) return false;  // A trailing separator.
                        start = i + 1;
                        continue;
                    }
                    const std::string_view part(text + start, i - start);
                    if (count == std::size(name) || part.back() == '.' || part.back() == ' ' ||
                        part.front() == ' ' || device(part)) return false;
                    name[count++] = part;
                    start = i + 1;
                } else {
                    if (c < ' ' || c > '~' || std::string_view{"<>:\"|?*~"}.find(c) != std::string_view::npos) return false;
                    text[i] = c >= 'a' && c <= 'z' ? static_cast<char>(c - 32) : c;
                }
            }
            return count != 0;
        }

    private:
        static bool device(std::string_view part) noexcept {
            auto stem = part.substr(0, part.find('.'));
            while (!stem.empty() && stem.back() == ' ') stem.remove_suffix(1);
            for (std::string_view d : {"CON", "PRN", "AUX", "NUL", "CONIN$", "CONOUT$"}) if (stem == d) return true;
            return stem.size() == 4 && (stem.starts_with("COM") || stem.starts_with("LPT"));
        }
    };

    class Tree {
        std::shared_mutex lock;  // Folders are only ever added, so a pointer to one stays valid.
        Folder top;

    public:
        std::wstring root;  // Ends with a separator.
        std::atomic_uint64_t listings{}, entries{}, microseconds{};

        // Where the path ends: the folder, how many parts lead to it, and whether one more part completes the path.
        struct Place {
            Folder* folder{};
            std::size_t depth{};
            bool last{};
        };
        enum class State { present, missing, unread };
        State find(const Parts& parts, Place& at) {
            std::shared_lock guard(lock);
            auto* folder = &top;
            for (std::size_t i = 0;; ++i) {
                at = {folder, i, i + 1 == parts.count};
                if (!folder->listed) return State::unread;
                const auto entry = folder->names.find(parts.name[i]);
                if (entry == folder->names.end()) return State::missing;
                if (at.last || !entry->second.inside) return State::present;
                folder = entry->second.inside.get();
            }
        }

        // Counts an absence in a folder that is not read yet, and reads it once that pays.
        void absence(const Parts& parts, const Place& at) {
            if (at.folder->absent.fetch_add(1, std::memory_order_relaxed) + 1 != Folder::worth) return;
            LARGE_INTEGER begin, end, second;
            QueryPerformanceCounter(&begin);
            auto path = root;
            for (std::size_t i = 0; i < at.depth; ++i) {
                path.append(parts.name[i].begin(), parts.name[i].end());
                path += L'\\';
            }
            Folder::Names names;
            if (!list(path, names)) return;
            {
                std::unique_lock guard(lock);
                at.folder->names = std::move(names);
                at.folder->listed = true;
            }
            QueryPerformanceCounter(&end);
            QueryPerformanceFrequency(&second);
            ++listings;
            microseconds += (end.QuadPart - begin.QuadPart) * 1000000 / second.QuadPart;
        }

    private:
        bool list(const std::wstring& path, Folder::Names& names) {
            WIN32_FIND_DATAW row;
            const auto h = FindFirstFileExW((path + L"*").c_str(), FindExInfoBasic, &row, FindExSearchNameMatch, nullptr, 0);
            if (h == INVALID_HANDLE_VALUE) return false;
            struct Close { HANDLE h; ~Close() { FindClose(h); } } close{h};
            std::string key;
            do {
                ++entries;
                if (!upper(row.cFileName, key)) continue;
                auto& entry = names[key];
                if (row.dwFileAttributes & FILE_ATTRIBUTE_DIRECTORY) entry.inside = std::make_unique<Folder>();
            } while (FindNextFileW(h, &row));
            return GetLastError() == ERROR_NO_MORE_FILES;
        }
    };

    // The names that files and folders got or lost since the session began. A
    // listing proves nothing about a path that holds one of them, in whatever
    // folder, because MO2 can redirect a new file.
    class Created {
        SRWLOCK lock = SRWLOCK_INIT;
        std::unordered_set<std::string, NameHash, std::equal_to<>> names;
        std::atomic_size_t count{};

    public:
        void add(std::wstring_view path) {
            while (!path.empty() && path.back() == L'\\') path.remove_suffix(1);
            path = path.substr(path.rfind(L'\\') + 1);
            std::string key;
            // Without the stream, if one is named. No ASCII request can match the names that upper() refuses.
            if (!upper(path.substr(0, path.find(L':')), key)) return;
            AcquireSRWLockExclusive(&lock);
            struct Release { SRWLOCK& lock; ~Release() { ReleaseSRWLockExclusive(&lock); } } release{lock};
            names.insert(std::move(key));
            count.store(names.size(), std::memory_order_release);
        }
        bool any(const Parts& parts) noexcept {
            if (!size()) return false;
            AcquireSRWLockShared(&lock);
            bool found{};
            for (std::size_t i = 0; i < parts.count && !found; ++i) found = names.contains(parts.name[i]);
            ReleaseSRWLockShared(&lock);
            return found;
        }
        std::size_t size() const noexcept { return count.load(std::memory_order_acquire); }
    };
}
