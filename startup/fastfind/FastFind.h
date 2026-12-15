// SPDX-License-Identifier: GPL-3.0-or-later
#pragma once

#include <Windows.h>
#include <algorithm>
#include <array>
#include <atomic>
#include <cstdint>
#include <cstring>
#include <memory>
#include <mutex>
#include <new>
#include <optional>
#include <span>
#include <string>
#include <string_view>
#include <type_traits>
#include <unordered_map>
#include <utility>
#include <vector>

namespace startup::fastfind {
// SkyrimStartupFastFind.fast opts into the read-only mods\ contract. Warm's
// original opens and security/change watch cover the snapshot. No mapped or
// child source is reopened on a hit. External share-denying opens and thread
// impersonation are not emulated. Verify zero open mismatches in game with
// mode 1 before relying on that contract for a given setup.
using Rows = std::vector<WIN32_FIND_DATAW>;
using Counter = std::atomic<std::uint64_t>;

struct LastError {
    DWORD value = ::GetLastError();
    ~LastError() { ::SetLastError(value); }
};

// Keep SEH out of the frames owning locks, handles and vectors. Use an out-of-line
// CRT copy so an invalid caller buffer does not fault inside USVFS's dump handler.
inline bool copyBuffer(void* dest, const void* source, size_t bytes) noexcept {
    if (!dest || !source) return false;
    __try {
        auto* volatile copy = &std::memcpy;
        copy(dest, source, bytes);
        return true;
    } __except (GetExceptionCode() == EXCEPTION_ACCESS_VIOLATION ||
                GetExceptionCode() == EXCEPTION_IN_PAGE_ERROR
                    ? EXCEPTION_EXECUTE_HANDLER : EXCEPTION_CONTINUE_SEARCH) {
        return false;
    }
}

inline bool ascii(std::wstring_view text) noexcept {
    return std::all_of(text.begin(), text.end(), [](wchar_t c) { return c < 0x80; });
}

inline bool normalizeLink(std::wstring& path) noexcept {
    if (path.size() >= MAX_PATH) return false;
    if (path.ends_with(L'\\')) path.pop_back();
    if (path.ends_with(L"\\.")) return false;
    return path.size() > 3 && path[1] == L':' &&
           path[2] == L'\\' && !path.ends_with(L'\\') && path.find(L'\0') == path.npos;
}

inline bool splitLink(std::wstring& path, std::wstring& name) {
    if (!normalizeLink(path)) return false;
    const auto at = path.rfind(L'\\');
    if (at <= 2) return false;
    name.assign(path, at + 1);
    path.resize(at);
    return name != L"." && name != L"..";
}

inline bool supported(FINDEX_INFO_LEVELS level, FINDEX_SEARCH_OPS op, const void* filter,
                      DWORD flags) noexcept {
    return (level == FindExInfoStandard || level == FindExInfoBasic) &&
           op == FindExSearchNameMatch && !filter && !(flags & ~DWORD(FIND_FIRST_EX_LARGE_FETCH));
}

inline bool sameCwd(std::wstring_view presented, std::wstring_view physical) noexcept {
    for (auto* cwd : {&presented, &physical}) {
        while (cwd->size() > 3 && cwd->back() == L'\\') cwd->remove_suffix(1);
    }
    return presented.size() >= 3 && presented.size() == physical.size() &&
           ::CompareStringOrdinal(presented.data(), int(presented.size()),
                                  physical.data(), int(physical.size()), TRUE) == CSTR_EQUAL;
}

// Do not let a path normalizer strip a device prefix or reinterpret a drive-relative name.
template<class Char>
bool directory(const Char* input, std::wstring& path, std::wstring& virtualCwd) {
    if (!input) return false;
    path.clear();
    virtualCwd.clear();
    for (size_t i = 0; i < MAX_PATH; ++i) {
        const auto c = static_cast<std::make_unsigned_t<Char>>(input[i]);
        if (!c) break;
        if constexpr (sizeof(Char) == 1) {
            if (c >= 0x80) return false;
        }
        path.push_back(c == '/' ? L'\\' : wchar_t(c));
    }
    if (path.empty() || path.size() >= MAX_PATH || path.front() == L'\\') return false;
    if (path.size() < 2 || path[1] != L':') {
        wchar_t cwd[MAX_PATH];
        const DWORD n = ::GetCurrentDirectoryW(MAX_PATH, cwd);
        if (!n || n >= MAX_PATH) return false;
        virtualCwd.assign(cwd, n);
        if (cwd[n - 1] != L'\\') path.insert(0, 1, L'\\');
        path.insert(0, cwd, n);
    }
    if (path.size() >= MAX_PATH || path.size() < 5 ||
        !((path[0] >= L'A' && path[0] <= L'Z') || (path[0] >= L'a' && path[0] <= L'z')) ||
        path[1] != L':' || path[2] != L'\\') return false;
    const auto pos = path.rfind(L'\\');
    const auto pattern = std::wstring_view(path).substr(pos + 1);
    if (pattern != L"*" && pattern != L"*.*") return false;
    path.resize(pos);
    // Some callers append a wildcard to a directory that already ends in a separator.
    if (path.ends_with(L'\\')) path.pop_back();
    if (path.size() <= 2 || path.ends_with(L'\\') || path.find(L"\\\\") != path.npos ||
        path.find_first_of(L":*?\"<>|", 2) != path.npos) return false;
    for (size_t i = 3; i < path.size();) {
        auto end = path.find(L'\\', i);
        if (end == path.npos) end = path.size();
        const auto part = std::wstring_view(path).substr(i, end - i);
        if (part.empty() || part.back() == L'.' || part.back() == L' ') return false;
        i = end + 1;
    }
    return true;
}

// Common prefix of FILE_BOTH_DIR_INFORMATION and FILE_FULL_DIR_INFORMATION.
// The cached records need only be WCHAR-aligned, so read the prefix by copying.
struct Metadata {
    DWORD next, index;
    FILETIME creation, access, write, change;
    ULARGE_INTEGER size, allocated;
    DWORD attributes, nameBytes;
};
static_assert(sizeof(Metadata) == 64);

inline bool metadata(std::span<const std::byte> bytes, Metadata& info) noexcept {
    if (bytes.size() < sizeof(info)) return false;
    std::memcpy(&info, bytes.data(), sizeof(info));
    return info.attributes != INVALID_FILE_ATTRIBUTES &&
           !(info.attributes & FILE_ATTRIBUTE_REPARSE_POINT);
}

inline bool convert(const Metadata& info, std::wstring_view name, WIN32_FIND_DATAW& out) {
    if (name.empty() || name.size() >= MAX_PATH || name.find(L'\0') != name.npos ||
        (info.attributes & FILE_ATTRIBUTE_REPARSE_POINT)) return false;
    out = {};
    out.dwFileAttributes = info.attributes;
    out.ftCreationTime = info.creation;
    out.ftLastAccessTime = info.access;
    out.ftLastWriteTime = info.write;
    out.nFileSizeHigh = info.size.HighPart;
    out.nFileSizeLow = info.size.LowPart;
    std::copy(name.begin(), name.end(), out.cFileName);
    // DirectoryOutput::appendRenamed clears the alias even for an unchanged name.
    return true;
}

constexpr bool sessionAllowed(unsigned mode, unsigned sessionMode) noexcept {
    return (mode == 1 && (sessionMode == 1 || sessionMode == 2)) ||
           (mode == 2 && sessionMode == 2);
}

template<class Class>
constexpr bool wantDots(Class cls, std::uint64_t deadline, unsigned mode) noexcept {
    return cls == Class::FileBothDirectoryInformation && !deadline && mode != 0;
}

template<class Class>
constexpr auto buildOrder(std::uint64_t deadline, unsigned mode) noexcept {
    constexpr auto both = Class::FileBothDirectoryInformation;
    constexpr auto full = Class::FileFullDirectoryInformation;
    return wantDots(both, deadline, mode) ? std::array{both, full} : std::array{full, both};
}

// SourceDirectory owns this independently of the requested-name map.
struct Dots {
    Metadata records[2]{};
    unsigned mask{};

