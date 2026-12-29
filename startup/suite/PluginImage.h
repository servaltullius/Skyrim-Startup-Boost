#pragma once
#include <Windows.h>
#include <algorithm>
#include <cstdint>
#include <cstring>
#include <span>
#include <string_view>

namespace startup::suite {
    // Validate the in-process SKSE plugin before looking at code or constants.
    struct PluginImage {
        using Index = std::size_t;
        using Bytes = std::span<const unsigned char>;
        struct Region {
            Index begin{}, end{};
            bool contains(Index at, Index length) const {
                return begin && at >= begin && at < end && length <= end - at;
            }
        };
        Bytes data;
        Region code, constants;
        std::span<const RUNTIME_FUNCTION> functions;
        std::uintptr_t base;

        template<class T> T read(Index pos) const {
            T result{};
            if (pos < data.size() && sizeof(T) <= data.size() - pos)
                std::memcpy(&result, data.data() + pos, sizeof(T));
            return result;
        }
        Index relative(Index next) const {
            return next + read<std::int32_t>(next - 4);
        }
        bool is(Index pos, std::initializer_list<unsigned char> bytes) const {
            return code.contains(pos, bytes.size()) &&
                std::equal(bytes.begin(), bytes.end(), data.data() + pos);
        }
        bool literal(Index ref, std::string_view text) const {
            const auto dest = relative(ref + 7);
            return constants.contains(dest, text.size()+1) && !data[dest+text.size()] &&
                std::memcmp(data.data()+dest, text.data(), text.size()) == 0;
        }
        bool functionStart(Index pos, Index length) const {
            for (const auto& row : functions)
                if (row.BeginAddress == pos) return row.EndAddress == pos + length;
            return false;
        }

        // A readable description of compiled code. Two hex digits are a literal
        // byte and ?? is any byte. The other tokens name a value by one letter,
        // and every use of one name must agree:
        //   @x  target of a rel32      +x  target of a rel8     :x  this position
        //   =x  a disp32               .x  a signed disp8
        // Zero is never a valid value.
        struct Names {
            Index value[26]{};
            Index operator[](char name) const { return value[name-'a']; }
            bool agree(char name, Index found) {
                auto& known = value[name-'a'];
                if (!found || (known && known != found)) return false;
                known = found;
                return true;
            }
        };
        static constexpr Index size(std::string_view text) {
            Index n{};
            for (std::size_t i=0; i<text.size(); i+=3)
                n += text[i]==':' ? 0 : text[i]=='@' || text[i]=='=' ? 4 : 1;
            return n;
        }
        bool pattern(Index at, std::string_view text, Names& names) const {
            const auto digit = [](char c) { return c<='9' ? c-'0' : c-'A'+10; };
            if (!code.contains(at,size(text))) return false;
            for (std::size_t i=0; i<text.size(); i+=3) {
                const auto kind = text[i], name = text[i+1];
                switch (kind) {
                case ':': if (!names.agree(name,at)) return false; break;
                case '@': at+=4; if (!names.agree(name,relative(at))) return false; break;
                case '=': if (!names.agree(name,read<std::uint32_t>(at))) return false; at+=4; break;
                case '+': ++at; if (!names.agree(name,at+static_cast<std::int8_t>(data[at-1]))) return false; break;
                case '.': if (!names.agree(name,static_cast<Index>(static_cast<std::int8_t>(data[at])))) return false; ++at; break;
                case '?': ++at; break;
                default: if (data[at++] != digit(kind)*16+digit(name)) return false;
                }
            }
            return true;
        }

        static bool readable(const void* address, std::size_t size, HMODULE image) {
            MEMORY_BASIC_INFORMATION info;
            return readable(address,size,image,info);
        }
        // Also describes the pages around the address.
        static bool readable(const void* address, std::size_t size, HMODULE image, MEMORY_BASIC_INFORMATION& info) {
            info = {};
            if (!size || !VirtualQuery(address,&info,sizeof(info)) || info.AllocationBase != image ||
                info.State != MEM_COMMIT || info.Type != MEM_IMAGE ||
                (info.Protect & (PAGE_NOACCESS | PAGE_GUARD))) return false;
            const auto offset = reinterpret_cast<std::uintptr_t>(address) -
                                reinterpret_cast<std::uintptr_t>(info.BaseAddress);
            return offset < info.RegionSize && size <= info.RegionSize-offset;
        }

