#pragma once
#include <Windows.h>
#include <atomic>
#include <chrono>
#include <cstring>
#include <cwchar>
#include <string_view>

namespace startup::suite::AttrTrial {
    using Clock = std::chrono::steady_clock;
    using Tick = Clock::time_point;
    using Count = unsigned long long;

    struct LastMiss {
        char path[MAX_PATH]{};
        DWORD error{};
        Tick end{};
        bool matches(std::string_view key, Tick now) const noexcept {
            return error && key == path && now >= end && now-end <= std::chrono::milliseconds(1);
        }
    };

    struct Trial {
        LastMiss last;
        wchar_t root[MAX_PATH]{};
        DWORD owner{};
        bool audit{};
        std::atomic_bool active{};
        std::atomic_flag busy{};
        std::atomic<Count> foreign{};
        Count calls{}, native{}, file{}, directory{}, success{}, other{}, rejected{}, cwd{}, eligible{},
              checked{}, skipped{}, different{}, probeChanged{}, expired{}, sameParent{}, relative{}, absolute{},
              ini{}, json{}, nif{}, xml{}, txt{}, misc{}, sync{}, async{}, size{}, unknown{};
        Clock::duration total{}, api{}, repeat{}, probe{}, sampleCost{};
        bool start(const wchar_t* dir, bool compare) noexcept {
            if (!dir || !*dir || wcscpy_s(root,dir)) return false;
            owner = GetCurrentThreadId();
            audit = compare;
            active = true;
            return true;
        }
        void close() noexcept {
            active = false;
            while (busy.test_and_set()) SwitchToThread();
            last = {};
            busy.clear();
        }
        bool stable() noexcept {
            wchar_t buf[MAX_PATH];
            auto n = GetCurrentDirectoryW(MAX_PATH,buf);
            if (n && n < MAX_PATH && !std::wcscmp(root,buf)) return true;
            ++cwd;
            active = false;
            return false;
        }
        void classify(std::string_view key) noexcept {
            if (key.size() > 2 && key[1] == ':') ++absolute;
            else ++relative;
            const auto dot = key.rfind('.');
            const auto ext = dot == key.npos ? "" : key.data()+dot;
            if (!_stricmp(ext,".ini")) ++ini;
            else if (!_stricmp(ext,".json")) ++json;
            else if (!_stricmp(ext,".nif")) ++nif;
            else if (!_stricmp(ext,".xml")) ++xml;
            else if (!_stricmp(ext,".txt")) ++txt;
            else ++misc;
            const auto parent = [](std::string_view x) { return x.substr(0,x.find_last_of("\\/")+1); };
            if (last.path[0] && parent(key) == parent(last.path)) ++sameParent;
        }

        // The verified game wrapper owns its output. Never read or write that buffer on a miss.
        template<class Native, class Probe, class Sample>
        BOOL query(LPCSTR path, GET_FILEEX_INFO_LEVELS level, LPVOID out, std::uintptr_t caller,
                   Native original, Probe attrs, Sample sample) noexcept {
            const DWORD prior = GetLastError();
            if (!active) return original(path,level,out);
            if (GetCurrentThreadId() != owner) {
                ++foreign;
                SetLastError(prior);
                return original(path,level,out);
            }
            if (busy.test_and_set()) {
                active = false;
                SetLastError(prior);
                return original(path,level,out);
            }
            struct Exit {
                Trial& t;
                DWORD error;
                ~Exit() { t.busy.clear(); SetLastError(error); }
            } exit{*this,prior};
            if (!active) {
                SetLastError(prior);
                auto result = original(path,level,out);
                exit.error = GetLastError();
                return result;
            }
            auto begin = Clock::now();
            ++calls;
            if (caller == 0xD0F98C) ++sync;
            else if (caller == 0xD0FBB2) ++async;
            else if (caller == 0xD1008C) ++size;
            else ++unknown;
            const auto n = path ? strnlen(path,MAX_PATH) : 0;
            const std::string_view key(path ? path : "",n);
            const bool accept = caller == 0xD0F98C && out && level == GetFileExInfoStandard &&
                n && n < MAX_PATH && key.find_first_of("*?") == key.npos && stable();
            if (!accept) ++rejected;
            const bool candidate = accept && last.matches(key,Clock::now());
            bool predict = false;
            if (candidate) {
                ++eligible;
                auto start = Clock::now();
                SetLastError(prior);
                auto result = attrs(path);
                auto err = GetLastError();
                probe += Clock::now()-start;
                if (result != INVALID_FILE_ATTRIBUTES || err != last.error) {
                    ++probeChanged;
                    active = false;
                } else if (stable() && last.matches(key,Clock::now())) predict = true;
                else ++expired;
            }
            const DWORD expected = last.error;
            last.error = 0; // one opportunity per native miss, no TTL extension by a hit
            BOOL ok = FALSE;
            if (predict && !audit && eligible > 32 && eligible % 64 && active) {
                ++skipped;
                exit.error = expected;
            } else {
                ++native;
                const auto start = Clock::now();
                SetLastError(prior);
                ok = original(path,level,out);
                exit.error = GetLastError();
                const auto end = Clock::now();
                api += end-start;
                if (candidate) {
                    ++checked;
                    repeat += end-start;
                    if (ok || exit.error != expected) {
                        ++different;
                        active = false;
                    }
                }
                if (!ok && (exit.error == ERROR_FILE_NOT_FOUND || exit.error == ERROR_PATH_NOT_FOUND)) {
                    if (accept && active) {
                        if (audit) classify(key);
                        std::memcpy(last.path,path,n+1);
                        last.end = end;
                        last.error = exit.error;
                    }
                } else if (!ok) active = false;
            }
            if (ok) ++success;
            else if (exit.error == ERROR_FILE_NOT_FOUND) ++file;
            else if (exit.error == ERROR_PATH_NOT_FOUND) ++directory;
            else ++other;
            if (audit && (calls-1)%1024 < 3) {
                const auto start = Clock::now();
                sample(calls,candidate);
                sampleCost += Clock::now()-start;
            }
            total += Clock::now()-begin;
            return ok;
        }
    };
}
