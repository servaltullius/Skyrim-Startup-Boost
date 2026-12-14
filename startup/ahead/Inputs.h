#pragma once
#include <string_view>

// Only output mappings under a single mod's meshes directory may be
// grouped using this monitor. No assumption about the list of active mods.
namespace startup::view {
inline bool meshesTarget(std::string_view relative) noexcept {
    auto i=relative.find_first_of("/\\");
    if(i==std::string_view::npos || i==0)return false;
    relative.remove_prefix(i+1);
    auto name=relative.substr(0,relative.find_first_of("/\\"));
    return name.size()==6 && _strnicmp(name.data(),"meshes",6)==0;
}
}
