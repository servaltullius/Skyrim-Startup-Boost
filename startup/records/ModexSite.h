#pragma once
#include "../oar/RefreshSite.h"
#include "../suite/CallGraph.h"

namespace startup::suite::ModexCells {
    struct Site {
        std::uintptr_t cache{}, seek{}, insert{}, assign{}, release{}, runtime{}, first{}, second{};
        // The hook return addresses belong to the verified cache ABI.
        std::uintptr_t seekReturn{}, insertReturn{};
        explicit operator bool() const noexcept { return cache!=0; }
        bool operator==(const Site&) const = default;
    };

    // Locate the two calls in GenerateCellList by the unwind table and code
    // shape. Mask link-dependent displacements, then verify the ABI and
    // destinations used by the adapter. Never fall back to an RVA.
    struct Reader : OarRefresh::Reader {
        // The plugin's own strings must come from the shared C runtime.
        bool heaps(Index allocate,Index release) const noexcept {
            const auto crt=GetModuleHandleW(L"ucrtbase.dll");
            return crt && read<FARPROC>(allocate)==GetProcAddress(crt,"malloc") &&
                   read<FARPROC>(release)==GetProcAddress(crt,"free");
        }
        // A prepared file replaces the whole loop that reads its cells. The
        // allocator, the text and the map are compared below. These are the
        // other calls: clear the text, sub-record type, its data, the next
        // sub-record, the text's length, its copy and the next cell. The ones
        // into the game name their function by Address Library ID.
        bool reads(std::initializer_list<Index> ends,std::uint64_t expected) const noexcept {
            Index starts[7];
            if (ends.size()!=std::size(starts)) return false;
            std::ranges::transform(ends,starts,[&](Index end) { return relative(end); });
            return CallGraph::hash(*this,std::span(starts,ends.size()),false)==expected;
        }
        // The two blocks that call the cache and pass its count to one consumer.
        struct Block { Index size,call; std::uint64_t hash; };
        std::array<Index,2> callers(Index cache,const Block& block) const noexcept {
            Index first{},second{},owner{},consumer{};
            for (const auto& caller:functions) {
                if (caller.EndAddress<caller.BeginAddress || !code.contains(caller.BeginAddress,
                    caller.EndAddress-caller.BeginAddress)) continue;
                for (Index i=caller.BeginAddress;i+block.size<=caller.EndAddress;++i) {
                    if (data[i+block.call-5]!=0xe8 || relative(i+block.call)!=cache ||
                        !shape(i,block.size,block.hash,{block.call,block.size})) continue;
                    if (!first) {
                        first=i+block.call;
                        owner=caller.BeginAddress;
                        consumer=relative(i+block.size);
                    } else if (second || first>=i || owner!=caller.BeginAddress ||
                               consumer!=relative(i+block.size)) return {};
                    else second=i+block.call;
                }
            }
            if (!second || !code.contains(consumer,1)) return {};
            return {first,second};
        }
        // 3.0.0 comes from another compiler version. It copies the plugin name
        // in place, so only the editor ID uses the string constructor.
        Site early(bool live) const noexcept {
            Site result;
            for (const auto& row: functions) {
                const Index p=row.BeginAddress;
                if (row.EndAddress!=p+0x62e || !is(p+0x240,{0x81,0xbb,0x84,2,0,0,0x43,0x45,0x4c,0x4c}) ||
                    !shape(p,0x62e,0x298997038e935233ull,{0x2e,0x57,0x66,0xa5,0xc4,0xef,0xf4,0xfb,0x117,0x123,
                        0x165,0x1ad,0x1b3,0x1b9,0x1eb,0x1f6,0x200,0x220,0x22f,0x23f,0x25e,0x273,0x27e,0x298,
                        0x2a7,0x2be,0x2d9,0x2e8,0x35a,0x375,0x38e,0x3ca,0x40e,0x418,0x42a,0x439,0x48f,0x4ba,
                        0x4bf,0x4c6,0x4e2,0x4ee,0x530,0x57c,0x596,0x59c,0x5a2,0x5ea,0x5f3,0x605,0x62d})) continue;
                const auto seek=relative(p+0x418),insert=relative(p+0x38e),runtime=relative(p+0x25e);
                const auto assign=relative(p+0x2e8),release=relative(p+0x3ca),empty=relative(p+0x2be);
                const auto alloc=relative(assign+0x77);
                if (!reads({p+0x273,p+0x27e,p+0x298,p+0x2a7,p+0x2d9,p+0x375,p+0x418},0xbf2b5e84cde777e3ull) ||
                    !constants.contains(empty,1) || data[empty] || !functionStart(seek,0xc0) ||
                    !shape(seek,0xc0,0xc7940e38ae7e7ec3ull,{0x1c,0x37,0x40,0x60,0x67,0x6c,0x75,0x7a,0x80,0x9f,0xa9,0xba}) ||
                    !functionStart(insert,0x2ef) ||
                    !shape(insert,0x2ef,0x25d5cc33734bdab7ull,{0xfc,0x1e7,0x1f1,0x24c,0x2e9,0x2ee}) ||
                    !shape(runtime,0x5e,0x108ca1027bc633f2ull) ||
                    !shape(assign,0xb7,0x5f577f7b5023ea12ull,{0x48,0x77,0x93,0xb7}) || assign!=relative(p+0x22f) ||
                    relative(assign+0x48)!=relative(assign+0x93) || relative(assign+0x48)!=relative(p+0x375) ||
                    !functionStart(alloc,0x66) || !shape(alloc,0x66,0x95fdcff036c69fb1ull,{0x2a,0x45,0x60,0x65}) ||
                    alloc!=relative(p+0x35a) || relative(alloc+0x2a)!=relative(alloc+0x60) ||
                    release!=relative(p+0x40e) || release!=relative(p+0x5f3) ||
                    !is(release,{0xe9}) || !is(relative(release+5),{0xe9})) continue;
                const auto create=relative(alloc+0x2a),destroy=relative(relative(release+5)+5);
                if (!functionStart(create,0x3c) || !shape(create,0x3c,0x5f540ba99066ab8dull,{0x13,0x1f,0x35,0x3b}) ||
                    create!=relative(insert+0xfc) ||
                    !is(destroy,{0xff,0x25}) || !is(relative(create+0x1f),{0xff,0x25})) continue;
                const auto heap=relative(relative(create+0x1f)+6),freeSlot=relative(destroy+6);
                if (!constants.contains(heap,8) || !constants.contains(freeSlot,8) || (live && !heaps(heap,freeSlot))) continue;
                const auto [first,second]=callers(p,{0x25,0xf,0x6a361b254b7c05b9ull});
                if (!second) continue;
                if (result) return {};
                result={base+p,base+seek,base+insert,base+assign,base+release,base+runtime,
                        base+first,base+second,base+p+0x418,base+p+0x38e};
            }
            return result;
        }
        // Current Modex emits two identical call/consumer blocks. The code
        // before, between and after them (UI, logging, loop setup) can move.
        // Require a unique pair in one unwind row and verify every adapter
        // entry including the allocator. Never infer ownership from a name.
        Site current(bool live) const noexcept {
            Site result;
            for (const auto& row: functions) {
                const Index p=row.BeginAddress;
                if (row.EndAddress!=p+0x6be || !is(p+0x290,{0x81,0xbf,0x84,2,0,0,0x43,0x45,0x4c,0x4c}) ||
                    !shape(p,0x6be,0x1ce34292570c38e8ull,{0x26,0x4a,0xe2,0xfb,0x120,0x127,0x138,0x154,0x15e,
                        0x17f,0x1bb,0x1c1,0x1f0,0x1fb,0x205,0x233,0x23e,0x248,0x26b,0x27b,0x2ae,0x2c3,
                        0x2ce,0x2e8,0x2f7,0x30e,0x32b,0x33a,0x3ce,0x3f0,0x40b,0x424,0x460,0x4ab,0x4b5,
                        0x4c7,0x565,0x57e,0x5a3,0x5aa,0x5bf,0x5db,0x5e5,0x606,0x63e,0x644,0x677,0x689,0x6b7,0x6bd})) continue;
                const auto seek=relative(p+0x4b5),insert=relative(p+0x424),runtime=relative(p+0x2ae);
                const auto assign=relative(p+0x33a),release=relative(p+0x460),empty=relative(p+0x30e);
                if (!reads({p+0x2c3,p+0x2ce,p+0x2e8,p+0x2f7,p+0x32b,p+0x40b,p+0x4b5},0xa8c0b7511419985full) ||
                    !constants.contains(empty,1) || data[empty] || !functionStart(seek,0x94) ||
                    !shape(seek,0x94,0xc85b4acb476b08bbull,{0x17,0x32,0x3b,0x55,0x5a,0x60,0x7f,0x86,0x8d,0x92}) ||
                    !functionStart(insert,0x2e0) ||
                    !shape(insert,0x2e0,0xdae2f31f7b62f686ull,{0xea,0x1d5,0x1df,0x237,0x2da,0x2df}) ||
                    !shape(runtime,0x5e,0x108ca1027bc633f2ull) ||
                    !shape(assign,0xf6,0xd241249becfb7812ull,{0x3d,0x70,0xc1,0xdd,0xf5}) ||
                    assign!=relative(p+0x27b) || release!=relative(p+0x4ab) ||
                    !is(release,{0xe9}) || !is(relative(release+5),{0xe9})) continue;
                const auto destroy=relative(relative(release+5)+5),alloc=relative(assign+0xc1);
                if (!is(destroy,{0xff,0x25}) || !functionStart(alloc,0x44) ||
                    !shape(alloc,0x44,0x8d5f18b30b9610daull,{0xe,0x1b,0x27,0x3d,0x43}) ||
                    alloc!=relative(assign+0x70) || alloc!=relative(p+0x3ce) || alloc!=relative(p+0x3f0) ||
                    relative(alloc+0xe)!=relative(alloc+0x27) ||
                    relative(assign+0x3d)!=relative(assign+0xdd) || relative(assign+0xdd)!=relative(p+0x40b) ||
                    !is(relative(alloc+0xe),{0xff,0x25})) continue;
                const auto heap=relative(relative(alloc+0xe)+6),freeSlot=relative(destroy+6);
                if (!constants.contains(heap,8) || !constants.contains(freeSlot,8)) continue;
                if (live && !heaps(heap,freeSlot)) continue;
                const auto [first,second]=callers(p,{0x2a,0x14,0xf4ea735081b36461ull});
                if (!second) continue;
                if (result) return {};
                result={base+p,base+seek,base+insert,base+assign,base+release,base+runtime,
                        base+first,base+second,base+p+0x4b5,base+p+0x424};
            }
            return result;
        }

