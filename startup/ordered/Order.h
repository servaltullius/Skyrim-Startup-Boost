// SPDX-License-Identifier: MIT
#pragma once
#include <algorithm>
#include <cstdint>
#include <filesystem>
#include <functional>
#include <limits>
#include <memory>
#include <optional>
#include <string>
#include <string_view>
#include <type_traits>
#include <utility>
#include <vector>

namespace startup::ordered {
using u32=std::uint32_t;
using u64=std::uint64_t;
struct Mode { bool fast{},audit{}; };
constexpr Mode choose(int fast,int audit) noexcept {
    if(fast<0 || audit<0) return {};
    return {fast==1,audit==1};
}

// Non-owning view. The map, its order and the referenced strings must remain
// constant for this batch only. No views into game memory survive the batch.
template<class Pointer,unsigned Bits=15>
class FirstSubstring {
    static_assert(Bits>=1 && Bits<=20 && std::is_pointer_v<Pointer>);
    static constexpr u32 buckets=1U<<Bits;
    struct Entry { std::string_view text; Pointer value; };
    std::vector<Entry> entries;
    std::vector<u32> begin, postings;
    static u32 gram(const char* p) noexcept {
        auto bytes=reinterpret_cast<const unsigned char*>(p);
        u32 n=u32(bytes[0]) | (u32(bytes[1])<<8) | (u32(bytes[2])<<16);
        return (n*0x9E3779B1U)>>(32-Bits);
    }
public:
    bool ready() const noexcept { return !postings.empty(); }
    std::size_t grams() const noexcept {return postings.size();}
    template<class Table>
    bool build(const Table& table,std::size_t budget=4U<<20) noexcept {
        if(ready() || table.empty() || table.size()>262144) return false;
        try {
            FirstSubstring tmp;
            tmp.entries.reserve(table.size());
            tmp.begin.resize(buckets+1);
            std::size_t total=0;
            for(const auto& [key,value]:table) {
                std::string_view s(key);
                if(s.size()<3)continue;
                if(s.size()-2>budget-total || s.size()-2>(std::numeric_limits<u32>::max)()-total)return false;
                total+=s.size()-2;
                tmp.entries.push_back({s,value});
                for(std::size_t at=0;at<s.size()-2;++at)
                    ++tmp.begin[gram(s.data()+at)+1];
            }
            if(!total)return false;
            for(u32 i=0;i<buckets;++i) tmp.begin[i+1]+=tmp.begin[i];
            tmp.postings.resize(total);
            auto cursor=tmp.begin;
            for(u32 i=0;i<tmp.entries.size();++i){
                auto s=tmp.entries[i].text;
                for(std::size_t at=0;at<s.size()-2;++at)
                    tmp.postings[cursor[gram(s.data()+at)]++]=i;
            }
            *this=std::move(tmp);
            return true;
        } catch(...){return false;}
    }
    // No value means use the caller's implementation. An engaged null
    // pointer is a valid miss (or a first match whose value was null).
    std::optional<Pointer> first(std::string_view word,u64& tried) const noexcept {
        if(!ready() || word.size()<3)return std::nullopt;
        auto bucket=gram(word.data());
        auto size=begin[bucket+1]-begin[bucket];
        for(std::size_t i=1;i<word.size()-2 && size>0;++i){
            const auto k=gram(word.data()+i);
            const auto n=begin[k+1]-begin[k];
            if(n<size){size=n;bucket=k;}
        }
        u32 prev=(std::numeric_limits<u32>::max)();
        for(auto pos=begin[bucket];pos<begin[bucket+1];++pos){
            auto index=postings[pos];
            if(index==prev)continue;
            prev=index;
            ++tried;
            const auto& row=entries[index];
            if(row.text.find(word)!=std::string_view::npos)return row.value;
        }
        return Pointer{};
    }
};

// Make cheap temporary sort keys for the names of a read-only path map.
// The proposal is admissible only if every adjacent pair is strictly in
// std::filesystem::path order. Fall back even on a tie. Root names, UNC
// paths, doubled separators and non-ASCII text need no special exemptions.
template<class Map>
class PathOrder {
    using Path=std::filesystem::path;
    using Unit=Path::value_type;
    using Pair=typename Map::value_type;
    static_assert(std::is_same_v<typename Map::key_type,Path>);
    struct Key{ u32 start,length; const Pair* row; };
    std::vector<const Pair*> sorted;
    std::vector<unsigned char> used;
    bool repaired{};
    u64 collapsed{};
public:
    bool ready() const noexcept { return !sorted.empty(); }
    std::size_t size() const noexcept{return sorted.size();}
    bool resorted() const noexcept{return repaired;}
    u64 separators() const noexcept{return collapsed;}
    const auto& value(std::size_t i) const {return sorted.at(i)->second;}
    const Path& path(std::size_t i) const {return sorted.at(i)->first;}
    bool taken(std::size_t i) const {return used.at(i)!=0;}
    void claim(std::size_t i) {used.at(i)=1;}
    // Earlier rows have already been consumed. Only a later row may be
    // paired, and a paired row cannot be claimed by a second family.
    std::size_t available(const Path& other,std::size_t current) const {
        if(current>=size() || !(path(current)<other))return size();
        auto p=std::lower_bound(sorted.begin()+current+1,sorted.end(),other,
            [](auto row,const auto& key){return row->first<key;});
        if(p==sorted.end() || (*p)->first!=other)return size();
        auto i=static_cast<std::size_t>(p-sorted.begin());
        return taken(i)?size():i;
    }
    bool build(const Map& input,std::size_t maxUnits=12U<<20) noexcept {
        if(ready() || input.empty() || input.size()>524288)return false;
        try{
            std::size_t total=0;
            for(const auto& row:input){
                auto n=row.first.native().size();
                if(!n || n>maxUnits-total || n>(std::numeric_limits<u32>::max)()-total)return false;
                total+=n;
            }
            std::vector<Unit> text;
            text.reserve(total);
            std::vector<Key> keys;
            keys.reserve(input.size());
            PathOrder tmp;
            for(const auto& row:input) {
                const auto& s=row.first.native();
                const auto start=u32(text.size());
                bool slash=false;
                for(auto c:s){
                    const bool isSep=(c==Path::preferred_separator || c==Unit('/'));
                    if(slash && isSep){++tmp.collapsed;continue;}
                    text.push_back(isSep?Unit(0):c);
                    slash=isSep;
                }
                keys.push_back({start,u32(text.size()-start),std::addressof(row)});
            }
            std::sort(keys.begin(),keys.end(),[&](const Key& a,const Key& b){
                auto cmp=std::char_traits<Unit>::compare(text.data()+a.start,text.data()+b.start,
                                                       (std::min)(a.length,b.length));
                return cmp<0 || (cmp==0 && a.length<b.length);
            });
            const auto ordered=[&]{
                for(std::size_t i=1;i<keys.size();++i)
                    if(!(keys[i-1].row->first < keys[i].row->first))return false;
                return true;
            };
            if(!ordered()){
                // Keep all key-value associations. Sort again using the exact
                // path comparator when special roots affect the ordering.
                std::sort(keys.begin(),keys.end(),[](const Key& a,const Key& b){
                    return a.row->first < b.row->first;
                });
                tmp.repaired=true;
                if(!ordered())return false;
            }
            tmp.sorted.reserve(input.size());
            tmp.used.resize(input.size());
            for(auto k:keys)tmp.sorted.push_back(k.row);
            *this=std::move(tmp);
            return true;
        } catch(...){return false;}
    }
};
} // namespace startup::ordered
