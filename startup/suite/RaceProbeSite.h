#pragma once
#include "PluginImage.h"
#include <hde64.h>

namespace startup::suite::RaceModelProbe {
    struct Site {
        std::uintptr_t ctor{}, afterCtor{}, dtor{}, afterDtor{};
        explicit operator bool() const noexcept { return ctor && dtor && ctor != dtor; }
    };

    // Only accept the complete temporary expression in IsValidHeadPart. No
    // static RVA, version table, debug file or assumption about plugin order.
    // Addresses are RVAs until the final conversion. Never follow a pointer
    // outside mapped code/constant data in the same DLL.
    struct Image : PluginImage {
        // MSVC x64 std::string delegating constructor, direct destructor and
        // vtable must all refer to one BSResourceNiBinaryStream implementation.
        bool streamType(Index ctor, Index dtor) const {
            if (!code.contains(ctor,43) || !code.contains(dtor,89) ||
                !functionStart(ctor,43) || !functionStart(dtor,89) ||
                !is(ctor,{0x40,0x53,0x48,0x83,0xec,0x20,0x48,0x83,0x7a,0x18,0x0f,0x48,
                    0x8b,0xd9,0x76,3,0x48,0x8b,0x12,0xe8}) ||
                !is(ctor+24,{0x48,0x8d,5}) ||
                !is(ctor+31,{0x48,0x89,3,0x48,0x8b,0xc3,0x48,0x83,0xc4,0x20,0x5b,0xc3}) ||
                !is(dtor,{0x48,0x89,0x5c,0x24,8,0x57,0x48,0x83,0xec,0x20,0x48,0x8b,0xd9,0x48,0x8d,5}) ||
                !is(dtor+20,{0x48,0x89,1,0xe8}) ||
                !is(dtor+28,{0x90,0x48,0x8b,0x7b,0x20,0x48,0x85,0xff,0x74,0x21,0x48,0x8b,0xcf,0xe8}) ||
                !is(dtor+46,{0x85,0xc0,0x75,0x0d,0x48,0x8b,7,0xba,1,0,0,0,0x48,0x8b,0xcf,0xff,0x10,
                    0x48,0xc7,0x43,0x20,0,0,0,0,0x48,0x8b,0xcb,0x48,0x8b,0x5c,0x24,0x30,
                    0x48,0x83,0xc4,0x20,0x5f,0xe9})) return false;
            const auto table=relative(ctor+31), init=relative(ctor+24);
            // The delegated read-only initializer must zero all resource
            // fields, use this same table and have no caller-provided flags.
            if (!code.contains(init,83) || !functionStart(init,83) ||
                !is(init,{0x48,0x89,0x5c,0x24,0x10,0x48,0x89,0x4c,0x24,8,0x57,0x48,0x83,0xec,0x20,
                    0x48,0x8b,0xda,0x48,0x8b,0xf9,0xe8}) ||
                !is(init+26,{0x90,0x48,0x8d,5}) ||
                !is(init+34,{0x48,0x89,7,0x33,0xc0,0x48,0x89,0x47,0x20,0x48,0x89,0x47,0x28,
                    0x48,0x89,0x47,0x30,0x45,0x33,0xc9,0x45,0x33,0xc0,0x48,0x8b,0xd3,0x48,0x8b,0xcf,0xe8}) ||
                !is(init+68,{0x90,0x48,0x8b,0xc7,0x48,0x8b,0x5c,0x24,0x38,0x48,0x83,0xc4,0x20,0x5f,0xc3}) ||
                table != relative(init+34) || table != relative(dtor+20) || !constants.contains(table,56)) return false;
            for (auto tail : {init+26,init+68,dtor+28,dtor+46,dtor+89})
                if (!code.contains(relative(tail),1)) return false;
            // good() is exactly a non-null test on the stream member.
            return is(read<std::uintptr_t>(table+8)-base,{0x48,0x83,0x79,0x20,0,0x0f,0x95,0xc0,0xc3});
        }
        Site expression(Index p, Index end) const {
            if (end-p < 89 || !is(p,{0x48,0x8d,0x55}) || !is(p+4,{0x48,0x8d,0x4d}) ||
                data[p+3] == data[p+7] || data[p+8] != 0xe8) return {};
            // Set the cleanup flag, call virtual good() on the constructor
            // result. Both branches converge on destruction of the same local.
            // The false branch is solely the head part's empty-model test.
            if (!is(p+13,{0x90,0x41,0x83,0xce,2,0x44,0x89,0x74,0x24}) ||
                !is(p+23,{0x48,0x8b,8,0x48,0x8b,0x51,8,0x48,0x8b,0xc8,0xff,0xd2,0x84,0xc0,
                    0x75,0x21,0x48,0x8b,0x47,0x38,0x48,0x8d,0x48,0xe8,0x48,0x85,0xc0,
                    0x49,0x0f,0x44,0xcc,0x48,0x85,0xc9,0x74,0x0d,0xf7,0x41,0x10,0xff,0xff,0xff,0,
                    0x74,4,0xb3,1,0xeb,2,0x32,0xdb,0x41,0xf6,0xc6,2,0x74,9,0x48,0x8d,0x4d}) ||
                data[p+83] != data[p+7] || data[p+84] != 0xe8) return {};
            const auto ctor = relative(p+13), dtor = relative(p+89);
            if (!streamType(ctor, dtor)) return {};
            return {base+ctor,base+p+13,base+dtor,base+p+89};
        }

        Site find() const {
            Site match{};
            for (const auto& row : functions) {
                const Index first = row.BeginAddress, end = row.EndAddress;
                if (end <= first || end-first < 89 || end-first > 16384 || !code.contains(first,end-first)) continue;
                bool prefix{}, method{}, message{};
                Site candidate{};
                for (Index i=first; i < end;) {
                    hde64s inst{};
                    if (!code.contains(i,16)) { candidate={}; break; }
                    const auto len=hde64_disasm(data.data()+i,&inst);
                    if (!len || (inst.flags & F_ERROR) || len > end-i) { candidate={}; break; }
                    if (len==7 && is(i,{0x4c,0x8d,5}) && literal(i,"meshes\\")) prefix=true;
                    if (prefix && len==4 && is(i,{0x48,0x8d,0x55})) {
                        if (auto s=expression(i,end)) {
                            if (candidate) return {};
                            candidate=s;
                        }
                    }
                    if (candidate && len==7 && is(i,{0x48,0x8d,5})) {
                        method |= literal(i,"bool __cdecl raceswap::DataBase::IsValidHeadPart(class RE::BGSHeadPart *)");
                        message |= literal(i,"{} is not a valid resource for {:x}!");
                    }
                    i+=len;
                }
                if (!candidate || !method || !message) continue;
                if (match) return {};
                match=candidate;
            }
            return match;
        }
    };
}
