#pragma once
#include <Windows.h>
#include <functional>
#include <string>
#include <string_view>
#include <thread>
#include <vector>

namespace startup::suite::MissingFiles {
    // Reports every name that a file or folder below some folders gets or loses, whatever program
    // changes it. Windows collects the changes from the moment that start() returns.
    //
    // Windows queues the report of a change to the port before the call that makes the change returns.
    // So once update() is back, everything that any program had changed before is passed on.
    class Changes {
        struct Place {
            HANDLE folder{INVALID_HANDLE_VALUE};
            OVERLAPPED io{};
            bool asked{};  // Windows still writes to the two others.
            std::vector<DWORD> rows = std::vector<DWORD>(16384);
        };
        // How many reports wait in a port. Unlike GetQueuedCompletionStatus, this does not
        // take the thread away from the port that it works for.
        using Query = LONG(NTAPI*)(HANDLE, int, LONG*, ULONG, ULONG*);
        Query query{};
        SRWLOCK lock = SRWLOCK_INIT;  // Held alone from taking a report until it is passed on.
        std::vector<Place> places;
        HANDLE port{}, ending{};
        std::thread reader;
        std::function<void(std::wstring_view)> named;
        std::function<void()> lost;

        static bool ask(Place& place) noexcept {
            return place.asked = ReadDirectoryChangesW(place.folder, place.rows.data(), static_cast<DWORD>(place.rows.size() * sizeof(DWORD)), TRUE,
                                                       FILE_NOTIFY_CHANGE_FILE_NAME | FILE_NOTIFY_CHANGE_DIR_NAME, nullptr, &place.io, nullptr);
        }
        // The next report, or nothing if there is none in time.
        Place* take(DWORD wait, DWORD& size) noexcept {
            ULONG_PTR key{};
            OVERLAPPED* io{};
            size = 0;
            if (!GetQueuedCompletionStatus(port, &size, &key, &io, wait)) size = 0;
            if (!io) return nullptr;
            places[key].asked = false;
            return &places[key];
        }
        void pass() noexcept {
            DWORD size;
            while (auto* place = take(0, size)) {
                // Without a size there were more changes than fit.
                if (!size) return lost();
                for (auto at = reinterpret_cast<const char*>(place->rows.data());;) {
                    const auto row = reinterpret_cast<const FILE_NOTIFY_INFORMATION*>(at);
                    named({row->FileName, row->FileNameLength / sizeof(wchar_t)});
                    if (!row->NextEntryOffset) break;
                    at += row->NextEntryOffset;
                }
                if (!ask(*place)) return lost();
            }
        }
        // On a network drive the reports come later than the changes.
        static bool here(HANDLE folder) noexcept {
            FILE_REMOTE_PROTOCOL_INFO remote;
            return !GetFileInformationByHandleEx(folder, FileRemoteProtocolInfo, &remote, sizeof remote);
        }

    public:
        ~Changes() { stop(); }
        bool start(const std::vector<std::wstring>& folders, std::function<void(std::wstring_view)> name, std::function<void()> end) {
            named = std::move(name);
            lost = std::move(end);
            query = reinterpret_cast<Query>(GetProcAddress(GetModuleHandleW(L"ntdll.dll"), "NtQueryIoCompletion"));
            ending = CreateEventW(nullptr, TRUE, FALSE, nullptr);
            port = CreateIoCompletionPort(INVALID_HANDLE_VALUE, nullptr, 0, 0);
            places = std::vector<Place>(folders.size());
            bool all = query && ending && port;
            for (std::size_t i = 0; all && i < folders.size(); ++i) {
                auto& place = places[i];
                place.folder = CreateFileW(folders[i].c_str(), FILE_LIST_DIRECTORY, FILE_SHARE_READ | FILE_SHARE_WRITE | FILE_SHARE_DELETE, nullptr,
                                           OPEN_EXISTING, FILE_FLAG_BACKUP_SEMANTICS | FILE_FLAG_OVERLAPPED, nullptr);
                all = place.folder != INVALID_HANDLE_VALUE && here(place.folder) && CreateIoCompletionPort(place.folder, port, i, 0) && ask(place);
            }
            if (all) {
                // While nobody asks, this keeps the reports from filling the buffer.
                reader = std::thread([this] { while (WaitForSingleObject(ending, 10) == WAIT_TIMEOUT) update(); });
                // The game waits for it while it holds the lock.
                SetThreadPriority(reader.native_handle(), THREAD_PRIORITY_HIGHEST);
            } else stop();
            return all;
        }
        void update() noexcept {
            LONG waiting{};
            AcquireSRWLockShared(&lock);
            const bool known = !port || (query(port, 0, &waiting, sizeof waiting, nullptr) >= 0 && !waiting);
            ReleaseSRWLockShared(&lock);
            if (known) return;
            AcquireSRWLockExclusive(&lock);
            if (port) pass();
            ReleaseSRWLockExclusive(&lock);
        }
        void stop() noexcept {
            if (ending) SetEvent(ending);
            if (reader.joinable()) reader.join();
            AcquireSRWLockExclusive(&lock);
            for (auto& place : places) if (place.asked) CancelIoEx(place.folder, &place.io);
            DWORD size;
            for (auto& place : places) {
                while (place.asked && take(INFINITE, size)) {}
                if (place.folder != INVALID_HANDLE_VALUE) CloseHandle(place.folder);
            }
            places.clear();
            if (port) CloseHandle(port);
            if (ending) CloseHandle(ending);
            port = ending = nullptr;
            ReleaseSRWLockExclusive(&lock);
        }
    };
}