    bool complete() const noexcept { return mask == 3; }
    static bool queryOne(bool collectDots, size_t count) noexcept {
        return !collectDots && count == 1;
    }
    bool collect(std::wstring_view name, std::span<const std::byte> bytes) noexcept {
        if (name != L"." && name != L"..") return false;
        const auto i = name.size() - 1;
        if (metadata(bytes, records[i]) && (records[i].attributes & FILE_ATTRIBUTE_DIRECTORY))
            mask |= 1u << i;
        return true;
    }
    bool append(Rows& rows) const {
        return complete() && convert(records[0], L".", rows.emplace_back()) &&
               convert(records[1], L"..", rows.emplace_back());
    }
    template<class Reader, class Names, class Places, class Keep>
    bool scan(Reader& reader, const Names& names, const Places& places, Keep keep) {
        mask = 0;
        while (auto record = reader.next()) {
            if (record->isTruncated()) return false;
            if (!collect(record->fileNameView(), record->bytes())) {
                auto name = record->fileName();
                if (names.contains(name)) keep(std::move(name), *record);
            }
            if (complete() && places.size() == names.size()) return true;
        }
        return false;
    }
};

inline WIN32_FIND_DATAA narrow(const WIN32_FIND_DATAW& wide) noexcept {
    WIN32_FIND_DATAA out{};
    static_assert(offsetof(WIN32_FIND_DATAA, cFileName) == offsetof(WIN32_FIND_DATAW, cFileName));
    std::memcpy(&out, &wide, offsetof(WIN32_FIND_DATAA, cFileName));
    for (size_t i = 0; i < MAX_PATH && wide.cFileName[i]; ++i)
        out.cFileName[i] = static_cast<char>(wide.cFileName[i]);
    return out;
}

enum Hook : unsigned {
    NextW = 1, Close = 2, FirstW = 4, FirstA = 8, ExW = 16, ExA = 32,
    Consumers = NextW | Close
};

class Registry {
    enum class State { Empty, Live, Closing };
    struct SyntheticFind {
        std::mutex mutex;
        Rows rows;
        size_t next{};
        State state{State::Empty};
        unsigned generation{};
        unsigned freeNext{};
    };
    static constexpr size_t kArenaBytes = 4u << 20;
    static constexpr unsigned kCount = kArenaBytes / sizeof(SyntheticFind);
    static constexpr unsigned kStep = alignof(SyntheticFind);
    std::atomic<SyntheticFind*> arena{};
    std::mutex gate;
    unsigned head{}, tail{kCount - 1}, liveCount{};
    bool accepting{}, issued{}, stopped{};

