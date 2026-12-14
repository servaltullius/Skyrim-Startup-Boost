// SPDX-License-Identifier: GPL-3.0-or-later
#pragma once
#include "Records.h"
#include <map>
#include <stdexcept>
#include <vector>
namespace startup::stream {
struct Less {
    using is_transparent=void;
    bool operator()(std::wstring_view a,std::wstring_view b) const {
        if(a.empty() || b.empty())return a.size()<b.size();
        if(a.size()>2048 || b.size()>2048)throw std::runtime_error("name length");
        const auto cmp=::CompareStringOrdinal(a.data(),static_cast<int>(a.size()),
                                             b.data(),static_cast<int>(b.size()),TRUE);
        if(!cmp)throw std::runtime_error("comparison");
        return cmp==CSTR_LESS_THAN;
    }
};
struct Table {
    std::map<std::wstring,std::wstring,Less> contents;
    std::size_t units{},duplicates{};
    static BOOL WINAPI add(void* client,const wchar_t* path,unsigned count,
                    const wchar_t* data,unsigned size) noexcept {
        try{
            if(!client || !path || count>260 || !data || size>maxUnits)return FALSE;
            auto& t=*static_cast<Table*>(client);
            std::wstring label(path,count);
            if(label.find(L'\0')!=label.npos)return FALSE;
            const auto ready=t.contents.find(label);
            if(ready!=t.contents.end()){
                ++t.duplicates;
                return ready->second==std::wstring_view(data,size)?TRUE:FALSE;
            }
            if(t.contents.size()>=64000 || (t.units+=size)>(64u<<20))return FALSE;
            t.contents.try_emplace(std::move(label),data,size);
            return TRUE;
        }catch(...){return FALSE;}
    }
    template<class Visitor>
    bool list(std::wstring_view relative,Visitor visitor) const {
        auto it=contents.find(relative);
        return it!=contents.end() && unpack(it->second,visitor);
    }
};
} // namespace startup::stream
