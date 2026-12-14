// SPDX-License-Identifier: GPL-3.0-or-later
#pragma once
#include <string_view>
#include <array>

// A physical absence proof is valid only for descendants of an exact,
// ordinary local path. No implicit canonicalization, alternate streams,
// short names, or matching suffixes across different roots.
namespace StartupTree {
constexpr wchar_t lower(wchar_t c) noexcept { return c>=L'A' && c<=L'Z'?wchar_t(c+32):c; }
constexpr bool equals(std::wstring_view s,std::wstring_view label) noexcept {
    if (s.size()!=label.size()) return false;
    for (std::size_t i=0;i<s.size();++i) if (lower(s[i])!=label[i]) return false;
    return true;
}
struct Tree {
    std::wstring_view parent, data, top;
    int slot{-1};
};
constexpr Tree classify(std::wstring_view v) noexcept {
    using V=std::wstring_view;
    constexpr V bases[]={L"meshes",L"textures",L"sound",L"interface",L"music"};
    if (v.starts_with(LR"(\??\)") || v.starts_with(LR"(\\?\)")) v.remove_prefix(4);
    if (v.size()<10 || lower(v[0])<L'a' || lower(v[0])>L'z' || v[1]!=L':' || v[2]!=L'\\') return {};
    std::size_t d=V::npos;
    Tree tree;
    for (std::size_t i=3;i<v.size();) {
        std::size_t j=v.find(L'\\',i);
        if (j==V::npos) j=v.size();
        V part=v.substr(i,j-i);
        if (part.empty() || part.back()==L'.' || part.back()==L' ' ||
            part.find_first_of(L":/*?~\"<>|")!=V::npos || part.find(L'\0')!=V::npos) return {};
        if (d!=V::npos && tree.slot<0) {
            int index=0;
            for (auto base:bases) {
                if (equals(part,base)) { tree.top=v.substr(0,j); tree.slot=index; break; }
                ++index;
            }
            // Another "Data" earlier in the path might be a user's directory.
            if (tree.slot<0) d=V::npos;
        }
        if (tree.slot<0 && equals(part,L"data") && i>3) {
            d=j;
            tree.parent=v.substr(0,i-1);
            tree.data=v.substr(0,j);
        }
        i=j+1;
    }
    if (tree.slot<0 || tree.top.size()>=248) return {};
    return tree;
}
}