    // The aligned offset within a slot is a generation tag. Retire the slot
    // before the tag wraps. A late Next/Close can never name a new enumeration.
    static HANDLE token(SyntheticFind& slot) noexcept {
        return reinterpret_cast<std::byte*>(&slot) + slot.generation * kStep;
    }
    SyntheticFind* lookup(HANDLE h) const noexcept {
        auto* base = arena.load(std::memory_order_acquire);
        const auto index = (uintptr_t(h) - uintptr_t(base)) / sizeof(SyntheticFind);
        return base && index < kCount ? base + index : nullptr;
    }
    bool allocate() noexcept {
        auto* memory = ::VirtualAlloc(nullptr, kArenaBytes, MEM_RESERVE | MEM_COMMIT, PAGE_READWRITE);
        if (!memory) return false;
        auto* base = ::new (memory) SyntheticFind[kCount];
        for (unsigned i = 0; i < kCount; ++i) base[i].freeNext = i + 1;
        arena.store(base, std::memory_order_release);
        return true;
    }
public:
    // The DLL uses a process-lifetime instance. Only local host fixtures destroy it.
    ~Registry() {
        if (auto* base = arena.load()) {
            std::destroy_n(base, kCount);
            ::VirtualFree(base, 0, MEM_RELEASE);
        }
    }
    bool isArenaPointer(HANDLE h) const noexcept {
        const auto base = uintptr_t(arena.load(std::memory_order_acquire));
        return base && uintptr_t(h) - base < kArenaBytes;
    }
    bool install(unsigned hooks) {
        std::lock_guard lock(gate);
        accepting = !stopped && (hooks & Consumers) == Consumers;
        return accepting;
    }
    bool stop(bool consumersInstalled = false) {
        std::lock_guard lock(gate);
        stopped = true;
        accepting = false;
        // Never unpatch a pinned consumer, even before the first issuance.
        return consumersInstalled || liveCount > 0 || issued;
    }
    static bool retain(bool keep, std::string_view name) noexcept {
        return keep && (name == "FindNextFileW" || name == "FindClose");
    }
    unsigned live() {
        std::lock_guard lock(gate);
        return liveCount;
    }
    // nullopt asks the caller to fall back without having touched its output.
    template<class Data>
    std::optional<HANDLE> first(Rows& rows, Data* out) {
        LastError error;
        if (!out) return {};
        std::lock_guard lock(gate);
        if (!accepting) return {};
        if (rows.empty()) {
            error.value = ERROR_FILE_NOT_FOUND;
            return INVALID_HANDLE_VALUE;
        }
        if (head == kCount || (!arena.load() && !allocate())) return {};
        auto& slot = arena.load()[head];
        std::lock_guard use(slot.mutex);
        bool copied;
        if constexpr (std::is_same_v<Data, WIN32_FIND_DATAA>) {
            const auto data = narrow(rows.front());
            copied = copyBuffer(out, &data, sizeof(data));
        } else {
            copied = copyBuffer(out, &rows.front(), sizeof(*out));
        }
        if (!copied) {
            error.value = ERROR_NOACCESS;
            return INVALID_HANDLE_VALUE;
        }
        head = slot.freeNext;
        slot.rows.swap(rows);
        slot.next = 1;
        slot.state = State::Live;
        ++liveCount;
        issued = true;
        return token(slot);
    }
    BOOL next(HANDLE h, WIN32_FIND_DATAW* out) {
        LastError error;
        const DWORD saved = std::exchange(error.value, ERROR_INVALID_HANDLE);
        auto* slot = lookup(h);
        if (!slot) return FALSE;
        std::lock_guard use(slot->mutex);
        if (slot->state != State::Live || token(*slot) != h) return FALSE;
        if (slot->next == slot->rows.size()) {
            error.value = ERROR_NO_MORE_FILES;
            return FALSE;
        }
        if (!copyBuffer(out, &slot->rows[slot->next], sizeof(*out))) {
            error.value = ERROR_NOACCESS;
            return FALSE;
        }
        ++slot->next;
        error.value = saved;
        return TRUE;
    }
    BOOL close(HANDLE h) {
        LastError error;
        const DWORD saved = std::exchange(error.value, ERROR_INVALID_HANDLE);
        auto* slot = lookup(h);
        if (!slot) return FALSE;
        Rows released;
        bool reuse;
        {
            std::lock_guard use(slot->mutex);
            if (slot->state != State::Live || token(*slot) != h) return FALSE;
            slot->state = State::Closing;
            released.swap(slot->rows);
            reuse = ++slot->generation * kStep < sizeof(SyntheticFind);
            slot->state = State::Empty;
        }
        std::lock_guard lock(gate);
        --liveCount;
        if (reuse) {
            auto* base = arena.load();
            const auto index = static_cast<unsigned>(slot - base);
            slot->freeNext = kCount;
            if (head == kCount) head = index;
            else base[tail].freeNext = index;
            tail = index;
        }
        error.value = saved;
        return TRUE;
    }
};

inline bool sameTime(FILETIME a, FILETIME b) noexcept {
    return a.dwLowDateTime == b.dwLowDateTime && a.dwHighDateTime == b.dwHighDateTime;
}

template<class Char, size_t N>
bool sameText(const wchar_t (&expected)[N], const Char (&actual)[N]) noexcept {
    for (size_t i = 0; i < N; ++i) {
        if (expected[i] != static_cast<std::make_unsigned_t<Char>>(actual[i])) return false;
        if (expected[i] == 0) return true;
    }
    return false;
}

template<class Data>
bool sameFields(const WIN32_FIND_DATAW& expected, const Data& actual) noexcept {
    return expected.dwFileAttributes == actual.dwFileAttributes &&
           sameTime(expected.ftCreationTime, actual.ftCreationTime) &&
           sameTime(expected.ftLastWriteTime, actual.ftLastWriteTime) &&
           expected.nFileSizeHigh == actual.nFileSizeHigh &&
           expected.nFileSizeLow == actual.nFileSizeLow &&
           sameText(expected.cFileName, actual.cFileName) &&
           sameText(expected.cAlternateFileName, actual.cAlternateFileName);
}

enum class Miss : size_t {
    Arguments, Path, Ansi, Session, Tree, Deleted, Physical, Cache, Changed,
    Record, Arena, Disabled, Exception, None
};
inline constexpr std::array reasons{"args", "path", "ansi", "session", "tree", "deleted",
    "physical", "cache", "changed", "record", "arena", "disabled", "exception"};
static_assert(reasons.size() == size_t(Miss::None));

struct Stats {
    Counter requests{}, hits{}, checked{}, different{}, access{}, partial{}, next{}, close{};
    Counter pending{}, openDifferent{}, raced{};
    std::array<Counter, reasons.size()> misses{};
    std::atomic_bool disabled{}, finished{};
    using Late = void (*)(const Stats&) noexcept;
    Late late{};

