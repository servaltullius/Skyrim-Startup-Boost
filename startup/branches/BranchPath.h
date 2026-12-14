// SPDX-License-Identifier: GPL-3.0-or-later
#pragma once
#include "../rootcheck/Path.h"

namespace startup::branches {
using roots::Text;
enum class Region:unsigned { none,game,data };
struct Candidate {
    Region region{};
    Text parent;
    bool relative{};
};
constexpr bool isData(Text folder) noexcept {
    return folder.size()==4&&roots::fold(folder[0])==L'd'&&roots::fold(folder[1])==L'a'&&
           roots::fold(folder[2])==L't'&&roots::fold(folder[3])==L'a';
}
// Accept only a literal path or that same path after prefixing the actual
// working directory. The parent retains the exact spelling given to Windows.
constexpr Candidate locate(Text base,Text input,Text normalized) noexcept {
    if(base.size()<4||base[1]!=L':'||base[2]!=L'\\'||base.back()==L'\\'||
       input.size()>=260||normalized.size()>=260||normalized.size()<=base.size()+3||
       !normalized.starts_with(base)||normalized[base.size()]!=L'\\')return {};
    const auto tail=normalized.substr(base.size()+1);
    const bool relative=input.size()!=normalized.size()||
        (input.size()>=2&&input[0]==L'.'&&roots::separator(input[1]));
    if(input.size()>=2&&input[0]==L'.'&&roots::separator(input[1]))input.remove_prefix(2);
    if(!roots::samePath(input,relative?tail:normalized))return {};
    auto part=tail;
    Region r=Region::game;
    size_t end=0;
    for(unsigned n=0;;++n){
        const auto slash=part.find(L'\\');
        const auto name=part.substr(0,slash);
        if(!roots::ordinary(name))return {};
        if(n==0&&isData(name))r=Region::data;
        if(slash==Text::npos)break;
        if(n==(r==Region::game?0u:1u)){
            if(name.size()>80)return {};
            end=tail.size()-part.size()+slash;
        }
        part.remove_prefix(slash+1);
    }
    if(!end)return {};
    return {r,tail.substr(0,end),relative};
}
} // namespace startup::branches
