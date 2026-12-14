// SPDX-License-Identifier: GPL-3.0-or-later
#pragma once
#include <string_view>

namespace startup::roots {
using Text = std::wstring_view;
constexpr bool separator(wchar_t c) noexcept { return c==L'\\'||c==L'/'; }
constexpr wchar_t fold(wchar_t c) noexcept {
    return c>=L'A'&&c<=L'Z'?wchar_t(c+(L'a'-L'A')):c;
}
constexpr bool device(Text part) noexcept {
    const auto p=part.find_first_of(L" .");
    auto stem=part.substr(0,p);
    if (stem.size()<3) return false;
    if (stem.size()>4) return stem.find(L'$')!=Text::npos;
    const wchar_t a=fold(stem[0]),b=fold(stem[1]),c=fold(stem[2]);
    return (a==L'c'&&b==L'o'&&(c==L'm'||c==L'n')) ||
        (a==L'l'&&b==L'p'&&c==L't')||(a==L'a'&&b==L'u'&&c==L'x')||
        (a==L'n'&&b==L'u'&&c==L'l')||(a==L'p'&&b==L'r'&&c==L'n');
}
constexpr bool ordinary(Text name) noexcept {
    if(name.empty()||name.back()==L' '||name.back()==L'.'||device(name))return false;
    for(auto c:name) {
        if (c<L' '||c==L'~'||c==L'*'||c==L'?'||c==L':'||c==L'|'||c==L'<'||
            c==L'>'||c==L'"'||separator(c)||(c>=0xd800&&c<=0xdfff))return false;
    }
    return true;
}
constexpr bool samePath(Text input,Text normalized) noexcept {
    if(input.size()!=normalized.size())return false;
    for(std::size_t j=0;j<input.size();++j)
        if (input[j]!=normalized[j] && !(input[j]==L'/'&&normalized[j]==L'\\')) return false;
    return true;
}
// base has no terminal slash. normalized was resolved by the live MO2 tree.
// Reject any change other than an exact cwd prefix or slash conversion.
constexpr Text rootOf(Text base,Text input,Text normalized,bool& relative) noexcept {
    relative=false;
    if(base.size()<3||base[1]!=L':'||base[2]!=L'\\'||base.back()==L'\\'||
        normalized.size()>=260||normalized.size()<=base.size()+8||
        !normalized.starts_with(base)) return {};
    const auto suffix=normalized.substr(base.size());
    if(!suffix.starts_with(L"\\Data\\")) return {};
    relative=input.size()!=normalized.size();
    if(!samePath(input,relative?suffix.substr(1):normalized))return {};
    auto next=suffix.substr(6);
    const auto end=next.find(L'\\');
    if(end==Text::npos||!end||end>64)return {};
    auto root=next.substr(0,end);
    while(true) {
        const auto stop=next.find(L'\\');
        if(!ordinary(next.substr(0,stop)))return {};
        if(stop==Text::npos)break;
        next.remove_prefix(stop+1);
    }
    return root;
}
} // namespace startup::roots