    void finish(Late callback) noexcept {
        late = callback;
        finished.store(true);
    }
    void notifyLate() const noexcept {
        if (finished.load() && late) late(*this);
    }
    bool mismatch() noexcept {
        disabled.store(true);
        return ++different == 1;
    }
    void miss(Miss why) noexcept { ++misses[size_t(why)]; }
    std::string summary(unsigned mode, unsigned hooks, bool ansi) const {
        std::string row = "mode=" + std::to_string(mode);
        const auto add = [&](const char* key, std::uint64_t n) {
            row += " ";
            row += key;
            row += "=" + std::to_string(n);
        };
        add("hooks", hooks);
        add("ansiReady", ansi);
        add("requests", requests);
        add("hits", hits);
        for (size_t i = 0; i < reasons.size(); ++i) add(reasons[i], misses[i]);
        // Detached handles are still pending through the native Close and check.
        add("pending", pending);
        add("raced", raced);
        add("checked", checked);
        add("different", different);
        add("openDifferent", openDifferent);
        add("access", access);
        add("partial", partial);
        add("next", next);
        add("close", close);
        return row;
    }
};

// Audit observes the caller's actual enumeration. Never advance a native cursor
// for verification or treat an intentional early Close as end-of-directory.
class Audit {
public:
    struct Cursor {
        const DWORD ownerTid{::GetCurrentThreadId()};
        std::atomic_bool busy{}, dropped{}, counted{true};
        Rows rows;
        size_t index{};
        bool eof{}, failed{};
        explicit Cursor(Rows&& expected) : rows(std::move(expected)) {}
        // Only the original thread can compare rows, and only outside reentry.
        bool claim() noexcept {
            return ::GetCurrentThreadId() == ownerTid && !busy.exchange(true);
        }
        bool releasePending(Stats& stats) noexcept {
            return counted.exchange(false) && --stats.pending == 0;
        }
        void markRaced(Stats& stats) noexcept {
            if (dropped.exchange(true)) return;
            ++stats.raced;
            if (releasePending(stats)) stats.notifyLate();
        }
        template<class Data>
        bool compare(Stats& stats, bool ok, const Data* output, DWORD error) {
            ++stats.checked;
            if (!ok) {
                eof = true;
                return index == rows.size() &&
                       error == DWORD(index ? ERROR_NO_MORE_FILES : ERROR_FILE_NOT_FOUND);
            }
            if (eof || index >= rows.size()) return false;
            Data data;
            if (!copyBuffer(&data, output, sizeof(data))) return false;
            const auto& expected = rows[index++];
            if (!sameTime(expected.ftLastAccessTime, data.ftLastAccessTime)) ++stats.access;
            return sameFields(expected, data);
        }
        bool closed(Stats& stats, BOOL ok) noexcept {
            ++stats.checked;
            if (!eof && !failed) ++stats.partial;
            const bool firstMismatch = !ok && stats.mismatch();
            return releasePending(stats) || firstMismatch;
        }
    };
private:
    Stats& stats;
    std::mutex mutex;
    std::unordered_map<HANDLE, std::shared_ptr<Cursor>> pending;
public:
    explicit Audit(Stats& counts) : stats(counts) {}

