// SPDX-License-Identifier: GPL-3.0-or-later
#pragma once
#include <cstdint>
#include <string>
#include <string_view>
#include <limits>

namespace startup::stream {
// A synchronous one-process protocol. The owner retains every buffer until
// its callback returns. The recipient builds its own storage with its own CRT.
using Receive=BOOL(WINAPI*)(void*,const wchar_t*,unsigned,const wchar_t*,unsigned) noexcept;
using Feed=int(WINAPI*)(unsigned,const wchar_t*,Receive,void*,unsigned*) noexcept;
static_assert(sizeof(wchar_t)==2);
constexpr unsigned maxUnits=1u<<22;
inline bool component(std::wstring_view v) noexcept {
    return !v.empty() && v.size()<=255 && v.back()!=L'.' && v.back()!=L' ' &&
        v.find_first_of(L"\\/:*?<>|\"")==v.npos && v.find(L'\0')==v.npos;
}
inline bool under(std::wstring_view path,std::wstring_view root,std::wstring_view& rel) noexcept {
    if(path.starts_with(L"\\??\\") || path.starts_with(L"\\\\?\\"))path.remove_prefix(4);
    if(path.size()>260 || root.size()<4 || root.size()>path.size() ||
       path.find(L'\0')!=path.npos || root.find(L'\0')!=root.npos ||
       ::CompareStringOrdinal(path.data(),static_cast<int>(root.size()),root.data(),
                              static_cast<int>(root.size()),TRUE)!=CSTR_EQUAL)return false;
    path.remove_prefix(root.size());
    if(!path.empty() && path.front()!=L'\\')return false;
    if(!path.empty())path.remove_prefix(1);
    if(!path.empty() && path.back()==L'\\')path.remove_suffix(1);
    rel=path;
    while(!path.empty()){
        const auto i=path.find(L'\\');
        if(!component(path.substr(0,i)))return false;
        if(i==path.npos)break;
        path.remove_prefix(i+1);
    }
    return true;
}
inline bool pack(std::wstring& records,std::wstring_view name,unsigned flags) {
    if(!component(name) || !flags || (flags&FILE_ATTRIBUTE_REPARSE_POINT) ||
       records.size()+3+name.size()>maxUnits)return false;
    records.push_back(static_cast<wchar_t>(flags&65535));
    records.push_back(static_cast<wchar_t>(flags>>16));
    records.push_back(static_cast<wchar_t>(name.size()));
    records.append(name);
    return true;
}
template<class Accept>
bool unpack(std::wstring_view s,Accept accept) {
    if(s.size()>maxUnits)return false;
    while(!s.empty()){
        if(s.size()<4)return false;
        unsigned flags=static_cast<unsigned>(s[0])|(static_cast<unsigned>(s[1])<<16);
        unsigned n=s[2];
        s.remove_prefix(3);
        if(!n || n>s.size() || !component(s.substr(0,n)) || !flags ||
           (flags&FILE_ATTRIBUTE_REPARSE_POINT) || !accept(s.substr(0,n),flags))return false;
        s.remove_prefix(n);
    }
    return true;
}
} // namespace startup::stream