        // Any 64-bit image, the game included, without its code and constants.
        static PluginImage view(HMODULE mod) {
            if (!mod) return {};
            auto base = reinterpret_cast<const unsigned char*>(mod);
            if (!readable(base,sizeof(IMAGE_DOS_HEADER),mod)) return {};
            const auto* dos = reinterpret_cast<const IMAGE_DOS_HEADER*>(base);
            if (dos->e_magic != IMAGE_DOS_SIGNATURE || dos->e_lfanew <= 0 || dos->e_lfanew > 4096) return {};
            const auto* nt = reinterpret_cast<const IMAGE_NT_HEADERS64*>(base+dos->e_lfanew);
            if (!readable(nt,sizeof(*nt),mod) || nt->Signature != IMAGE_NT_SIGNATURE ||
                nt->FileHeader.Machine != IMAGE_FILE_MACHINE_AMD64 ||
                nt->OptionalHeader.Magic != IMAGE_NT_OPTIONAL_HDR64_MAGIC ||
                nt->FileHeader.SizeOfOptionalHeader != sizeof(IMAGE_OPTIONAL_HEADER64) ||
                nt->OptionalHeader.NumberOfRvaAndSizes <= IMAGE_DIRECTORY_ENTRY_EXCEPTION) return {};
            const auto size = nt->OptionalHeader.SizeOfImage;
            if (!size || size > 256u*1024*1024) return {};
            return {{base,size},{},{},{},reinterpret_cast<std::uintptr_t>(base)};
        }

        // The same with a few readable bytes of it as the only code. No image if they are elsewhere.
        static PluginImage around(HMODULE mod, std::uintptr_t address, Index length) {
            auto image = view(mod);
            const auto at = address - image.base;
            if (!image.base || at >= image.data.size() || length > image.data.size() - at ||
                !readable(image.data.data() + at, length, mod)) return {};
            image.code = {at, at + length};
            return image;
        }

        static PluginImage mapped(HMODULE mod) {
            auto image = view(mod);
            if (!image.base) return {};
            const auto base = image.data.data();
            const auto size = image.data.size();
            const auto* nt = reinterpret_cast<const IMAGE_NT_HEADERS64*>(base+reinterpret_cast<const IMAGE_DOS_HEADER*>(base)->e_lfanew);
            const auto sections = IMAGE_FIRST_SECTION(nt);
            const auto count = nt->FileHeader.NumberOfSections;
            if (count>96 ||
                !readable(sections,count*sizeof(*sections),mod)) return {};
            auto mapped = [&](std::size_t at, std::size_t len) {
                return at < size && len <= size-at && readable(base+at,len,mod);
            };
            const auto& dir = nt->OptionalHeader.DataDirectory[IMAGE_DIRECTORY_ENTRY_EXCEPTION];
            if (!mapped(dir.VirtualAddress,dir.Size) || dir.Size % sizeof(RUNTIME_FUNCTION)) return {};
            image.functions = {reinterpret_cast<const RUNTIME_FUNCTION*>(base+dir.VirtualAddress),dir.Size/sizeof(RUNTIME_FUNCTION)};
            for (unsigned i=0; i<count; ++i) {
                const auto& s = sections[i];
                const bool text = !std::memcmp(s.Name,".text\0\0",8);
                if (!text && std::memcmp(s.Name,".rdata\0",8)) continue;
                auto& region = text ? image.code : image.constants;
                if (region.begin || !mapped(s.VirtualAddress,s.Misc.VirtualSize) ||
                    bool(s.Characteristics & IMAGE_SCN_MEM_EXECUTE)!=text ||
                    (s.Characteristics & IMAGE_SCN_MEM_WRITE)) return {};
                region={s.VirtualAddress,s.VirtualAddress+s.Misc.VirtualSize};
            }
            if (!image.code.begin || !image.constants.begin) return {};
            return image;
        }
    };
}