    template<class Data>
    void first(Rows&& rows, HANDLE h, const Data* data, DWORD error) noexcept {
        LastError preserve;
        if (stats.disabled.load()) return;
        try {
            auto cursor = std::make_shared<Cursor>(std::move(rows));
            const bool ok = h != INVALID_HANDLE_VALUE;
            if (cursor->compare(stats, ok, data, error)) {
                if (!ok) return;
                std::lock_guard lock(mutex);
                if (pending.try_emplace(h, std::move(cursor)).second) {
                    ++stats.pending;
                    return;
                }
            } else if (!ok && !cursor->rows.empty()) {
                ++stats.openDifferent;
            }
        } catch (...) {
            stats.miss(Miss::Exception);
        }
        if (stats.mismatch()) stats.notifyLate();
    }
    std::shared_ptr<Cursor> find(HANDLE h) {
        std::lock_guard lock(mutex);
        auto it = pending.find(h);
        return it == pending.end() ? nullptr : it->second;
    }
    // Detach before the native Close can release this address. Reuse can
    // happen inside an ANSI conversion failure or without a First hook.
    std::shared_ptr<Cursor> detach(HANDLE h) {
        std::lock_guard lock(mutex);
        auto entry = pending.extract(h);
        if (!entry) return {};
        return std::move(entry.mapped());
    }
    void eraseIfSame(HANDLE h, const std::shared_ptr<Cursor>& cursor) {
        std::lock_guard lock(mutex);
        auto it = pending.find(h);
        if (it != pending.end() && it->second == cursor) pending.erase(it);
    }
};

constexpr unsigned selectMode(int audit, int fast) noexcept {
    return audit == 1 && fast == 0 ? 1u : audit == 0 && fast == 1 ? 2u : 0u;
}
inline unsigned readMode() noexcept {
    const auto file = [](LPCWSTR path) {
        const DWORD attr = ::GetFileAttributesW(path);
        if (attr == INVALID_FILE_ATTRIBUTES) {
            const auto error = ::GetLastError();
            return error == ERROR_FILE_NOT_FOUND || error == ERROR_PATH_NOT_FOUND ? 0 : -1;
        }
        return attr & (FILE_ATTRIBUTE_DIRECTORY | FILE_ATTRIBUTE_REPARSE_POINT) ? -1 : 1;
    };
    return selectMode(file(L"Data\\SKSE\\Plugins\\SkyrimStartupFastFind.audit"),
                      file(L"Data\\SKSE\\Plugins\\SkyrimStartupFastFind.fast"));
}

struct Runtime {
    Registry registry;
    Stats stats;
    Audit audit{stats};
    std::once_flag m_beginOnce;
    unsigned hooks{};
    std::atomic_uint mode{}; // Warm snapshots it from a background thread.
    std::atomic_bool ready{};
    bool ansiReady{};
    std::atomic<HANDLE> probe{};
    std::atomic<unsigned> observed{};
    alignas(std::atomic_ref<LPVOID>::required_alignment) LPVOID realFindNextFileW{};
    alignas(std::atomic_ref<LPVOID>::required_alignment) LPVOID realFindClose{};

