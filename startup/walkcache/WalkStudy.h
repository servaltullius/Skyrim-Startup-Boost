// Read-only replay of CRDW AE 1.1.5's eight Win32 searches, for comparison only.
#pragma once
#include <Windows.h>
#include <chrono>
#include <string>
#include <vector>

namespace walk_study {
    using Clock = std::chrono::steady_clock;
    struct Entry {
        std::string query, name;
        DWORD attributes{}, high{}, low{}, error{};
        bool operator==(const Entry&) const = default;
    };
    struct Trace {
        std::vector<Entry> rows;
        Clock::time_point first{}, done{};
        Clock::duration api{};
        unsigned files{}, opens{}, ends{};
        bool failed{};

        void record(const char* query, const WIN32_FIND_DATAA* data, DWORD error) {
            if (query) ++opens;
            if (!data && error == ERROR_NO_MORE_FILES) ++ends;
            Entry row;
            if (query) row.query = query;
            if (data) {
                row.name = data->cFileName;
                row.attributes = data->dwFileAttributes;
                row.high = data->nFileSizeHigh;
                row.low = data->nFileSizeLow;
                if (!(row.attributes & FILE_ATTRIBUTE_DIRECTORY) &&
                    (row.attributes & (FILE_ATTRIBUTE_ARCHIVE | FILE_ATTRIBUTE_NORMAL))) ++files;
            } else row.error = error;
            rows.push_back(std::move(row));
        }
    };

    inline void visit(const std::string& directory, Trace& trace) {
        if (directory.size()+2 >= MAX_PATH) { trace.failed = true; return; }
        const auto pattern = directory + "\\*";
        WIN32_FIND_DATAA item{};
        auto before = Clock::now();
        HANDLE h = FindFirstFileA(pattern.c_str(), &item);
        auto error = GetLastError();
        trace.api += Clock::now()-before;
        if (h == INVALID_HANDLE_VALUE) {
            trace.record(pattern.c_str(), nullptr, error);
            trace.failed = true;
            return;
        }
        struct Search {
            HANDLE handle;
            ~Search() { FindClose(handle); }
        } search{h};
        trace.record(pattern.c_str(), &item, 0);
        for (;;) {
            if (item.dwFileAttributes & FILE_ATTRIBUTE_DIRECTORY) {
                if (item.dwFileAttributes & FILE_ATTRIBUTE_REPARSE_POINT) { trace.failed = true; return; }
                if (strcmp(item.cFileName, ".") && strcmp(item.cFileName, ".."))
                    visit(directory + item.cFileName + "\\", trace);
                if (trace.failed) return;
            }
            before = Clock::now();
            auto ok = FindNextFileA(h, &item);
            error = GetLastError();
            trace.api += Clock::now()-before;
            trace.record(nullptr, ok ? &item : nullptr, error);
            if (!ok) {
                if (error != ERROR_NO_MORE_FILES) trace.failed = true;
                break;
            }
        }
    }

    inline Trace enumerate(const std::string& root) {
        Trace trace;
        trace.first = Clock::now();
        for (auto folder : {"TEXTURES","MESHES","INTERFACE","MUSIC","SOUND","SCRIPTS","GRASS","STRINGS"}) {
            visit(root + "data\\" + folder + "\\", trace);
            if (trace.failed) break;
        }
        trace.done = Clock::now();
        return trace;
    }
}
