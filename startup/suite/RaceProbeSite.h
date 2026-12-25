#pragma once
#include "PluginImage.h"
#include <hde64.h>

namespace startup::suite::RaceModelProbe {
    struct Site {
        // The Clang build destroys the local separately on each branch.
        std::uintptr_t ctor{}, afterCtor{}, dtor{}, afterDtor[2]{};
        explicit operator bool() const noexcept { return ctor && dtor && ctor != dtor; }
        bool closes(std::uintptr_t from) const noexcept { return from == afterDtor[0] || from == afterDtor[1]; }
    };

    // Two earlier MSVC builds. They expand the stream's constructor and
    // destructor, which then call the game themselves, and test the model with
    // other registers. `prefix` is the register that holds "meshes\\".
    // Expression: s = resource path, l = stream, f = cleanup flag, c and d =
    // constructor and destructor, i, j, k = branches.
    // Stream: t = its vtable, b = function of the base class, y and z = Address
    // Library lookup and game module, g = release of the open file.
    // 1.5.6 keeps the game function x behind the guard u (v is one less) with
    // the thread slot i and the helpers h and e. 1.5.1 looks it up every time
    // from the IDs at i, whose last one is at j. Other names are branches.
    struct Older {
        unsigned char prefix;
        bool guarded;
        std::string_view expression,ctor,dtor;
    };
    inline constexpr Older older[]{
        // 1.5.6
        {0x05,true,"48 8D 55 .s 48 8D 4D .l E8 @c 90 83 CF 02 89 7C 24 .f 48 8B 10 48 8B C8 FF 52 08 84 C0 75 +i "
            "48 8B 43 38 48 8D 48 E8 48 85 C0 49 0F 44 CC 48 85 C9 74 +i F7 41 10 FF FF FF 00 74 +i 40 B6 01 EB +j "
            ":i 40 32 F6 :j 40 F6 C7 02 74 +k 48 8D 4D .l E8 @d :k 40 84 F6 74",
            "48 89 5C 24 10 48 89 6C 24 18 48 89 4C 24 08 56 57 41 56 48 83 EC 40 48 8B F2 48 8B F9 48 83 7A 18 0F 76 03 48 8B 32 "
            "E8 @b 90 4C 8D 35 @t 4C 89 37 33 ED 48 89 6F 20 48 89 6F 28 48 89 6F 30 8B 0D @i 65 48 8B 04 25 58 00 00 00 "
            "BA 14 00 00 00 48 8B 04 C8 8B 04 02 39 05 @u 7F +w :q 45 33 C9 45 33 C0 48 8B D6 48 8B CF FF 15 @x 90 4C 89 37 "
            "48 8B C7 48 8B 5C 24 68 48 8B 6C 24 70 48 83 C4 40 41 5E 5F 5E C3 :r 48 89 2D @x 48 8D 0D @u E8 @e EB +q "
            ":w 48 8D 0D @u E8 @h 83 3D @v FF 75 +q 48 C7 44 24 20 04 10 01 00 48 C7 44 24 28 66 15 01 00 48 C7 44 24 30 04 10 01 00 "
            "48 8D 4C 24 20 E8 @y 48 85 C0 74 +r E8 @z 48 8B A8 10 01 00 00 48 8D 4C 24 20 E8 @y 48 03 E8 EB +r CC",
            "48 89 5C 24 08 57 48 83 EC 40 48 8B F9 48 8D 05 @t 48 89 01 8B 15 @i 65 48 8B 04 25 58 00 00 00 B9 14 00 00 00 "
            "48 8B 04 D0 8B 04 01 39 05 @u 7F +w :q 48 8B CF FF 15 @x 90 48 8B 5F 20 48 85 DB 74 +n 48 8B CB E8 @g 85 C0 75 +m "
            "48 8B 03 BA 01 00 00 00 48 8B CB FF 10 :m 48 C7 47 20 00 00 00 00 :n 48 8B CF 48 8B 5C 24 50 48 83 C4 40 5F E9 @b "
            ":r 48 89 05 @x 48 8D 0D @u E8 @e EB +q :w 48 8D 0D @u E8 @h 83 3D @v FF 75 +q 48 C7 44 24 20 06 10 01 00 "
            "48 C7 44 24 28 68 15 01 00 48 C7 44 24 30 06 10 01 00 48 8D 4C 24 20 E8 @y 48 85 C0 74 +r E8 @z 48 8B 98 10 01 00 00 "
            "48 8D 4C 24 20 E8 @y 48 03 C3 EB +r CC"},
        // 1.5.1
        {0x3d,false,"48 8D 55 .s 48 8D 4D .l E8 @c 90 83 CF 02 89 7C 24 .f 48 8B 10 48 8B C8 FF 52 08 84 C0 75 +i "
            "48 8B 43 38 48 8D 48 E8 48 85 C0 49 0F 44 CD 48 85 C9 74 +i F7 41 10 FF FF FF 00 74 +i 40 B6 01 EB +j "
            ":i 40 32 F6 :j 40 F6 C7 02 74 +k 48 8D 4D .l E8 @d :k 40 84 F6 74",
            "48 89 5C 24 10 48 89 6C 24 18 48 89 4C 24 08 56 57 41 56 48 83 EC 40 4C 8B F2 48 8B F1 48 83 7A 18 0F 76 03 4C 8B 32 "
            "E8 @b 90 48 8D 2D @t 48 89 2E 33 DB 48 89 5E 20 48 89 5E 28 48 89 5E 30 0F 10 05 @i 0F 29 44 24 20 F2 0F 10 05 @j "
            "F2 0F 11 44 24 30 48 8D 4C 24 20 E8 @y 48 85 C0 74 +w E8 @z 48 8B 98 10 01 00 00 48 8D 4C 24 20 E8 @y 48 03 D8 "
            ":w 45 33 C9 45 33 C0 49 8B D6 48 8B CE FF D3 90 48 89 2E 48 8B C6 48 8B 5C 24 68 48 8B 6C 24 70 48 83 C4 40 "
            "41 5E 5F 5E C3",
            "48 89 5C 24 08 57 48 83 EC 40 48 8B F9 48 8D 05 @t 48 89 01 0F 10 05 @i 0F 29 44 24 20 F2 0F 10 05 @j "
            "F2 0F 11 44 24 30 48 8D 4C 24 20 E8 @y 48 85 C0 74 +w E8 @z 48 8B 98 10 01 00 00 48 8D 4C 24 20 E8 @y 48 03 C3 "
            ":w 48 8B CF FF D0 90 48 8B 5F 20 48 85 DB 74 +n 48 8B CB E8 @g 85 C0 75 +m 48 8B 03 BA 01 00 00 00 48 8B CB FF 10 "
            ":m 48 C7 47 20 00 00 00 00 :n 48 8B CF 48 8B 5C 24 50 48 83 C4 40 5F E9 @b"},
    };

