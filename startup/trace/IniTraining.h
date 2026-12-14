#pragma once
#include "IniMiss.h"

namespace IniMiss {
// Profile files may supply an observation, never a shortcut. Their contents
// still go through the game's normal reads on every launch.
constexpr bool trainingFile(std::string_view path) noexcept {
    if(path.size()<8 || path.size()>=260 || !ascii(path) || path[1]!=':' ||
       path[2]!='\\' || path.find_first_of("/\t\r\n",2)!=path.npos ||
       path.find(':',2)!=path.npos || path.find("\\..\\")!=path.npos)return false;
    auto a=lower(path[0]);
    if(a<'a'||a>'z')return false;
    auto leaf=path.substr(path.find_last_of('\\')+1);
    auto matches=[leaf](std::string_view name){
        return leaf.size()==name.size() &&
            std::equal(leaf.begin(),leaf.end(),name.begin(),[](char c,char b){return lower(c)==b;});
    };
    return matches("skyrim.ini")||matches("skyrimcustom.ini");
}

// For this additional path only, allow high bytes in a value or a full-line
// comment. A possible non-ASCII section, key, BOM or control aborts the file.
// The existing absence check still looks at ALL bytes, including comments.
constexpr bool simpleNames(std::string_view text) noexcept {
    enum class Pos{start,name,section,tail};
    auto pos=Pos::start;
    for(unsigned char ch:text){
        if(ch=='\r'||ch=='\n'){pos=Pos::start;continue;}
        if((ch<32&&ch!='\t')||ch==127)return false;
        if(pos==Pos::tail)continue;
        if(ch>=128)return false;
        if(pos==Pos::start) {
            if(ch==' '||ch=='\t')continue;
            if(ch==';')pos=Pos::tail;
            else if(ch=='[')pos=Pos::section;
            else if(ch=='=')return false;
            else pos=Pos::name;
        }else if(pos==Pos::name && ch=='=')pos=Pos::tail;
    }
    return true;
}
}
