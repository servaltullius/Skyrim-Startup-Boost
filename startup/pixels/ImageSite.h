#pragma once
#include "../oar/RefreshSite.h"
#include "../suite/CallGraph.h"

namespace startup::suite::Images {
    struct Wheel {
        std::uintptr_t parse{},raster{},fromParse{},fromRaster{};
        bool sized{};  // The text reaches the parser through withSize.
        explicit operator bool() const noexcept { return parse!=0; }
        bool operator==(const Wheel&) const = default;
    };
    struct Photo {
        std::uintptr_t load{},caller{},release{},move{};
        bool buttons{};
        explicit operator bool() const noexcept { return load!=0; }
        bool operator==(const Photo&) const = default;
    };
    // The 4K to QHD conversion that follows the decoder.
    struct Cubic {
        std::uintptr_t resize{},from{};
        explicit operator bool() const noexcept { return resize!=0; }
        bool operator==(const Cubic&) const = default;
    };
    struct Reader : OarRefresh::Reader {
        // A range of code, its hash, and the ends of the masked displacements.
        // Unused entries of the array stay zero.
        struct Shape {
            Index size;
            std::uint64_t hash;
            Index ends[40];
        };
        bool matches(Index at,const Shape& s) const {
            return shape(at,s.size,s.hash,std::span(s.ends,std::ranges::find(s.ends,Index{})));
        }

