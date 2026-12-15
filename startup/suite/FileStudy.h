// Private Phase 3 measurement only. Include once in the diagnostic suite TU.
// Only calls from selected game modules with intact import slots are timed.
// Never read file contents or store path strings. No cache or redirected I/O.
#pragma once
#include <SKSE/IAT.h>
#include <intrin.h>
#include <atomic>
#include <fstream>

namespace file_study {
    using U64 = std::uint64_t;
    using U32 = std::uint32_t;
    struct Event {
        U64 start, finish, path, options;
        U32 tid, image, site, api, kind, error;
    };
    static_assert(sizeof(Event) == 56);
    struct Image {
        const char* name;
        std::uintptr_t base{}, limit{};
    };
    inline Image images[] = {
        {"SkyrimSE.exe"}, {"CRDW.dll"}, {"LoadAccel.dll"}, {"FasterCellLookup.dll"},
        {"CommunityShaders.dll"}, {"PGLite.dll"}, {"Modex.dll"}, {"po3_KeywordItemDistributor.dll"},
        {"po3_PhotoMode.dll"}, {"skee64.dll"}, {"EngineFixes.dll"}, {"wheeler.dll"}
    };
    constexpr U32 capacity = 2000000;
    inline Event* buffer{};
    inline std::atomic_uint count{}, writers{};
    inline std::atomic_bool active{};
    inline thread_local bool nested{};

    inline U64 clock100ns() noexcept {
        FILETIME now;
        GetSystemTimePreciseAsFileTime(&now);
        return U64(now.dwHighDateTime) << 32 | now.dwLowDateTime;
    }

    template<class C> U64 fingerprint(const C* p) noexcept {
        if (!p || !*p) return 0;
        U64 h = 14695981039346656037ull;
        for (; *p; ++p) h = (h ^ std::make_unsigned_t<C>(*p)) * 1099511628211ull;
        return h;
    }

    // Coarse suffix only. No case folding of paths for equality.
    template<class C> U32 category(const C* p) noexcept {
        if (!p) return 0;
        U32 ext = 0;
        bool suffix = false;
        for (; *p; ++p) {
            if (*p == '*' || *p == '?') return 1;
            if (*p == '\\' || *p == '/' || *p == '.') {
                suffix = *p == '.';
                ext = 0;
            } else if (suffix) {
                if (ext > 0xffff || *p < 1 || *p > 127) return 0;
                ext = (ext << 8) | (*p | 32);
            }
        }
        return ext;
    }

    template<class C, class Call, class Error>
    auto measure(void* caller, U32 api, const C* path, U64 options, Call call, Error error) noexcept {
        if (nested || !active.load()) return call();
        ++writers;
        if (!active.load()) { --writers; return call(); }
        nested = true;
        const U64 start = clock100ns();
        auto result = call();
        const auto last = GetLastError();
        const U64 finish = clock100ns();
        auto pc = reinterpret_cast<std::uintptr_t>(caller);
        U32 id = 0;
        while (id < std::size(images) && !(images[id].base <= pc && pc < images[id].limit)) ++id;
        const U32 slot = count++;
        if (slot < capacity) {
            U32 site = id < std::size(images) ? U32(pc - images[id].base) : 0;
            buffer[slot] = {start, finish, fingerprint(path), options, GetCurrentThreadId(), id, site,
                            api, category(path), U32(error(result, last))};
        }
        nested = false;
        --writers;
        SetLastError(last);
        return result;
    }