    // Only accept the complete temporary expression in IsValidHeadPart, as
    // compiled by MSVC (RDF 1.5.1, 1.5.6 and 1.5.8) or by Clang (RDF 1.6.0). No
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
            return {base+ctor,base+p+13,base+dtor,{base+p+89,base+p+89}};
        }

        // A writable slot of this DLL, outside code and constant data.
        bool variable(Index at, Index size) const {
            return at%size==0 && at<data.size() && size<=data.size()-at &&
                !code.contains(at,1) && !constants.contains(at,1);
        }

        bool olderStream(const Older& form, Index ctor, Index dtor) const {
            Names open, close, parent, release;
            if (!functionStart(ctor,size(form.ctor)) || !functionStart(dtor,size(form.dtor)) ||
                !pattern(ctor,form.ctor,open) || !pattern(dtor,form.dtor,close) ||
                // The base class only stores its vtable and clears its fields.
                !pattern(open['b'],"48 8D 05 @t 48 89 01 33 C0 48 89 41 08 48 89 41 10 48 89 41 18 48 8B C1 C3",parent) ||
                !pattern(close['b'],"48 8D 05 @t 48 89 01 C3",parent) ||
                // One reference of the game's stream counts 0x1000.
                !pattern(close['g'],"0F 0D 49 0C 0F 1F 40 00 0F 1F 84 00 00 00 00 00 :a 8B 41 0C 90 8D 90 00 F0 FF FF "
                    "F0 0F B1 51 0C 75 +a 81 E2 00 F0 FF FF 8B C2 C3",release) ||
                open['t']!=close['t'] || open['y']!=close['y'] || open['z']!=close['z'] || open['y']==open['z'] ||
                !code.contains(open['y'],1) || !code.contains(open['z'],1)) return false;
            // Address Library IDs of the constructor and the destructor. The
            // first one is used on 1.5.97, the middle one on later games.
            const auto lists=[&](const Names& names, std::uint64_t se, std::uint64_t ae) {
                const auto ids=names['i'];
                return constants.contains(ids,24) && names['j']==ids+16 && read<std::uint64_t>(ids)==se &&
                    read<std::uint64_t>(ids+8)==ae && read<std::uint64_t>(ids+16)==se;
            };
            if (!form.guarded) {
                if (!lists(open,69636,71014) || !lists(close,69638,71016)) return false;
            } else {
                for (const auto* names:{&open,&close})
                    if ((*names)['v']+1!=(*names)['u'] || !variable((*names)['x'],8) || !variable((*names)['u'],4)) return false;
                if (open['x']==close['x'] || open['u']==close['u'] || open['i']!=close['i'] || !variable(open['i'],4) ||
                    open['h']!=close['h'] || open['e']!=close['e'] || open['h']==open['e'] ||
                    !code.contains(open['h'],1) || !code.contains(open['e'],1)) return false;
            }
            const auto table=open['t'];
            return constants.contains(table,56) &&
                is(read<std::uintptr_t>(table+8)-base,{0x48,0x83,0x79,0x20,0,0x0f,0x95,0xc0,0xc3});
        }
        Site olderExpression(const Older& form, Index p, Index end) const {
            Names names;
            if (end-p<size(form.expression) || !pattern(p,form.expression,names) || names['s']==names['l'] ||
                !olderStream(form,names['c'],names['d'])) return {};
            const auto after=base+names['k'];
            return {base+names['c'],base+p+13,base+names['d'],{after,after}};
        }

        // The same class from clang-cl. The std::string constructor is a leaf
        // that selects the inline or heap text and jumps to the initializer.
        // Both functions call the game through a pointer that a guarded block
        // at their end fills once. Every instruction is compared, and every
        // address must agree, so each call goes where that block points it.
        bool clangStream(Index ctor, Index good, Index dtor) const {
            if (!is(ctor,{0x48,0x83,0x7a,0x18,0x10,0x0f,0x82}) || !is(ctor+11,{0x48,0x8b,0x12,0xe9}) ||
                !is(good,{0x48,0x83,0x79,0x20,0,0x0f,0x95,0xc0,0xc3})) return false;
            const auto init=relative(ctor+11);
            if (init!=relative(ctor+19) || !functionStart(init,0xd4) || !functionStart(dtor,0xcf)) return false;
            // Base constructor, this vtable, then zero stream, buffer, position
            // and error. The open call receives no write or location argument.
            if (!is(init,{0x55,0x56,0x57,0x48,0x83,0xec,0x50,0x48,0x8d,0x6c,0x24,0x50,
                    0x48,0xc7,0x45,0xf8,0xfe,0xff,0xff,0xff,0x48,0x89,0xd6,0x48,0x89,0xcf,0xe8}) ||
                !is(init+0x1f,{0x48,0x8d,5}) ||
                !is(init+0x26,{0x48,0x89,7,0x48,0x8d,0x47,0x20,0x48,0x89,0x45,0xe8,0x0f,0x57,0xc0,
                    0x0f,0x11,0x47,0x20,0x48,0xc7,0x47,0x30,0,0,0,0,0x8b,5}) ||
                !is(init+0x46,{0x8b,0x0d}) ||
                !is(init+0x4c,{0x65,0x48,0x8b,0x14,0x25,0x58,0,0,0,0x48,0x8b,0x0c,0xca,0x3b,0x81,0x2c,0,0,0,
                    0x48,0x89,0x7d,0xf0,0x7f,0x1f,0x48,0x89,0xf9,0x48,0x89,0xf2,
                    0x45,0x31,0xc0,0x45,0x31,0xc9,0xff,0x15}) ||
                !is(init+0x77,{0x90,0x48,0x8b,0x45,0xf0,0x48,0x83,0xc4,0x50,0x5f,0x5e,0x5d,0xc3,0x48,0x8d,0x0d}) ||
                !is(init+0x8b,{0xe8}) || !is(init+0x90,{0x83,0x3d}) ||
                // Address Library IDs 69636 and 71014
                !is(init+0x96,{0xff,0x75,0xcc,0x48,0xc7,0x45,0xd0,4,0x10,1,0,0x48,0xc7,0x45,0xd8,0x66,0x15,1,0,
                    0x48,0xc7,0x45,0xe0,4,0x10,1,0,0x48,0x8d,0x0d}) ||
                !is(init+0xb8,{0x48,0x8d,0x55,0xd0,0xe8}) || !is(init+0xc1,{0x90,0x48,0x8d,0x0d}) ||
                !is(init+0xc9,{0xe8}) || !is(init+0xce,{0x48,0x8b,0x7d,0xf0,0xeb,0x91})) return false;
            // The destructor closes through the game, then releases the stream
            // only when the member is still set.
            if (!is(dtor,{0x55,0x56,0x57,0x48,0x83,0xec,0x40,0x48,0x8d,0x6c,0x24,0x40,
                    0x48,0xc7,0x45,0xf8,0xfe,0xff,0xff,0xff,0x48,0x89,0xce,0x48,0x8d,5}) ||
                !is(dtor+0x1e,{0x48,0x89,1,0x8b,5}) || !is(dtor+0x27,{0x8b,0x0d}) ||
                !is(dtor+0x2d,{0x65,0x48,0x8b,0x14,0x25,0x58,0,0,0,0x48,0x8b,0x0c,0xca,0x3b,0x81,0x2c,0,0,0,
                    0x7f,0x3e,0x48,0x89,0xf1,0xff,0x15}) ||
                !is(dtor+0x4b,{0x90,0x48,0x8b,0x7e,0x20,0x48,0x85,0xff,0x74,0x1a,0x48,0x89,0xf9,0xe8}) ||
                !is(dtor+0x5d,{0x90,0x85,0xc0,0x75,0x0d,0x48,0x8b,7,0x48,0x89,0xf9,0xba,1,0,0,0,0xff,0x10,
                    0x48,0x89,0xf1,0xe8}) ||
                !is(dtor+0x77,{0x90,0x48,0x83,0xc4,0x40,0x5f,0x5e,0x5d,0xc3,0x48,0x8d,0x0d}) ||
                !is(dtor+0x87,{0xe8}) || !is(dtor+0x8c,{0x83,0x3d}) ||
                // 69638 and 71016
                !is(dtor+0x92,{0xff,0x75,0xad,0x48,0xc7,0x45,0xe0,6,0x10,1,0,0x48,0xc7,0x45,0xe8,0x68,0x15,1,0,
                    0x48,0xc7,0x45,0xf0,6,0x10,1,0,0x48,0x8d,0x0d}) ||
                !is(dtor+0xb4,{0x48,0x8d,0x55,0xe0,0xe8}) || !is(dtor+0xbd,{0x90,0x48,0x8d,0x0d}) ||
                !is(dtor+0xc5,{0xe8}) || !is(dtor+0xca,{0xe9,0x73,0xff,0xff,0xff})) return false;

            // Each function has its own pointer and guard. The thread slot and
            // the three helpers of the guarded block are shared.
            struct Once { Index pointer, guard, slot, enter, resolve, leave; };
            const Once open{relative(init+0x77),relative(init+0x46),relative(init+0x4c),
                            relative(init+0x90),relative(init+0xc1),relative(init+0xce)};
            const Once close{relative(dtor+0x4b),relative(dtor+0x27),relative(dtor+0x2d),
                             relative(dtor+0x8c),relative(dtor+0xbd),relative(dtor+0xca)};
            if (open.pointer!=relative(init+0xb8) || open.guard!=relative(init+0x8b) ||
                open.guard!=relative(init+0x96)+1 || open.guard!=relative(init+0xc9) ||
                close.pointer!=relative(dtor+0xb4) || close.guard!=relative(dtor+0x87) ||
                close.guard!=relative(dtor+0x92)+1 || close.guard!=relative(dtor+0xc5) ||
                open.pointer==close.pointer || open.guard==close.guard || open.slot!=close.slot ||
                open.enter!=close.enter || open.resolve!=close.resolve || open.leave!=close.leave ||
                open.enter==open.leave || !functionStart(open.resolve,0x86) ||
                !code.contains(open.enter,1) || !code.contains(open.leave,1) ||
                !variable(open.pointer,8) || !variable(close.pointer,8) || !variable(open.guard,4) ||
                !variable(close.guard,4) || !variable(open.slot,4)) return false;

            // The base constructor only stores its own vtable and zeros its
            // fields. The base destructor does nothing. The release helper has
            // its own frame.
            const auto start=relative(init+0x1f);
            if (!is(start,{0x48,0x89,0xc8,0x48,0x8d,0x0d}) ||
                !is(start+10,{0x48,0x89,8,0x0f,0x57,0xc0,0x0f,0x11,0x40,8,0x48,0xc7,0x40,0x18,0,0,0,0,0xc3}) ||
                !is(relative(dtor+0x77),{0xc3}) || !functionStart(relative(dtor+0x5d),0x86)) return false;
            const auto table=relative(init+0x26);
            return table==relative(dtor+0x1e) && constants.contains(table,56) &&
                read<std::uintptr_t>(table+8)-base==good;
        }
        Site clangExpression(Index p, Index end) const {
            if (end-p < 57 || !is(p,{0x48,0x8d,0x4d}) || !is(p+4,{0x48,0x8d,0x75}) || data[p+3]==data[p+7] ||
                !is(p+8,{0x48,0x89,0xf2,0xe8}) || !is(p+16,{0x90,0x48,0x8d,0x4d}) || data[p+20]!=data[p+3] ||
                data[p+21]!=0xe8 ||
                !is(p+26,{0x90,0x84,0xc0,0x0f,0x85}) ||
                // Not opened: test the head part's model text, as before.
                !is(p+35,{0x48,0x8b,0x43,0x38,0x48,0x85,0xc0,0x74}) ||
                !is(p+44,{0x8b,0x78,0xf8,0x48,0x8d,0x4d}) || data[p+50]!=data[p+3] || data[p+51]!=0xe8) return {};
            const auto opened=relative(p+35);
            if (!is(p+56,{0xf7,0xc7,0xff,0xff,0xff,0,0x74}) || opened<p+64 || opened>=end || end-opened<11 ||
                p+44+data[p+43]!=opened || p+64+data[p+63]!=opened+9 ||
                !is(opened,{0x48,0x8d,0x4d}) || data[opened+3]!=data[p+3] || data[opened+4]!=0xe8 ||
                !is(opened+9,{0xb0,1})) return {};
            const auto ctor=relative(p+16), good=relative(p+26), dtor=relative(p+56);
            if (relative(opened+9)!=dtor || !clangStream(ctor,good,dtor)) return {};
            return {base+ctor,base+p+16,base+dtor,{base+p+56,base+opened+9}};
        }

        Site find() const {
            Site match{};
            for (const auto& row : functions) {
                const Index first = row.BeginAddress, end = row.EndAddress;
                if (end <= first || end-first < 89 || end-first > 16384 || !code.contains(first,end-first)) continue;
                bool method{}, message{}, clang{};
                bool prefix[std::size(older)]{};
                unsigned joined{};
                Site candidate{};
                for (Index i=first; i < end;) {
                    hde64s inst{};
                    if (!code.contains(i,16)) { candidate={}; break; }
                    const auto len=hde64_disasm(data.data()+i,&inst);
                    if (!len || (inst.flags & F_ERROR) || len > end-i) { candidate={}; break; }
                    // lea of a constant into the register that this compiler uses there
                    const auto text=[&](unsigned char rex, unsigned char reg, std::string_view value) {
                        return len==7 && is(i,{rex,0x8d,reg}) && literal(i,value);
                    };
                    // MSVC passes the prefix to one append call, except in 1.5.1,
                    // which copies it in place from another register. Clang expands the
                    // append: a call with the text and its length when the string
                    // must grow, and a copy from r14 in place.
                    for (std::size_t n=0; n<std::size(older); ++n)
                        prefix[n] |= text(0x4c,older[n].prefix,"meshes\\");
                    if (text(0x48,0x05,"meshes\\") &&
                        is(i+7,{0x48,0x89,0x44,0x24,0x20,0x48,0xc7,0x44,0x24,0x28,7,0,0,0})) joined|=1;
                    if (text(0x4c,0x35,"meshes\\")) joined|=2;
                    const bool msvcLocal=len==4 && is(i,{0x48,0x8d,0x55});
                    const bool clangLocal=joined==3 && len==4 && is(i,{0x48,0x8d,0x4d});
                    if (msvcLocal || clangLocal) {
                        Site s=clangLocal ? clangExpression(i,end) : prefix[0] ? expression(i,end) : Site{};
                        for (std::size_t n=0; msvcLocal && !s && n<std::size(older); ++n)
                            if (prefix[n]) s=olderExpression(older[n],i,end);
                        if (s) {
                            if (candidate) return {};
                            candidate=s;
                            clang=clangLocal;
                        }
                    }
                    if (candidate) {
                        // Clang omits the class keyword from __FUNCSIG__.
                        method |= clang
                            ? text(0x48,0x0d,"bool __cdecl raceswap::DataBase::IsValidHeadPart(RE::BGSHeadPart *)")
                            : text(0x48,0x05,"bool __cdecl raceswap::DataBase::IsValidHeadPart(class RE::BGSHeadPart *)");
                        message |= text(0x48,0x05,"{} is not a valid resource for {:x}!");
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

    // The game's stream constructor calls the path resolver as (name, stream,
    // writable, location) and opens the stream on zero. Follow it from its first
    // instruction. Up to that call it has no branch, so a jump there means that
    // the entry was replaced, and a match inside an operand is never seen.
    inline bool callsResolver(const std::uint8_t* open, std::uintptr_t target) {
        constexpr std::size_t length=0x103;
        // mov r9,rbx; movzx r8d,dil; lea rdx,[r15+20h]; mov rcx,rsi
        constexpr std::uint8_t arguments[]{0x4c,0x8b,0xcb,0x44,0x0f,0xb6,0xc7,0x49,0x8d,0x57,0x20,0x48,0x8b,0xce};
        // mov rcx,[r15+20h]; test eax,eax; jne
        constexpr std::uint8_t result[]{0x49,0x8b,0x4f,0x20,0x85,0xc0,0x75};
        for (std::size_t i=0; i<length;) {
            hde64s inst{};
            const std::size_t size=hde64_disasm(open+i,&inst);
            if (!size || (inst.flags & F_ERROR) || size+sizeof(result)>length-i) return false;
            const auto* next=open+i+size;
            if (inst.opcode==0xe8) {
                if (reinterpret_cast<std::uintptr_t>(next)+static_cast<std::int32_t>(inst.imm.imm32)==target)
                    return i>=sizeof(arguments) && !std::memcmp(open+i-sizeof(arguments),arguments,sizeof(arguments)) &&
                        !std::memcmp(next,result,sizeof(result));
            } else if ((inst.flags & F_RELATIVE) || inst.opcode==0xc2 || inst.opcode==0xc3 || inst.opcode==0xcc ||
                       (inst.opcode==0xff && inst.modrm_reg>=2 && inst.modrm_reg<=5)) return false;
            i+=size;
        }
        return false;
    }
}
