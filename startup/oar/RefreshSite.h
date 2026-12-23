#pragma once
#include "../suite/PluginImage.h"
#include <array>

namespace startup::suite::OarRefresh {
    struct Site {
        std::uintptr_t action{}, caller{};
        bool partition{};
        explicit operator bool() const noexcept { return action && caller; }
    };

    // Match the live refresh operation, not an OAR release number or RVA.
    // Ignore link-dependent displacements, then check destinations separately.
    // The partition path has a separate guard. The two logging paths and
    // the deleter must never be taken by an eligible input.
    struct Reader : PluginImage {
        using Locks=std::array<std::uintptr_t,4>;
        static Locks kernelLocks() {
            const auto dll=GetModuleHandleW(L"kernel32.dll");
            Locks result{};
            unsigned n{};
            for (auto name:{"AcquireSRWLockShared","ReleaseSRWLockShared",
                            "AcquireSRWLockExclusive","ReleaseSRWLockExclusive"})
                result[n++]=reinterpret_cast<std::uintptr_t>(GetProcAddress(dll,name));
            return result;
        }

        bool shape(Index begin,Index size,std::uint64_t expected,
                   std::initializer_list<Index> ends={}) const noexcept {
            return shape(begin,size,expected,std::span<const Index>{ends.begin(),ends.size()});
        }
        // `ends` are the ascending ends of the 4-byte displacements to ignore.
        bool shape(Index begin,Index size,std::uint64_t expected,std::span<const Index> ends) const noexcept {
            if (!code.contains(begin,size)) return false;
            auto reloc=ends.begin();
            std::uint64_t h=14695981039346656037ull;
            for (Index n=0;n<size;++n) {
                if (reloc!=ends.end() && n==*reloc) ++reloc;
                const bool skip=reloc!=ends.end() && n+4>=*reloc;
                h=(h^(skip?0:data[begin+n]))*1099511628211ull;
            }
            return h==expected;
        }
        bool locking(Index end,std::uintptr_t expected) const {
            const auto thunk=relative(end);
            if (!expected || !is(thunk,{0x48,0xff,0x25})) return false;
            const auto slot=relative(thunk+7);
            return constants.contains(slot,8) && read<std::uintptr_t>(slot)==expected;
        }
        bool insertion(Index entry) const {
            // Compiler checks last-first <= 256 bytes, then does stable
            // insertion with a signed, descending priority comparison.
            if (!shape(entry,0x46,0x7e5a13c6d8c1ce95ull)) return false;
            const auto loop=relative(entry+0x46);
            if (!shape(loop,0xbf,0xe093a0b1642b84eeull,{0x34,0x3e,0x63,0x78,0x82,0x99})) return false;
            const auto priority=relative(loop+0x34);
            return priority==relative(loop+0x3e) && priority==relative(loop+0x78) &&
                   priority==relative(loop+0x82) &&
                   is(priority,{0x48,0x8b,0x81,8,1,0,0,0x8b,0x80,0xd8,0,0,0,0xc3});
        }
        // For a nonincreasing range, every median-of-three comparison leaves
        // the samples in place. All ties with the middle are contiguous, so
        // both scans run to their ends without any swap. Each child has at
        // most half the elements and the depth budget (initially n, then
        // floor(n/2)+floor(n/4)) stays positive until insertion sort.
        // Check both recursive edges and EVERY comparator, including in the
        // median-of-nine helper. A different sort may permute equal keys.
        bool partition(Index entry) const {
            const std::initializer_list<Index> calls{
                 0x7e,0x9c,0xa6,0xb2,0xbc,0xd8,0xe2,0xee,0xf8,0x11d,0x127,0x133,
                 0x13d,0x179,0x183,0x18f,0x19a,0x29c,0x2b8};
            const std::initializer_list<Index> comparisons{
                0x54,0x5e,0x79,0x84,0x9d,0xa7,0xc7,0xd1,0xea,0xf4,0x10b,0x115,
                0x148,0x152,0x16b,0x175,0x18c,0x196,0x1ae,0x1b9,0x1d8,0x1e2,
                0x1f7,0x202,0x22f,0x239,0x252,0x25c,0x273,0x27d};
            if (!shape(entry,0x2d6,0x7a82c0ba52433747ull,calls) ||
                relative(entry+0x46)!=entry+0x2d6) return false;
            const auto median=relative(entry+0x7e);
            if (!shape(median,0x296,0x972a8af2cbad6683ull,comparisons)) return false;
            const auto priority=relative(entry+0x2d6+0x34);
            for (auto end:calls)
                if (end!=0x7e && relative(entry+end)!=(end>=0x29c?entry:priority)) return false;
            for (auto end:comparisons)
                if (relative(median+end)!=priority) return false;
            return true;
        }
        bool action(Index p,const Locks& locks) const {
            if (!shape(p,0x128,0x08fc6f07b42cd58dull,
                    {0x3a,0x4a,0x58,0x79,0x90,0xa8,0xc6,0xd9,0x103,0x128})) return false;
            // If a flag is already true its logging path must be skipped.
            return is(p+0x128,{0x80,0x7f,0x41,0,0x75,0x69}) &&
                   is(p+0x197,{0xb0,1,0xe9,0xcd,0xfe,0xff,0xff}) &&
                   is(p+0x19e,{0x80,0x7f,0x42,0,0x75,0x69}) &&
                   is(p+0x20d,{0xb0,1,0xe9,0xa7,0xfe,0xff,0xff}) &&
                   is(relative(p+0x58),{0x48,0x8b,0x81,8,1,0,0,0x0f,0xb6,0x80,0x62,1,0,0,0xc3}) &&
                   is(relative(p+0xa8),{0x48,0x8b,0x81,8,1,0,0,0x0f,0xb6,0x80,0x70,1,0,0,0xc3}) &&
                   locking(p+0x3a,locks[0]) && locking(p+0x90,locks[0]) &&
                   locking(p+0x79,locks[1]) && locking(p+0xc6,locks[1]) &&
                   locking(p+0xd9,locks[2]) && locking(p+0x128,locks[3]) &&
                   insertion(relative(p+0x103));
        }
        Site find(const Locks& locks) const {
            Site result{};
            for (const auto& row:functions) {
                const Index p=row.BeginAddress;
                if (row.EndAddress<=p || row.EndAddress-p<0x66 ||
                    !is(p,{0x48,0x89,0x5c,0x24,8,0x57,0x48,0x83,0xec,0x70}) ||
                    !shape(p,0x66,0x271619ed4c3fc94dull,{0x11,0x23})) continue;
                const auto table=relative(p+0x23);
                if (!constants.contains(table,24)) continue;
                const auto thunk=read<std::uintptr_t>(table+16)-base;
                if (!is(thunk,{0x48,0x8b,0x12,0x48,0x83,0xc1,8,0xe9})) continue;
                const auto entry=relative(thunk+12);
                if (!action(entry,locks)) continue;
                if (result) return {};
                result={base+entry,base+p+0x59,partition(relative(entry+0x103))};
            }
            return result;
        }
    };
}
