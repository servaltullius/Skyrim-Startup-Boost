// SPDX-License-Identifier: GPL-3.0-or-later
#pragma once
#include <array>
#include "Path.h"
namespace startup::roots {
// Observation only. The geometry of a rejected path cannot establish identity.
enum class Reject:unsigned {
    unknown,extended,tooLong,otherTree,baseCase,otherTop,dataCase,directChild,
    depth,innerSlash,inputShape,badName,trailing,unknownShape,count
};
using Histogram=std::array<unsigned,static_cast<unsigned>(Reject::count)>;
constexpr bool folded(Text a,Text b) noexcept{
    if(a.size()!=b.size())return false;
    for(size_t i=0;i<a.size();++i)if(fold(a[i])!=fold(b[i]))return false;
    return true;
}
constexpr bool repeated(Text input,Text normalized) noexcept{
    size_t j=0;
    for(auto c:normalized){
        if(j>=input.size())return false;
        if(separator(c)){
            if(!separator(input[j]))return false;
            do{++j;}while(j<input.size()&&separator(input[j]));
        }else if(input[j++]!=c)return false;
    }
    return j==input.size();
}
constexpr Reject classify(Text base,Text input,Text normalized) noexcept{
    if(normalized.empty()||input.empty())return Reject::unknown;
    if(input.starts_with(L"\\\\")||input.starts_with(L"\\??\\"))return Reject::extended;
    if(input.size()>=260||normalized.size()>=260)return Reject::tooLong;
    if(!normalized.starts_with(base)){
        if(folded(base,normalized.substr(0,base.size())))return Reject::baseCase;
        return Reject::otherTree;
    }
    Text rest=normalized.substr(base.size());
    if(rest.empty()||rest.front()!=L'\\')return Reject::otherTree;
    if(!rest.starts_with(L"\\Data\\")){
        if(folded(rest.substr(0,6),L"\\Data\\"))return Reject::dataCase;
        return Reject::otherTop;
    }
    auto name=rest.substr(6);
    if(name.empty()||name.back()==L'\\')return Reject::trailing;
    auto part=name.find(L'\\');
    if(part==Text::npos)return Reject::directChild;
    if(!part||part>64)return Reject::depth;
    if(!samePath(input,normalized)&&!samePath(input,rest.substr(1)))
        return repeated(input,normalized)||repeated(input,rest.substr(1))?
            Reject::innerSlash:Reject::inputShape;
    while(true){
        const auto stop=name.find(L'\\');
        if(!ordinary(name.substr(0,stop)))return Reject::badName;
        if(stop==Text::npos)break;
        name.remove_prefix(stop+1);
    }
    return Reject::unknownShape;
}
}
