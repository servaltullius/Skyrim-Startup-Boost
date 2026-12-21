#pragma once
#include "../oar/RefreshSite.h"

namespace startup::suite::Images {
    struct Wheel {
        std::uintptr_t parse{},raster{},fromParse{},fromRaster{};
        explicit operator bool() const noexcept { return parse!=0; }
        bool operator==(const Wheel&) const = default;
    };
    struct Photo {
        std::uintptr_t load{},caller{},release{},move{};
        bool buttons{};
        explicit operator bool() const noexcept { return load!=0; }
        bool operator==(const Photo&) const = default;
    };
    struct Reader : OarRefresh::Reader {
        // Independent guard for the observed Photo Mode Texture::Load path.
        // Keep the call displacements in both checks. A relink is a cache miss.
        std::uintptr_t cubic(const Photo& site) const {
            if (!site || site.caller<base || site.caller-base>UINT32_MAX-0xd8) return 0;
            const Index begin=static_cast<Index>(site.caller-base);
            if (!shape(begin,0xd8,0xd0e154865d681c00ull) || !is(begin+0xd3,{0xe8})) return 0;
            const Index resize=relative(begin+0xd8);
            return functionStart(resize,0x74) && shape(resize,0x74,0xbad1921dd0fb58f2ull)
                ?base+resize:0;
        }
        Wheel wheel() const {
            Wheel result;
            for (auto row:functions) {
                const Index start=row.BeginAddress,p=start+0x318;
                if (row.EndAddress!=start+0x63b ||
                    !shape(p,0xe9,0x976e907cf5af5e62ull,{0x8,0xf,0x17,0x23,0x2e,0x3c,0x4a,0xa8,0xd2,0xe9})) continue;
                const auto parser=relative(p+0x17),raster=relative(p+0xe9);
                if (!literal(p+8,"px") || !constants.contains(relative(p+8),4) || read<float>(relative(p+8))!=96 ||
                    !constants.contains(relative(p+0xd2),4) || read<float>(relative(p+0xd2))!=1 ||
                    !functionStart(parser,0x5f) || !functionStart(raster,0x93) ||
                    !shape(parser,0x40e,0xee736764faca1b61ull,{0x25,0x41,0x4c,0x13a,0x13f,0x16d,0x177,0x182,0x1e4,0x1f6,0x216,0x246,
                        0x258,0x278,0x29f,0x2d3,0x2dc,0x304,0x30d,0x355,0x35e,0x37a,0x38e,0x397,0x3a8,0x3b5,0x3be,0x3fb}) ||
                    !shape(raster,0x3e0,0xd3dcdc48b95939f0ull,{0x23,0x86,0xcd,0xfc,0x121,0x180,0x1f4,0x203,0x216,0x23d,0x2a0,0x314,
                        0x323,0x336,0x357,0x393,0x3be})) continue;
                if (result) return {};
                result={base+parser,base+raster,base+p+0x17,base+p+0xe9};
            }
            return result;
        }
        Photo photo() const {
            Photo result;
            for (auto row:functions) {
                const Index p=row.BeginAddress;
                const bool legacy=row.EndAddress==p+0x4d3 &&
                    shape(p,0xfd,0x424bee08760c127eull,{0x2b,0x48,0x67,0xfd});
                // LoadImpl now requests FORCE_RGB | IGNORE_SRGB. Only the
                // verified empty ScratchImage construction and call matter.
                if (!legacy && (row.EndAddress<p+0xf5 ||
                    !shape(p,0xf5,0x6da815f7ac909853ull,{0x3d,0x60,0xf5}))) continue;
                const auto caller=p+(legacy?0xfd:0xf5);
                const auto wic=relative(caller);
                if (!functionStart(wic,0x617) ||
                    !shape(wic,0x617,0x09801c5ac810cfe4ull,{0x20,0x64,0x81,0xa5,0xbd,0xec,0x10f,0x12c,0x152,0x175,0x190,0x1d8,
                        0x20c,0x22f,0x24a,0x272,0x2bd,0x2d7,0x2f6,0x32e,0x337,0x35f,0x386,0x3a6,
                        0x3c1,0x3e1,0x407,0x470,0x490,0x4ba,0x4da,0x4f7,0x516,0x534,0x54f,0x56a,0x5b9,0x5d4,0x5f1,0x603})) continue;
                const auto release=relative(wic+0xbd);
                if (release!=relative(wic+0x534) || !functionStart(release,0x5a) ||
                    !shape(release,0x5a,0x71e18dae773fa450ull,{0x24,0x36})) continue;
                if (!legacy) {
                    if (result) return {};
                    result={base+wic,base+caller,base+release,0,true};
                    continue;
                }
                for (auto fn:functions) {
                    const Index m=fn.BeginAddress;
                    if (fn.EndAddress!=m+0x79 || !shape(m,0x79,0x873e1a0bebdb1eebull,{0x1a}) ||
                        relative(m+0x1a)!=release) continue;
                    if (result) return {};
                    result={base+wic,base+p+0xfd,base+release,base+m};
                }
            }
            return result;
        }
    };
}
