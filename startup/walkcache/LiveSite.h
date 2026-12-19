#pragma once
#include "../oar/RefreshSite.h"

namespace startup::suite::LiveWalk {
    struct Site {
        std::uintptr_t first{},next{},close{},firstSlot{},nextSlot{},closeSlot{};
        explicit operator bool() const noexcept { return first!=0; }
        bool operator==(const Site&) const = default;
    };
    struct Reader : OarRefresh::Reader {
        Site find() const {
            Site site;
            for (const auto row:functions) {
                const Index p=row.BeginAddress;
                // The logger's source line can move. Keep the opcode, operands, all search edges and recursion exact.
                if (row.EndAddress!=p+0x2d3 ||
                    !shape(p,0x2d3,0x872447092f970c39ull,{0x23,0x6e,0x75,0x86,0x9e,0xc1,0xe5,0x11b,0x122,0x12d,0x17b,0x1a3,
                            0x1b1,0x1c5,0x1cf,0x1d6,0x1e8,0x1ef,0x1fb,0x23e,0x244,0x24e,0x26c,0x28a,0x2b0,0x2bf}) ||
                    relative(p+0x163)!=p || !literal(p+0x6e,"\\*")) continue;
                const auto f=relative(p+0x9e),n=relative(p+0xc1),c=relative(p+0x2b0);
                if (f!=relative(p+0x26c) || n!=relative(p+0x28a) ||
                    !constants.contains(f,8) || !constants.contains(n,8) || !constants.contains(c,8)) continue;
                if (site) return {};
                site={base+p+0x9e,base+p+0x28a,base+p+0x2b0,base+f,base+n,base+c};
            }
            return site;
        }
    };
}
