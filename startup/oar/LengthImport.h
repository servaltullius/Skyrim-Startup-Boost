#pragma once
#include <Windows.h>
#include <cstdint>
#include <cstring>
#include <string_view>

namespace startup::suite::OarStringLength {
    struct Import {
        void** slot{};
        const char* provider{};
    };

    // Some CommonLib builds match a function name under a differently
    // sized DLL name. Require a single named, ordinary CRT import. A missing
    // original thunk table or a second provider is not a match.
    enum class Symbol { Length, Compare };
    inline Import crtImport(HMODULE module, Symbol symbol) noexcept {
        const bool compare = symbol == Symbol::Compare;
        const char* name = compare ? "memcmp" : "strlen";
        const auto base = reinterpret_cast<std::uintptr_t>(module);
        const auto view = [base](std::uint64_t offset, std::size_t size) -> const void* {
            if (!offset || offset > UINT32_MAX || offset > UINTPTR_MAX - base) return nullptr;
            const auto p = reinterpret_cast<const void*>(base + offset);
            MEMORY_BASIC_INFORMATION info{};
            if (VirtualQuery(p, &info, sizeof(info)) != sizeof(info) ||
                reinterpret_cast<std::uintptr_t>(info.AllocationBase) != base ||
                info.State != MEM_COMMIT || (info.Protect & (PAGE_GUARD | PAGE_NOACCESS))) return nullptr;
            const auto delta = base + offset - reinterpret_cast<std::uintptr_t>(info.BaseAddress);
            return delta < info.RegionSize && size <= info.RegionSize - delta ? p : nullptr;
        };
        if (!module) return {};
        const auto dos = reinterpret_cast<const IMAGE_DOS_HEADER*>(module);
        if (dos->e_magic != IMAGE_DOS_SIGNATURE || dos->e_lfanew <= 0) return {};
        const auto nt = static_cast<const IMAGE_NT_HEADERS64*>(view(dos->e_lfanew, sizeof(IMAGE_NT_HEADERS64)));
        if (!nt || nt->Signature != IMAGE_NT_SIGNATURE || nt->OptionalHeader.Magic != IMAGE_NT_OPTIONAL_HDR64_MAGIC ||
            nt->OptionalHeader.NumberOfRvaAndSizes <= IMAGE_DIRECTORY_ENTRY_IMPORT) return {};
        const auto dir = nt->OptionalHeader.DataDirectory[IMAGE_DIRECTORY_ENTRY_IMPORT];
        if (!dir.Size || dir.Size > 4096*sizeof(IMAGE_IMPORT_DESCRIPTOR)) return {};
        const auto entries = static_cast<const IMAGE_IMPORT_DESCRIPTOR*>(view(dir.VirtualAddress, dir.Size));
        if (!entries) return {};
        Import match;
        for (std::size_t i=0; i < dir.Size / sizeof(*entries); ++i) {
            const auto& entry = entries[i];
            if (!entry.Name) return match;
            const auto named = [&](std::string_view dll) {
                const auto p = static_cast<const char*>(view(entry.Name, dll.size()+1));
                return p && !p[dll.size()] && !_strnicmp(p, dll.data(), dll.size());
            };
            const bool api = named("api-ms-win-crt-string-l1-1-0.dll");
            if (compare ? !named("vcruntime140.dll") : (!api && !named("ucrtbase.dll"))) continue;
            if (entry.TimeDateStamp || !entry.OriginalFirstThunk || !entry.FirstThunk ||
                entry.FirstThunk % alignof(void*)) return {};
            for (std::size_t j=0;; ++j) {
                if (j >= 65536) return {};
                const auto offset = j*sizeof(IMAGE_THUNK_DATA64);
                const auto thunk = view(entry.OriginalFirstThunk + offset, sizeof(IMAGE_THUNK_DATA64));
                if (!thunk) return {};
                IMAGE_THUNK_DATA64 item{};
                std::memcpy(&item, thunk, sizeof(item));
                if (!item.u1.AddressOfData) break;
                if (IMAGE_SNAP_BY_ORDINAL64(item.u1.Ordinal)) continue;
                const auto raw = static_cast<const char*>(view(item.u1.AddressOfData, sizeof(WORD)+sizeof("strlen")));
                if (!raw) return {};
                if (std::memcmp(raw+sizeof(WORD), name, sizeof("strlen"))) continue;
                if (match.slot || !view(entry.FirstThunk+offset, sizeof(void*))) return {};
                match = {reinterpret_cast<void**>(base+entry.FirstThunk+offset), compare ? "vcruntime140" : (api ? "api-set" : "ucrtbase")};
            }
        }
        return {};
    }

    inline Import lengthImport(HMODULE module) noexcept {
        return crtImport(module,Symbol::Length);
    }
}