    auto originalNext() noexcept {
        return reinterpret_cast<decltype(&::FindNextFileW)>(
            std::atomic_ref(realFindNextFileW).load(std::memory_order_acquire));
    }
    auto originalClose() noexcept {
        return reinterpret_cast<decltype(&::FindClose)>(
            std::atomic_ref(realFindClose).load(std::memory_order_acquire));
    }
    bool recordConsumer(HMODULE module, Hook bit, bool installed) noexcept {
        if (!installed || !module || module != ::GetModuleHandleW(L"kernelbase.dll")) return false;
        if ((bit == NextW && originalNext()) || (bit == Close && originalClose())) {
            hooks |= bit;
            return true;
        }
        return false;
    }

    unsigned activeMode() const noexcept {
        return ready.load(std::memory_order_acquire) ? mode.load(std::memory_order_acquire) : 0u;
    }
    bool stop() {
        return registry.stop((hooks & Consumers) != 0);
    }

    void beginOnce(unsigned (*select)() noexcept = readMode) {
        LastError preserve;
        std::call_once(m_beginOnce, [this, select] { begin(select()); });
    }

    // Only a real handle is ever passed to an unverified FindNextFileA. Run once
    // at startup, after the trampoline pool has enabled the hooks, before issuing.
    void begin(unsigned selected) {
        LastError preserve;
        ready = false;
        ansiReady = false;
        mode = selected;
        if (!mode || (hooks & Consumers) != Consumers) return;
        WIN32_FIND_DATAW w{};
        WIN32_FIND_DATAA a{};
        HANDLE h = ::FindFirstFileW(L"*", &w);
        if (h == INVALID_HANDLE_VALUE) return;
        probe.store(h);
        ::FindNextFileA(h, &a);
        ansiReady = (observed.exchange(0) & NextW) != 0;
        ::FindNextFileW(h, &w);
        const BOOL closed = ::FindClose(h);
        probe.store(nullptr);
        if (!closed || observed.load() != Consumers) {
            ansiReady = false;
            return;
        }
        ready = registry.install(hooks);
    }

