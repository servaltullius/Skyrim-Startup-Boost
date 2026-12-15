#pragma once
#include <Windows.h>
#include <stdexcept>
#include <string>
#include <string_view>
#include <filesystem>
#include <unordered_set>
#include <vector>

namespace startup::suite::OarProjects {
    // Only directories outside OAR/DAR roots are eligible. Never index a mod's
    // own files or reuse directory metadata as the result of a native query.
    class Discovery {
        using Path = std::filesystem::path;
        struct Stamp { Path path; FILETIME write; };
        Path base;
        std::vector<Stamp> stamps;
        std::unordered_set<std::wstring> empty;
        std::vector<std::wstring> roots;
        std::size_t seen{};
        bool mismatch{};

        static bool stamp(const Path& path, FILETIME& write) {
            WIN32_FILE_ATTRIBUTE_DATA info{};
            if (!GetFileAttributesExW(path.c_str(), GetFileExInfoStandard, &info) ||
                !(info.dwFileAttributes & FILE_ATTRIBUTE_DIRECTORY) ||
                (info.dwFileAttributes & (FILE_ATTRIBUTE_REPARSE_POINT | FILE_ATTRIBUTE_OFFLINE))) return false;
            write = info.ftLastWriteTime;
            return true;
        }
        static std::string lower(std::string s) {
            for (auto& c : s) if (c >= 'A' && c <= 'Z') c = static_cast<char>(c + ('a' - 'A'));
            return s;
        }
        static bool root(const Path& path) {
            const auto stem = lower(path.stem().string());
            return stem == "openanimationreplacer" || stem == "dynamicanimationreplacer";
        }
        void record(const Path& path) {
            FILETIME time{};
            if (!stamp(path, time)) throw std::runtime_error("unavailable discovery directory");
            stamps.push_back({path, time});
        }

    public:
        explicit Discovery(const Path& start) : base(std::filesystem::absolute(start)) {
            record(start);
            for (std::filesystem::recursive_directory_iterator it(start), end; it != end; ++it) {
                if (!it->is_directory()) continue;
                const auto& path = it->path();
                record(path);
                if (lower(path.string()).find(".mohidden") != std::string::npos) {
                    it.disable_recursion_pending();
                } else if (root(path)) {
                    it.disable_recursion_pending();
                    roots.push_back(path.native());
                    for (auto p = path.parent_path(); p != start; p = p.parent_path()) {
                        if (p.empty() || p == p.root_path()) throw std::runtime_error("outside discovery tree");
                        empty.erase(p.native());
                    }
                } else {
                    empty.insert(path.native());
                }
            }
        }

        bool valid(const Path& start) const {
            if (roots.empty() || base != std::filesystem::absolute(start)) return false;
            for (const auto& dir : stamps) {
                FILETIME time{};
                if (!stamp(dir.path, time) || CompareFileTime(&time, &dir.write)) return false;
            }
            return true;
        }
        bool skip(const std::wstring& parent, const WIN32_FIND_DATAW& data) const {
            const auto flags = data.dwFileAttributes;
            return !mismatch && (flags & FILE_ATTRIBUTE_DIRECTORY) &&
                   !(flags & (FILE_ATTRIBUTE_REPARSE_POINT | FILE_ATTRIBUTE_OFFLINE)) &&
                   empty.contains(parent + data.cFileName);
        }
        void opened(std::wstring_view pattern) {
            if (!pattern.ends_with(L"\\*")) return;
            pattern.remove_suffix(2);
            if (!root(Path(pattern))) return;
            if (seen >= roots.size() || roots[seen] != pattern) mismatch = true;
            ++seen;
        }
        std::size_t directories() const { return stamps.size(); }
        std::size_t expected() const { return roots.size(); }
        std::size_t observed() const { return seen; }
        bool matches() const { return !mismatch && !roots.empty() && seen == roots.size(); }
    };
}
