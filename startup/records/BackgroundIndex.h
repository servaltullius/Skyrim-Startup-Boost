#pragma once
#include "CellIndex.h"
#include <atomic>
#include <chrono>
#include <filesystem>
#include <memory>
#include <mutex>
#include <optional>
#include <thread>
#include <unordered_map>
#include <windows.h>

// One short-lived result per game launch. No forms, callbacks, logs or engine data
// may cross the worker boundary. No file system result survives a second launch.
namespace startup::records {
namespace fs = std::filesystem;

struct File {
    HANDLE h{INVALID_HANDLE_VALUE};
    File(const fs::path& path) : h(::CreateFileW(path.c_str(), GENERIC_READ,
        FILE_SHARE_READ | FILE_SHARE_WRITE | FILE_SHARE_DELETE, nullptr, OPEN_EXISTING,
        FILE_ATTRIBUTE_NORMAL | FILE_FLAG_SEQUENTIAL_SCAN, nullptr)) {}
    File(const File&) = delete;
    File& operator=(const File&) = delete;
    ~File() { if (h != INVALID_HANDLE_VALUE) ::CloseHandle(h); }
};
struct Identity {
    BY_HANDLE_FILE_INFORMATION info{};
    bool assign(HANDLE h) noexcept {
        return h && h != INVALID_HANDLE_VALUE && ::GetFileType(h) == FILE_TYPE_DISK &&
            ::GetFileInformationByHandle(h, &info) && !info.nFileSizeHigh &&
            info.nFileSizeLow >= 42 && info.nFileSizeLow < (512u << 20) &&
            !(info.dwFileAttributes & (FILE_ATTRIBUTE_DIRECTORY | FILE_ATTRIBUTE_REPARSE_POINT)) &&
            (info.nFileIndexHigh || info.nFileIndexLow);
    }
    std::uint64_t stamp() const noexcept {
        return (std::uint64_t(info.ftLastWriteTime.dwHighDateTime)<<32) | info.ftLastWriteTime.dwLowDateTime;
    }
    bool matches(HANDLE h) const noexcept {
        Identity second;
        if (!second.assign(h)) return false;
        const auto& b = second.info;
        return b.dwVolumeSerialNumber == info.dwVolumeSerialNumber &&
            b.nFileIndexHigh == info.nFileIndexHigh && b.nFileIndexLow == info.nFileIndexLow &&
            b.nFileSizeLow == info.nFileSizeLow && !::CompareFileTime(&b.ftLastWriteTime, &info.ftLastWriteTime) &&
            !::CompareFileTime(&b.ftCreationTime, &info.ftCreationTime);
    }
};
inline std::string key(std::string_view value) {
    std::string name;
    if (value.size() <= 4 || value.size() >= 260) return {};
    for (auto c : value) {
        const auto u = static_cast<unsigned char>(c);
        if (u < 32 || u >= 127 || c == '\\' || c == '/' || c == ':') return {};
        name += (c >= 'A' && c <= 'Z') ? static_cast<char>(c + 'a' - 'A') : c;
    }
    if (name.ends_with(".esm") || name.ends_with(".esp") || name.ends_with(".esl")) return name;
    return {};
}
struct Entry {
    Identity identity;
    CellIndex cells;
};
struct Collection {
    fs::path base;
    std::unordered_map<std::string, Entry> files;
    std::uint64_t scanned{}, bytes{}, count{}, skipped{}, ms{};
};
struct Pending {
    std::mutex mutex;
    std::atomic_bool consumed{};
    bool started{};
    std::unique_ptr<Collection> ready;
};
inline Pending& work() {
    // Exiting from the loading screen must not join the worker under loader lock.
    static auto* const state = new Pending;
    return *state;
}

inline void collect(const fs::path& base, Pending& pending) noexcept {
    using Timer = std::chrono::steady_clock;
    const auto start = Timer::now();
    try {
        auto set = std::make_unique<Collection>();
        set->base = base;
        std::size_t accounted{};
        for (const auto& e : fs::directory_iterator(base)) {
            if (pending.consumed.load()) return;
            const auto& path = e.path();
            const auto leaf = path.filename().wstring();
            if (leaf.size() >= 260 || leaf.size() <= 4) continue;
            bool ascii = true;
            for (auto c : leaf) if (c > 126) { ascii = false; break; }
            if (!ascii) continue;
            std::string narrow;
            narrow.reserve(leaf.size());
            for (auto c : leaf) narrow.push_back(static_cast<char>(c));
            auto filename = key(narrow);
            if (filename.empty() || e.is_symlink() || !e.is_regular_file()) continue;
            if (++set->scanned > 8192 || set->bytes >= (4ULL << 30) || accounted > (192ULL << 20)) break;
            if (set->files.contains(filename)) return; // ambiguous case folding
            File f(path);
            Entry entry;
            if (!entry.identity.assign(f.h)) { ++set->skipped; continue; }
            const auto size = entry.identity.info.nFileSizeLow;
            auto buffer = std::make_unique_for_overwrite<unsigned char[]>(size);
            DWORD pos{};
            while (pos < size && !pending.consumed.load()) {
                DWORD n{};
                const auto chunk = (std::min)(size - pos, DWORD(4u<<20));
                if (!::ReadFile(f.h, buffer.get()+pos, chunk, &n, nullptr) || n != chunk) break;
                pos += n;
            }
            set->bytes += pos;
            if (pos != size || !entry.identity.matches(f.h) ||
                !entry.cells.read({buffer.get(),size}) || !entry.identity.matches(f.h)) {
                ++set->skipped;
                continue;
            }
            decltype(entry.cells.scratch){}.swap(entry.cells.scratch);
            set->count += entry.cells.list.size();
            accounted += entry.cells.list.capacity()*sizeof(Cell)+sizeof(Entry)+filename.size();
            for (const auto& cell : entry.cells.list) accounted += cell.edid.capacity();
            set->files.emplace(std::move(filename),std::move(entry));
        }
        set->ms = std::chrono::duration_cast<std::chrono::milliseconds>(Timer::now()-start).count();
        std::scoped_lock lock(pending.mutex);
        if (!pending.consumed.load()) pending.ready = std::move(set);
    } catch (...) { /* no publication, consumer will run original code */ }
}
inline void begin() noexcept {
    try {
        auto& pending = work();
        std::scoped_lock lock(pending.mutex);
        if (pending.started || pending.consumed.load()) return;
        pending.started = true;
        const auto base = fs::absolute(L"Data");
        std::thread([base, state=&pending] { collect(base, *state); }).detach();
    } catch (...) {}
}
inline std::unique_ptr<Collection> take() noexcept {
    try {
        auto& pending = work();
        pending.consumed.store(true);
        std::scoped_lock lock(pending.mutex);
        auto set = std::move(pending.ready);
        if (set && set->base == fs::absolute(L"Data")) return set;
    } catch (...) {}
    return {};
}
}  // namespace startup::records