        // Independent guard for the observed Photo Mode Texture::Load path.
        // Keep the call displacements in both checks. A relink is a cache miss.
        Cubic cubic(const Photo& site) const {
            struct Form { Index call; std::uint64_t caller; Index first; std::uint64_t resize; };
            static constexpr Form forms[]{
                {0xd8,0xd0e154865d681c00ull,0x74,0xbad1921dd0fb58f2ull},   // 2.0.3.1
                {0xd8,0xf1acb277b2c53094ull,0x74,0xe51d935046d06f4bull},   // 2.0.2
                {0x190,0x8d0a677b70f58d3bull,0x73,0xf0da4946c58281f4ull},  // 1.9.1
                {0xd8,0x410b425997ae92b3ull,0x74,0x5a687a3001501738ull},   // 2.0.3 for 1.5.97
                {0xd8,0xc01bcf44b8b2c2f3ull,0x74,0x12f299b4a33dc686ull},   // 2.0.2 for 1.5.97
                {0x190,0x469fce2a677e0ceeull,0x73,0x022525308cb3ddffull}}; // 1.9.1 for 1.5.97
            if (!site || site.caller<base || site.caller-base>UINT32_MAX-0x190) return {};
            const Index begin=static_cast<Index>(site.caller-base);
            for (const auto& form:forms) {
                if (!shape(begin,form.call,form.caller) || !is(begin+form.call-5,{0xe8})) continue;
                const Index resize=relative(begin+form.call);
                if (functionStart(resize,form.first) && shape(resize,form.first,form.resize))
                    return {base+resize,base+begin+form.call};
            }
            return {};
        }
        // `redirects` are the calls that WheelerPixels already took over.
        Wheel wheel(std::span<const CallGraph::Redirect> redirects={}) const {
            // The owner parses the SVG text, allocates width*height*4 bytes and
            // rasterizes at scale 1. `at` is where the parse call is prepared.
            // The code ends with the raster call. A prepared icon replaces
            // both, so everything that they call has to be the known code.
            // Refined first adds a missing size to the text. It does that and
            // parses in `reader`, the function that the code at `at` calls
            // first. `dpi` and `parsed` are the ends of the resolution and of
            // the parse call, in the reader if there is one.
            struct Form {
                Index owner,at,scale;
                Shape part;
                std::uint64_t graph;
                Index dpi=0x8,parsed=0x17;
                Shape reader{};
            };
            static constexpr Form forms[]{
                // The CTD fix 1.0.1
                {0x63b,0x318,0xd2,{0xe9,0x976e907cf5af5e62ull,{0x8,0xf,0x17,0x23,0x2e,0x3c,0x4a,0xa8,0xd2,0xe9}},0x1e5915c57d54d21aull},
                // 1.2
                {0x599,0x2c1,0xd5,{0xec,0x62e88c12030278d9ull,{0x8,0xf,0x17,0x23,0x2e,0x3c,0x4a,0xab,0xd5,0xec}},0x9bfd32f661d39977ull},
                // Refined 1.3.4
                {0x1246,0xba9,0x319,{0x330,0x4af2b808536293b4ull,{0x22,0x33,0x3a,0x5b,0x69,0xac,0xb1,0xbc,0xc8,0x140,
                    0x147,0x15a,0x162,0x180,0x192,0x19b,0x1a2,0x1b2,0x1ce,0x241,0x25f,0x273,0x27b,0x280,0x29c,0x2ee,
                    0x2f3,0x319,0x330}},0x40266fb423b50584ull,0x19f,0x1ab,{0x282,0x90ac9b793a546249ull,{0x25,0x47,0x68,
                    0x80,0xb0,0xed,0x151,0x189,0x19f,0x1a6,0x1ab,0x1f6,0x1ff,0x21f,0x241,0x24c,0x256,0x268}}}};
            Wheel result;
            for (auto row:functions) for (const auto& form:forms) {
                const Index p=row.BeginAddress+form.at,end=p+form.part.size;
                if (row.EndAddress!=row.BeginAddress+form.owner || !matches(p,form.part)) continue;
                const auto text=form.reader.size?relative(p+form.part.ends[0]):p;
                if (form.reader.size && (!functionStart(text,form.reader.size) || !matches(text,form.reader))) continue;
                const auto parser=relative(text+form.parsed),raster=relative(end);
                const auto dpi=relative(text+form.dpi),scale=relative(p+form.scale);
                if (!literal(text+form.dpi,"px") || !constants.contains(dpi,4) || read<float>(dpi)!=96 ||
                    !constants.contains(scale,4) || read<float>(scale)!=1 ||
                    CallGraph::hash(*this,std::array{parser,raster},true,redirects)!=form.graph) continue;
                if (result) return {};
                result={base+parser,base+raster,base+text+form.parsed,base+end,form.reader.size!=0};
            }
            return result;
        }
        Photo photo() const {
            // The WIC loader. `releases` are the calls that free the image.
            struct Loader { Shape code; Index releases[2]; };
            static constexpr Loader loaders[]{
                // 2.0.2 to 3.0.4
                {{0x617,0x09801c5ac810cfe4ull,{0x20,0x64,0x81,0xa5,0xbd,0xec,0x10f,0x12c,0x152,0x175,0x190,0x1d8,
                    0x20c,0x22f,0x24a,0x272,0x2bd,0x2d7,0x2f6,0x32e,0x337,0x35f,0x386,0x3a6,
                    0x3c1,0x3e1,0x407,0x470,0x490,0x4ba,0x4da,0x4f7,0x516,0x534,0x54f,0x56a,0x5b9,0x5d4,0x5f1,0x603}},{0xbd,0x534}},
                // 1.9.1
                {{0x613,0x8f19c118dd585dc7ull,{0x20,0x64,0x81,0xa5,0xbd,0xec,0x10f,0x12c,0x152,0x175,0x190,0x1d8,
                    0x20c,0x22f,0x24a,0x272,0x2b8,0x2d2,0x2f1,0x329,0x332,0x359,0x380,0x3a0,
                    0x3ba,0x3da,0x400,0x469,0x489,0x4b3,0x4d3,0x4f0,0x50f,0x52d,0x548,0x563,0x5b5,0x5d0,0x5ed,0x5ff}},{0xbd,0x52d}}};
            Photo result;
            for (auto row:functions) {
                const Index p=row.BeginAddress;
                // 2.0.x, then 1.9.1
                const bool legacy=(row.EndAddress==p+0x4d3 || row.EndAddress==p+0x4a9) &&
                    shape(p,0xfd,0x424bee08760c127eull,{0x2b,0x48,0x67,0xfd});
                // LoadImpl now requests FORCE_RGB | IGNORE_SRGB. Only the
                // verified empty ScratchImage construction and call matter.
                if (!legacy && (row.EndAddress<p+0xf5 ||
                    !shape(p,0xf5,0x6da815f7ac909853ull,{0x3d,0x60,0xf5}))) continue;
                const auto caller=p+(legacy?0xfd:0xf5);
                const auto wic=relative(caller);
                const auto loader=std::ranges::find_if(loaders,[&](const Loader& l) {
                    return functionStart(wic,l.code.size) && matches(wic,l.code);
                });
                if (loader==std::end(loaders)) continue;
                const auto release=relative(wic+loader->releases[0]);
                if (release!=relative(wic+loader->releases[1]) || !functionStart(release,0x5a) ||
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