    constexpr auto handleError = [](HANDLE h, DWORD e) { return h == INVALID_HANDLE_VALUE ? (e ? e : MAXDWORD) : 0u; };
    constexpr auto boolError = [](BOOL ok, DWORD e) { return !ok ? (e ? e : MAXDWORD) : 0u; };
    constexpr auto attrError = [](DWORD v, DWORD e) { return v == INVALID_FILE_ATTRIBUTES ? (e ? e : MAXDWORD) : 0u; };
    constexpr auto crtError = [](errno_t e, DWORD) { return e; };
    inline U64 flags(DWORD access, DWORD share, DWORD mode, DWORD attr, void* security, HANDLE model) {
        U64 h = (U64(access) << 32) | attr;
        for (auto v : {share, mode, DWORD(security != nullptr), DWORD(model != nullptr)})
            h = (h ^ v) * 1099511628211ull;
        return h;
    }

#define FILE_STUDY_WRAPPERS(S, C, N) \
    HANDLE WINAPI open##S(const C* p, DWORD a, DWORD s, LPSECURITY_ATTRIBUTES q, DWORD m, DWORD f, HANDLE h) { \
        return measure(_ReturnAddress(), N, p, flags(a,s,m,f,q,h), [&]{return CreateFile##S(p,a,s,q,m,f,h);}, handleError); \
    } \
    DWORD WINAPI attr##S(const C* p) { \
        return measure(_ReturnAddress(), N+1, p, 0, [&]{return GetFileAttributes##S(p);}, attrError); \
    } \
    BOOL WINAPI info##S(const C* p, GET_FILEEX_INFO_LEVELS l, LPVOID d) { \
        return measure(_ReturnAddress(), N+2, p, l, [&]{return GetFileAttributesEx##S(p,l,d);}, boolError); \
    } \
    HANDLE WINAPI first##S(const C* p, WIN32_FIND_DATA##S* d) { \
        return measure(_ReturnAddress(), N+3, p, 0, [&]{return FindFirstFile##S(p,d);}, handleError); \
    } \
    HANDLE WINAPI search##S(const C* p, FINDEX_INFO_LEVELS l, LPVOID d, FINDEX_SEARCH_OPS op, LPVOID filter, DWORD f) { \
        return measure(_ReturnAddress(), N+4, p, (U64(f)<<32)|(U64(op)<<16)|(U64(filter!=nullptr)<<8)|l, \
                       [&]{return FindFirstFileEx##S(p,l,d,op,filter,f);}, handleError); \
    } \
    BOOL WINAPI next##S(HANDLE h, WIN32_FIND_DATA##S* d) { \
        return measure(_ReturnAddress(), N+5, static_cast<const C*>(nullptr), 0, [&]{return FindNextFile##S(h,d);}, boolError); \
    }
    FILE_STUDY_WRAPPERS(A, char, 0)
    FILE_STUDY_WRAPPERS(W, wchar_t, 6)
#undef FILE_STUDY_WRAPPERS
    errno_t safe(FILE** out, const char* p, const char* mode) {
        return measure(_ReturnAddress(), 12, p, fingerprint(mode), [&]{return fopen_s(out,p,mode);}, crtError);
    }
    errno_t wide(FILE** out, const wchar_t* p, const wchar_t* mode) {
        return measure(_ReturnAddress(), 13, p, fingerprint(mode), [&]{return _wfopen_s(out,p,mode);}, crtError);
    }
    FILE* stream(const char* p, const char* mode) {
        return measure(_ReturnAddress(), 14, p, fingerprint(mode), [&]{return fopen(p,mode);},
                       [](FILE* f, DWORD){return f ? 0 : (errno ? errno : -1);});
    }

    struct Slot {
        void** ptr;
        void* original;
        void* probe;
        bool swap(bool install) const {
            DWORD old{}, ignored{};
            if (!VirtualProtect(ptr, sizeof(void*), PAGE_READWRITE, &old)) return false;
            auto from = install ? original : probe;
            auto to = install ? probe : original;
            bool ok = InterlockedCompareExchangePointer(ptr, to, from) == from;
            return VirtualProtect(ptr, sizeof(void*), old, &ignored) && ok;
        }
    };
    inline Slot slots[std::size(images)*15]{};
    inline U32 used{};
    inline U64 began{};

    void begin() {
        buffer = new Event[capacity];
        struct Entry { const char* name; void* wrapper; };
        Entry api[] = {
            {"CreateFileA", (void*)openA}, {"GetFileAttributesA", (void*)attrA}, {"GetFileAttributesExA", (void*)infoA},
            {"FindFirstFileA", (void*)firstA}, {"FindFirstFileExA", (void*)searchA}, {"FindNextFileA", (void*)nextA},
            {"CreateFileW", (void*)openW}, {"GetFileAttributesW", (void*)attrW}, {"GetFileAttributesExW", (void*)infoW},
            {"FindFirstFileW", (void*)firstW}, {"FindFirstFileExW", (void*)searchW}, {"FindNextFileW", (void*)nextW},
            {"fopen_s", (void*)safe}, {"_wfopen_s", (void*)wide}, {"fopen", (void*)stream}
        };
        for (auto& image : images) {
            auto mod = GetModuleHandleA(image.name);
            if (!mod) continue;
            image.base = reinterpret_cast<std::uintptr_t>(mod);
            auto nt = reinterpret_cast<const IMAGE_NT_HEADERS*>(image.base + reinterpret_cast<IMAGE_DOS_HEADER*>(mod)->e_lfanew);
            image.limit = image.base + nt->OptionalHeader.SizeOfImage;
            U32 mask{}, skipped{};
            for (U32 i = 0; i < std::size(api); ++i) {
                const char* lib = i < 12 ? "KERNEL32.dll" : "api-ms-win-crt-stdio-l1-1-0.dll";
                auto slot = SKSE::GetIATPtr<void*>(reinterpret_cast<REX::W32::HMODULE>(mod), lib, api[i].name);
                if (!slot) continue;
                auto original = (void*)GetProcAddress(GetModuleHandleA(i < 12 ? lib : "ucrtbase.dll"), api[i].name);
                if (!original || original != *slot) { skipped |= 1u << i; continue; }
                Slot item{slot, original, api[i].wrapper};
                const bool ok = item.swap(true);
                if (*slot == item.probe) slots[used++] = item;
                if (ok) mask |= 1u << i; else skipped |= 1u << i;
            }
            SKSE::log::info("FILE_IMPORT image={} mask={} skipped={}", image.name, mask, skipped);
        }
        began = clock100ns();
        active = true;
    }

    void finish() {
        if (!active.exchange(false)) return;
        auto end = clock100ns();
        U32 failed{};
        for (U32 i = 0; i < used; ++i) if (!slots[i].swap(false)) ++failed;
        bool saved{};
        if (!writers.load() && count <= capacity) {
            std::ofstream out(std::filesystem::path(FILE_STUDY_ROOT) / (std::to_string(GetCurrentProcessId()) + ".bin"),
                              std::ios::binary);
            out.write(reinterpret_cast<const char*>(buffer), count * sizeof(Event));
            out.close();
            saved = out.good();
            delete[] buffer;
            buffer = nullptr;
        }
        SKSE::log::info("FILE_DONE pid={} begin={} end={} count={} slots={} failed={} saved={}",
                        GetCurrentProcessId(), began, end, count.load(), used, failed, int(saved));
    }
}
