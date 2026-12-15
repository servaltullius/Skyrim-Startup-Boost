#pragma once
#include <Windows.h>
#include <array>
#include <atomic>
#include <chrono>
#include <cstdint>
#include <cstring>
#include <cwchar>
#include <string_view>

namespace startup::suite::RootTrial {
    using Clock = std::chrono::steady_clock;
    using Tick = Clock::time_point;
    using U64 = std::uint64_t;

    inline bool plugin(std::string_view path) noexcept {
        if (path.size() <= 4 || path.size() >= MAX_PATH || path.front() == ' ' || path.front() == '.') return false;
        for (unsigned char c : path)
            if (c < 32 || c >= 127 || std::string_view{"<>:\"/\\|?*~"}.find(char(c)) != path.npos) return false;
        auto suffix = path.data()+path.size()-4;
        if (_strnicmp(suffix,".esm",4) && _strnicmp(suffix,".esp",4) && _strnicmp(suffix,".esl",4)) return false;
        auto stem = path.substr(0, path.find('.'));
        if (stem.back() == ' ') return false;
        if (stem.size() == 3 || stem.size() == 4) {
            for (auto device : {"CON","AUX","PRN","NUL"})
                if (stem.size() == 3 && !_strnicmp(path.data(),device,3)) return false;
            if (stem.size() == 4 && stem.back() >= '0' && stem.back() <= '9' &&
                (!_strnicmp(path.data(),"COM",3) || !_strnicmp(path.data(),"LPT",3))) return false;
        }
        return true;
    }

    struct Entry {
        char name[MAX_PATH]{};
        Tick nativeEnd{};
        bool valid(std::string_view key, Tick now) const noexcept {
            return name[0] && key == name && now >= nativeEnd && now-nativeEnd <= std::chrono::milliseconds(1);
        }
    };

    struct Trial {
        bool enabled{}, audit{};
        std::atomic_bool active{};
        std::atomic_flag busy{};
        DWORD owner{};
        wchar_t root[MAX_PATH]{};
        HANDLE watch{INVALID_HANDLE_VALUE};
        std::array<Entry,1024> table{};
        U64 calls{}, native{}, misses{}, eligible{}, checked{}, skipped{}, different{}, changes{}, rejected{}, cwdDrift{};
        U64 digest{14695981039346656037ull};
        Clock::duration total{}, api{}, repeatApi{}, probes{};
        Tick first{}, last{};

        bool start(const wchar_t* dir, bool on, bool compare) noexcept {
            enabled = on;
            audit = compare;
            if (wcscpy_s(root,dir)) return false;
            watch = FindFirstChangeNotificationW(root,FALSE,FILE_NOTIFY_CHANGE_FILE_NAME |
                FILE_NOTIFY_CHANGE_DIR_NAME | FILE_NOTIFY_CHANGE_LAST_WRITE | FILE_NOTIFY_CHANGE_SIZE |
                FILE_NOTIFY_CHANGE_ATTRIBUTES | FILE_NOTIFY_CHANGE_SECURITY);
            active = watch != INVALID_HANDLE_VALUE;
            return active;
        }
        void stop() noexcept { active = false; }
        bool close() noexcept {
            stop();
            while (busy.test_and_set()) SwitchToThread();
            bool ok = watch == INVALID_HANDLE_VALUE || FindCloseChangeNotification(watch);
            if (ok) watch = INVALID_HANDLE_VALUE;
            busy.clear();
            return ok;
        }
        bool stable() noexcept {
            wchar_t cwd[MAX_PATH];
            auto len = GetCurrentDirectoryW(MAX_PATH,cwd);
            if (!len || len >= MAX_PATH || std::wcscmp(cwd,root)) {
                ++cwdDrift;
                stop();
                return false;
            }
            auto result = WaitForSingleObject(watch,0);
            if (result == WAIT_TIMEOUT) return active;
            ++changes;
            for (auto& e : table) e.name[0] = 0;
            if (result != WAIT_OBJECT_0 || !FindNextChangeNotification(watch)) stop();
            return false;
        }

        // Only the exact AE call site supplies the bounded, nul-terminated stack buffer.
        template<class Find>
        HANDLE find(LPCSTR path, LPWIN32_FIND_DATAA out, Find original) noexcept {
            const DWORD prior = GetLastError();
            if (!active) return original(path,out);
            if (busy.test_and_set()) {
                stop(); // re-entry or concurrent caller: never wait inside an import
                return original(path,out);
            }
            struct Exit {
                Trial& trial;
                DWORD error;
                ~Exit() { trial.busy.clear(); SetLastError(error); }
            } exit{*this,prior};
            const auto begin = Clock::now();
            const auto tid = GetCurrentThreadId();
            if (active && !owner) owner = tid;
            if (tid != owner || !active || !path || !out) {
                stop();
                SetLastError(prior);
                auto h = original(path,out);
                exit.error = GetLastError();
                return h;
            }
            if (!calls++) first = begin;
            const std::string_view key(path,strnlen(path,MAX_PATH));
            U64 hash = 14695981039346656037ull;
            for (unsigned char c : key) hash = (hash ^ c)*1099511628211ull;
            digest = (digest ^ hash)*1099511628211ull;
            auto& entry = table[hash % table.size()];
            const bool accept = plugin(key) && stable();
            if (!accept) ++rejected;
            const bool candidate = accept && entry.valid(key,Clock::now());
            bool predict = false;
            if (candidate) {
                ++eligible;
                if (enabled) {
                    // A root directory notification alone cannot certify the virtual view.
                    const auto probe = Clock::now();
                    const auto attrs = GetFileAttributesA(path);
                    const auto err = GetLastError();
                    predict = attrs == INVALID_FILE_ATTRIBUTES && err == ERROR_FILE_NOT_FOUND &&
                              stable() && entry.valid(key,Clock::now());
                    probes += Clock::now()-probe;
                }
            }
            HANDLE h = INVALID_HANDLE_VALUE;
            if (predict && active && !audit && eligible > 32 && eligible % 64) {
                ++skipped;
                exit.error = ERROR_FILE_NOT_FOUND;
            } else {
                ++native;
                const auto start = Clock::now();
                SetLastError(prior);
                h = original(path,out);
                exit.error = GetLastError();
                const auto end = Clock::now();
                api += end-start;
                if (candidate) repeatApi += end-start;
                const bool missing = h == INVALID_HANDLE_VALUE && exit.error == ERROR_FILE_NOT_FOUND;
                if (predict) {
                    ++checked;
                    if (!missing) { ++different; stop(); }
                }
                if (accept && active && missing && stable()) {
                    std::memcpy(entry.name,path,key.size()+1);
                    entry.nativeEnd = end;
                } else entry.name[0] = 0;
            }
            if (h == INVALID_HANDLE_VALUE && exit.error == ERROR_FILE_NOT_FOUND) ++misses;
            last = Clock::now();
            total += last-begin;
            return h;
        }
    };
}
