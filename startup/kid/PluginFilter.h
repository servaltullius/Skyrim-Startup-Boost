#pragma once
#include "../oar/RefreshSite.h"

namespace startup::suite::KidFilter {
    struct Site {
        std::uintptr_t predicate{}, caller{}, criteria{};
        explicit operator bool() const noexcept { return predicate!=0; }
        bool operator==(const Site&) const = default;
    };
    struct Reader : OarRefresh::Reader {
        // Match the ANY lambda itself plus the capture construction and
        // consumers in PassFilters. Chance, traits and the ALL groups stay
        // entirely upstream. No version stamp, fixed RVA or form mutation.
        Site find() const noexcept {
            Site result;
            for (auto row:functions) {
                const Index fn=row.BeginAddress;
                if (row.EndAddress!=fn+0x368 ||
                    !shape(fn,0x368,0x32a9790e35ab0b60ull,{0x71,0xa1,0x116,0x15e,0x192,0x20c,
                        0x247,0x27b,0x31b,0x349,0x34f,0x355,0x35b,0x361,0x367})) continue;
                for (auto owner:functions) {
                    if (owner.EndAddress<owner.BeginAddress ||
                        !code.contains(owner.BeginAddress,owner.EndAddress-owner.BeginAddress)) continue;
                    for (Index i=owner.BeginAddress;i+0x81<=owner.EndAddress;++i) {
                        if (data[i+0x37]!=0xe8 || relative(i+0x3c)!=fn ||
                            !shape(i,0x81,0x29e883c04bed315eull,{0x3c,0x70})) continue;
                        if (result) return {};
                        result={base+fn,base+i+0x3c};
                        // A second, independent check permits the earlier
                        // shortcut only for pass-through chance and no traits
                        // or ALL groups. Otherwise keep the lambda adapter.
                        const Index parent=owner.BeginAddress;
                        if (i==parent+0xdd && owner.EndAddress==parent+0x17c &&
                            shape(parent,0x17c,0x5ed11183b1f1a199ull,{0x14,0x24,0xa4,0xac,0xb9,0x119,0x14d,0x16b}) &&
                            constants.contains(relative(parent+0x24),4) &&
                            read<float>(relative(parent+0x24))==1.0f)
                            result.criteria=base+parent;
                    }
                }
            }
            return result;
        }
    };

    using Byte=unsigned char;
    template<class T> inline T field(const void* ptr,std::size_t at=0) noexcept {
        T value;
        std::memcpy(&value,static_cast<const Byte*>(ptr)+at,sizeof(T));
        return value;
    }

    // Only file alternatives. A group containing an EDID, partial string,
    // form, or unsupported variant goes back to KID, including exclusions.
    // Re-read every rule: no pointer cache survives a group or a load order.
    enum class Decision { native, reject, accept };
    inline Decision match(const Byte* rule,std::size_t bytes,std::uint32_t id) noexcept {
        if (!rule || !bytes || bytes%0x50 || bytes>4096*0x50) return Decision::native;
        const auto index=id>>24;
        if (bytes==0x50) {
            if (rule[0x48]!=0 || rule[0x30]!=1 || rule[9]>1) return Decision::native;
            const auto file=field<const Byte*>(rule,0x10);
            if (!file) return Decision::native;
            const bool hit=(field<std::uint32_t>(file,0x438)&0x200) ?
                (index==0xfe && ((id>>12)&0xfff)==field<std::uint16_t>(file,0x47a)) :
                index==file[0x478];
            return hit!=bool(rule[9]) ? Decision::accept : Decision::reject;
        }
        bool includes=false,positive=false,excluded=false;
        do {
            if (rule[0x48]!=0 || rule[0x30]!=1 || rule[9]>1) return Decision::native;
            const auto file=field<const Byte*>(rule,0x10);
            if (!file) return Decision::native;
            const bool hit=(field<std::uint32_t>(file,0x438)&0x200) ?
                (index==0xfe && ((id>>12)&0xfff)==field<std::uint16_t>(file,0x47a)) :
                index==file[0x478];
            includes|=!rule[9];
            positive|=hit && !rule[9];
            excluded|=hit && rule[9];
            rule+=0x50;
            bytes-=0x50;
        } while (bytes);
        return !excluded && (!includes || positive) ? Decision::accept : Decision::reject;
    }
}