    template<class Real>
    BOOL next(HANDLE h, WIN32_FIND_DATAW* output, Real real) {
        if (registry.isArenaPointer(h)) {
            ++stats.next;
            return registry.next(h, output);
        }
        if (h && h == probe.load()) observed.fetch_or(NextW);
        if (!stats.pending.load()) return real();
        LastError error;
        auto cursor = audit.find(h);
        const bool inspect = cursor && cursor->claim();
        if (cursor && !inspect) {
            audit.eraseIfSame(h, cursor);
            cursor->markRaced(stats);
        }
        ::SetLastError(error.value);
        const BOOL ok = real();
        error.value = ::GetLastError();
        if (inspect) {
            if (!cursor->dropped.load() && !cursor->failed &&
                !cursor->compare(stats, ok != FALSE, output, error.value) && !cursor->dropped.load()) {
                cursor->failed = true;
                if (stats.mismatch()) stats.notifyLate();
            }
            cursor->busy.store(false);
        }
        return ok;
    }
    template<class Real>
    BOOL close(HANDLE h, Real real) {
        if (registry.isArenaPointer(h)) {
            ++stats.close;
            return registry.close(h);
        }
        if (h && h == probe.load()) observed.fetch_or(Close);
        if (!stats.pending.load()) return real();
        LastError error;
        auto cursor = audit.detach(h);
        // Native Close can invalidate h before it returns to this hook.
        const bool inspect = cursor && cursor->claim();
        if (cursor && !inspect) cursor->markRaced(stats);
        ::SetLastError(error.value);
        const BOOL ok = real();
        error.value = ::GetLastError();
        if (inspect && !cursor->dropped.load() && cursor->closed(stats, ok)) stats.notifyLate();
        return ok;
    }
};

// A request lives inside the First hook's SEARCH_FILES context. nullopt keeps
// the original path, including ExW's parent retry. Only the final result is audited.
struct Attempt {
    Runtime& runtime;
    std::optional<Rows> expected{};

    template<class Char, class Data, class Build>
    std::optional<HANDLE> first(bool owner, const Char* input, FINDEX_INFO_LEVELS level,
                                Data* out, FINDEX_SEARCH_OPS op, const void* filter,
                                DWORD flags, Build build) noexcept {
        if (!owner || !runtime.mode) return {};
        LastError error;
        auto& stats = runtime.stats;
        ++stats.requests;
        auto fallback = [&](Miss why) -> std::optional<HANDLE> {
            stats.miss(why);
            return {};
        };
        if (!runtime.ready || stats.disabled.load()) return fallback(Miss::Disabled);
        if (!out || !supported(level, op, filter, flags)) return fallback(Miss::Arguments);
        constexpr bool ansi = std::is_same_v<Char, char>;
        if (ansi && !runtime.ansiReady) return fallback(Miss::Ansi);
        try {
            std::wstring path, virtualCwd;
            if (!directory(input, path, virtualCwd)) return fallback(Miss::Path);
            Rows rows;
            const Miss reason = build(path, virtualCwd, rows);
            if (reason != Miss::None) return fallback(reason);
            if (ansi) {
                for (const auto& row : rows)
                    if (!ascii(row.cFileName) || !ascii(row.cAlternateFileName))
                        return fallback(Miss::Ansi);
            }
            if (stats.disabled.load()) return fallback(Miss::Disabled);
            if (runtime.mode == 1) {
                expected.emplace(std::move(rows));
                ++stats.hits;
                return {};
            }
            ::SetLastError(error.value);
            auto result = runtime.registry.first(rows, out);
            if (!result) return fallback(Miss::Arena);
            error.value = ::GetLastError();
            if (*result == INVALID_HANDLE_VALUE && error.value == ERROR_NOACCESS)
                stats.miss(Miss::Arguments);
            else ++stats.hits;
            return result;
        } catch (...) {
            return fallback(Miss::Exception);
        }
    }
    template<class Data>
    void observe(HANDLE handle, const Data* out, DWORD error) noexcept {
        if (expected) runtime.audit.first(std::move(*expected), handle, out, error);
    }
};

// Shared across all hook translation units, including calls after VFS disconnect.
inline Runtime& runtime = *new Runtime;
} // namespace startup::fastfind
