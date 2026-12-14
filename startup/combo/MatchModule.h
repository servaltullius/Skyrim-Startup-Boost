#pragma once
#include "../shaders/BlobStore.h"
#include <format>
#include <array>
#include <cstdint>
#include <span>

// Supported local builds only. A matching DLL filename or version alone is insufficient.
namespace startup::modules {
    using namespace StartupShaders;
    inline std::string sha256(View bytes) {
        std::string out;
        out.reserve(64);
        for (auto n:hash(bytes)) out+=std::format("{:02X}",n);
        return out;
    }

    inline std::uintptr_t confirmed(const wchar_t* library, std::string_view expected,
                                   std::uint32_t start, std::uint32_t length,
                                   std::string_view functionHash) {
        const auto mod=GetModuleHandleW(library);
        if (!mod) return 0;
        std::wstring path(32768,L'\0');
        const auto n=GetModuleFileNameW(mod,path.data(),static_cast<DWORD>(path.size()));
        if (!n || n>=path.size()) return 0;
        path.resize(n);
        if (sha256(read(path))!=expected) return 0;
        auto bytes=reinterpret_cast<const Byte*>(mod);
        const auto* dos=reinterpret_cast<const IMAGE_DOS_HEADER*>(bytes);
        if (dos->e_magic!=IMAGE_DOS_SIGNATURE || dos->e_lfanew<=0 || dos->e_lfanew>4096) return 0;
        const auto* pe=reinterpret_cast<const IMAGE_NT_HEADERS64*>(bytes+dos->e_lfanew);
        if (pe->Signature!=IMAGE_NT_SIGNATURE || pe->FileHeader.Machine!=IMAGE_FILE_MACHINE_AMD64 ||
            start>=pe->OptionalHeader.SizeOfImage || length>pe->OptionalHeader.SizeOfImage-start) return 0;
        if (sha256(View{bytes+start,length})!=functionHash) return 0;
        return reinterpret_cast<std::uintptr_t>(mod);
    }
    inline bool directCall(std::uintptr_t site, std::uintptr_t target) {
        if (*reinterpret_cast<const Byte*>(site)!=0xe8) return false;
        std::int32_t delta{};
        std::memcpy(&delta,reinterpret_cast<const void*>(site+1),sizeof(delta));
        return site+5+delta==target;
    }
}