        Site find(bool live=true) const noexcept {
            Site result;
            for (const auto& row: functions) {
                const Index p=row.BeginAddress;
                // Match through both cache calls and their immediate consumers.
                // Changes to later UI/report code cannot change the ABI of the
                // cache function, which is still verified in full below.
                if (row.EndAddress<p+0x257 || !shape(p,0x257,0x4529bc9586f05ee1ull,{0x23,0x47,0x53,0x5a,0x6b,0x72,0x8e,0x9f,0xd5,0xdc,0xfe,0x13d,
                        0x146,0x14c,0x171,0x177,0x1b0,0x1c6,0x1d6,0x1dc,0x201,0x207,0x241,0x257})) continue;
                const auto cache=relative(p+0x1b0);
                if (cache!=relative(p+0x241) || !functionStart(cache,0x6ee) ||
                    !shape(cache,0x6ee,0x591fc1176f1dcc98ull,{0x26,0x4b,0xe2,0xfb,0x121,0x126,0x12d,0x149,0x15a,0x18f,0x1cb,0x1d1,
                        0x200,0x20b,0x215,0x243,0x24e,0x258,0x27b,0x28b,0x2be,0x2d3,0x2de,0x2f8,
                        0x307,0x31e,0x33b,0x34a,0x3ec,0x40b,0x426,0x440,0x47c,0x4c7,0x4d1,0x4e3,
                        0x585,0x59e,0x5c4,0x5c9,0x5d0,0x5ec,0x5fd,0x636,0x66e,0x674,0x6a7,0x6b9,
                        0x6e7,0x6ed})) continue;
                const auto seek=relative(cache+0x4d1), insert=relative(cache+0x440);
                const auto assign=relative(cache+0x34a), release=relative(cache+0x47c);
                const auto runtime=relative(cache+0x2be), empty=relative(cache+0x31e);
                if (!reads({cache+0x2d3,cache+0x2de,cache+0x2f8,cache+0x307,cache+0x33b,cache+0x426,cache+0x4d1},0x3a494f0163ecb26aull) ||
                    !constants.contains(empty,1) || data[empty] ||
                    !functionStart(seek,0xc0) || !shape(seek,0xc0,0xc7940e38ae7e7ec3ull,{0x1c,0x37,0x40,0x60,0x67,0x6c,0x75,0x7a,0x80,0x9f,0xa9,0xba}) ||
                    !functionStart(insert,0x2dd) || !shape(insert,0x2dd,0xf0cd0ac189acd6efull,{0xea,0x1d5,0x1df,0x237,0x2d7,0x2dc}) ||
                    !shape(runtime,0x5e,0x108ca1027bc633f2ull,{}) ||
                    !shape(assign,0xf3,0x2b4df90022c6906aull,{0x3d,0x6f,0xbe,0xda,0xf2}) ||
                    assign!=relative(cache+0x28b) || release!=relative(cache+0x4c7) ||
                    !is(release,{0xe9}) || !is(relative(release+5),{0xe9})) continue;
                const auto destroy=relative(relative(release+5)+5);
                if (!is(destroy,{0xff,0x25}) || !constants.contains(relative(destroy+6),8)) continue;
                const auto alloc=relative(assign+0xbe);
                if (!shape(alloc,0x3c,0x5f540ba99066ab8dull,{0x13,0x1f,0x35,0x3b}) || alloc!=relative(assign+0x6f) ||
                    alloc!=relative(cache+0x3ec) || alloc!=relative(cache+0x40b) ||
                    relative(assign+0x3d)!=relative(assign+0xda) || relative(assign+0xda)!=relative(cache+0x426) ||
                    !is(relative(alloc+0x1f),{0xff,0x25})) continue;
                const auto heap=relative(relative(alloc+0x1f)+6);
                if (!constants.contains(heap,8) || (live && !heaps(heap,relative(destroy+6)))) continue;
                if (result) return {};
                result={base+cache,base+seek,base+insert,base+assign,base+release,base+runtime,
                        base+p+0x1b0,base+p+0x241,base+cache+0x4d1,base+cache+0x440};
            }
            if (!result) result=current(live);
            return result ? result : early(live);
        }
    };
}
