#pragma once
#include "PluginImage.h"

namespace startup::suite::compat {
    // Report the actual result, including no-use, failed verification, and
    // cleanup. PE stamp/size identify the observed build for log comparison;
    // they are never sufficient to authorize native memory access.
    struct Feature {
        const char* name;
        const wchar_t* dll;
        const char* route;
        void report(const char* reason,std::uint64_t checked=0,std::uint64_t used=0,
                    std::uint64_t different=0,bool unsafe=false) const {
            const auto h=GetModuleHandleW(dll);
            const auto img=PluginImage::mapped(h);
            const auto stamp=img.base ? img.read<DWORD>(img.read<DWORD>(offsetof(IMAGE_DOS_HEADER,e_lfanew))+8) : 0;
            const auto state=unsafe?"error":different?"mismatch":used?"active":checked?"verified":"native";
            SKSE::log::info("SUITE_COMPAT feature={} route={} image={:08x}-{:08x} state={} reason={} checked={} used={} different={}",
                name,route,stamp,img.data.size(),state,!h?"missing":unsafe?"lifetime":different?"comparison":reason,checked,used,different);
        }
        void finish(bool audit,std::uint64_t checked,std::uint64_t used,std::uint64_t different,bool unsafe=false) const {
            report(used?"applied":checked?(audit?"audit":"sample"):"no_eligible_input",checked,used,different,unsafe);
        }
    };
    inline constexpr Feature pg{"PGLite",L"PGLite.dll","PathMatchSpecW"};
    inline constexpr Feature walk{"CRDW",L"CRDW.dll","FindFirstFileA"};
    inline constexpr Feature cells{"Modex",L"Modex.dll","cell_stream"};
    inline constexpr Feature icons{"Wheeler",L"wheeler.dll","svg"};
    inline constexpr Feature photos{"PhotoMode",L"po3_PhotoMode.dll","wic"};
    inline constexpr Feature faces{"MenuFonts",L"SKSEMenuFramework.dll","swf"};
    inline constexpr Feature names{"OARNames",L"OpenAnimationReplacer.dll","first_match"};
    inline constexpr Feature refresh{"OARRefresh",L"OpenAnimationReplacer.dll","sort"};
    inline constexpr Feature folders{"FolderLists",nullptr,"FindFirstFileA"};
    inline constexpr Feature missing{"MissingFiles",nullptr,"GetFileAttributesExA"};
    inline constexpr Feature steam{"SteamInput",nullptr,"SteamInput006"};
    inline constexpr Feature lists{"AddressLists",nullptr,"versiondb"};
    inline constexpr Feature memory{"PluginMemory",nullptr,"small_blocks"};
}
