#pragma once
#include <algorithm>
#include <array>
#include <cstdint>
#include <string_view>

namespace IniMiss {
constexpr char lower(char c) noexcept { return c>='A' && c<='Z' ? static_cast<char>(c+32) : c; }
constexpr bool ascii(std::string_view s)
{
    for (unsigned char c : s)
        if ((c<32 && c!='\r' && c!='\n' && c!='\t') || c>=127) return false;
    return true;
}
constexpr bool eligible(std::string_view path)
{
    if (path.size()<=9 || path.size()>=260 || !ascii(path) ||
        (path[4]!='\\' && path[4]!='/') ||
        !std::equal(path.begin(),path.begin()+4,"data",[](char a,char b){return lower(a)==b;})) return false;
    const auto leaf=path.substr(5);
    return leaf.front()!='.' && leaf.front()!=' ' && leaf.find_first_of("/\\:*?\"<>|\r\n\t")==leaf.npos
        && std::equal(leaf.end()-4,leaf.end(),".ini",[](char a,char b){return lower(a)==b;});
}
// Only absent plain ASCII numeric keys are candidates. Search the entire
// file, even comments and unrelated sections. False positives cost one call.
constexpr bool absent(std::string_view lowercaseFile, std::string_view fullName)
{
    const auto split=fullName.find(':');
    if (split==fullName.npos || split<2 || split>=128 || split+1==fullName.size() ||
        fullName.find(':',split+1)!=fullName.npos || !ascii(fullName) ||
        std::string_view("bifu").find(fullName.front())==fullName.npos) return false;
    std::array<char,128> key{};
    for (std::size_t i=0; i<split; ++i) {
        const char c=lower(fullName[i]);
        if (!(c>='a' && c<='z') && !(c>='0' && c<='9') && c!='_') return false;
        key[i]=c;
    }
    return lowercaseFile.find(std::string_view(key.data(),split))==lowercaseFile.npos;
}

struct Observation {
    const void* setting{};
    std::array<char,192> stored{};
    std::size_t length{};
    std::uint32_t bits{}, pass{};
    unsigned matches{};
    bool answer{}, blocked{};

    bool same(const void* addr, std::string_view name, std::uint32_t value) const
    {
        return setting==addr && bits==value && std::string_view(stored.data(),length)==name;
    }
    bool reuse(const void* addr, std::string_view name, std::uint32_t value) const
    {
        return !blocked && matches>=2 && same(addr,name,value);
    }
    void learn(const void* addr,std::string_view name,std::uint32_t before,std::uint32_t after,
               bool result, unsigned batch)
    {
        if (blocked) return;
        if (before!=after || name.size()>stored.size()) { blocked=true; return; }
        if (matches && same(addr,name,before)) {
            if (answer!=result) { blocked=true; return; }
            if (pass!=batch) ++matches;
        } else {
            setting=addr;
            bits=before;
            length=name.size();
            std::copy(name.begin(),name.end(),stored.begin());
            answer=result;
            matches=1;
        }
        pass=batch;
    }
};
}

