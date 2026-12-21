#pragma once
#include "../oar/RefreshSite.h"

namespace startup::suite::ModexCells {
    struct Site {
        std::uintptr_t cache{}, seek{}, insert{}, assign{}, release{}, runtime{}, first{}, second{};
        explicit operator bool() const noexcept { return cache!=0; }
        bool operator==(const Site&) const = default;
    };

    // Locate the two calls in GenerateCellList by the unwind table and code
    // shape. Mask link-dependent displacements, then verify the ABI and
    // destinations used by the adapter. Never fall back to an RVA.
    struct Reader : OarRefresh::Reader {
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
                if (!constants.contains(empty,1) || data[empty] ||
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
                    alloc!=relative(cache+0x40b) || !is(relative(alloc+0x1f),{0xff,0x25})) continue;
                const auto heap=relative(relative(alloc+0x1f)+6);
                if (!constants.contains(heap,8)) continue;
                if (live) {
                    const auto crt=GetModuleHandleW(L"ucrtbase.dll");
                    if (!crt || read<FARPROC>(heap)!=GetProcAddress(crt,"malloc") ||
                        read<FARPROC>(relative(destroy+6))!=GetProcAddress(crt,"free")) continue;
                }
                if (result) return {};
                result={base+cache,base+seek,base+insert,base+assign,base+release,base+runtime,
                        base+p+0x1b0,base+p+0x241};
            }
            return result;
        }
    };
}
