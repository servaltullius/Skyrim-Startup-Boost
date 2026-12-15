#pragma once

#include <Windows.h>
#include <string>
#include <string_view>
#include <unordered_map>

namespace startup::suite::OarProjects {
    // A directory iterator's current entry can answer the *next* status
    // request on this thread. Never keep a previous result by filename.
    class EntryAttributes {
        std::unordered_map<HANDLE, std::wstring> parents;
        std::wstring path;
        WIN32_FILE_ATTRIBUTE_DATA attributes{};
        bool ready{};

        void remember(const std::wstring& parent, const WIN32_FIND_DATAW& data) {
            // Merged MO2 directories can report different size/access times
            // when enumerated and queried. Never synthesize their metadata.
            if (data.dwFileAttributes == INVALID_FILE_ATTRIBUTES ||
                (data.dwFileAttributes & (FILE_ATTRIBUTE_DIRECTORY | FILE_ATTRIBUTE_REPARSE_POINT | FILE_ATTRIBUTE_OFFLINE))) return;
            const std::wstring_view name(data.cFileName);
            if (name.empty() || name == L"." || name == L".." || name.find_first_of(L"\\/:") != name.npos) return;
            path.assign(parent).append(name);
            attributes = {data.dwFileAttributes, data.ftCreationTime, data.ftLastAccessTime,
                          data.ftLastWriteTime, data.nFileSizeHigh, data.nFileSizeLow};
            ready = true;
        }

    public:
        void open(HANDLE h, std::wstring_view pattern, const WIN32_FIND_DATAW* data) {
            close(h);
            if (h == INVALID_HANDLE_VALUE || !data || !pattern.ends_with(L"\\*")) return;
            pattern.remove_suffix(1);
            if (!pattern.starts_with(L"data\\meshes\\") || pattern.find(L"..\\") != pattern.npos) return;
            remember(parents.emplace(h, pattern).first->second, *data);
        }

#ifdef STARTUP_PHASE3
        const std::wstring* parent(HANDLE h) const {
            const auto it = parents.find(h);
            return it == parents.end() ? nullptr : &it->second;
        }
#endif
        void next(HANDLE h, const WIN32_FIND_DATAW* data) {
            ready = false;
            const auto it = parents.find(h);
            if (data && it != parents.end()) remember(it->second, *data);
        }

        void close(HANDLE h) {
            ready = false;
            parents.erase(h);
        }

        const WIN32_FILE_ATTRIBUTE_DATA* take(std::wstring_view requested) noexcept {
            const bool match = ready && requested == path;
            ready = false;
            return match ? &attributes : nullptr;
        }

        static bool same(const WIN32_FILE_ATTRIBUTE_DATA& a, const WIN32_FILE_ATTRIBUTE_DATA& b) {
            return a.dwFileAttributes == b.dwFileAttributes && a.nFileSizeHigh == b.nFileSizeHigh &&
                   a.nFileSizeLow == b.nFileSizeLow && CompareFileTime(&a.ftCreationTime, &b.ftCreationTime) == 0 &&
                   CompareFileTime(&a.ftLastAccessTime, &b.ftLastAccessTime) == 0 &&
                   CompareFileTime(&a.ftLastWriteTime, &b.ftLastWriteTime) == 0;
        }
    };
}
