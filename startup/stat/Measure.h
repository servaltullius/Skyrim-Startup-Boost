#pragma once
// Only counts. No paths, raw names or object contents cross the process.
#include <atomic>
#include <cstdint>
#include <string_view>
#include <windows.h>

namespace startup::statprobe {
using Count=std::atomic<std::uint64_t>;
inline Count atStart{},physical{},routed{},possible{},unknownRoot{},dirs{},usable{},files{},missing{},reparse{},snapshots{},disabled{},initial{},latest{};
inline Count kinds[10]{}, drive[27]{};
inline std::atomic_bool sawFirst{};
inline bool same(std::wstring_view a, std::wstring_view b) noexcept {
    if(a.size()!=b.size() || a.empty())return false;
    return CompareStringOrdinal(a.data(),static_cast<int>(a.size()),b.data(),static_cast<int>(b.size()),TRUE)==CSTR_EQUAL;
}
inline unsigned kind(std::wstring_view p) noexcept {
    while(!p.empty()){
        auto pos=p.find_first_of(L"/\\");
        auto leaf=p.substr(0,pos);
        if(same(leaf,L"mods"))return 0;
        if(same(leaf,L"overwrite"))return 1;
        if(same(leaf,L"profiles"))return 2;
        if(same(leaf,L"logs"))return 3;
        if(same(leaf,L"My Games"))return 4;
        if(same(leaf,L"AppData"))return 5;
        if(same(leaf,L"Data"))return 6;
        if(same(leaf,L"Stock Game"))return 7;
        if(same(leaf,L"temp"))return 8;
        if(pos==std::wstring_view::npos)break;
        p.remove_prefix(pos+1);
    }
    return 9;
}
inline void track(const wchar_t* path, std::uint64_t prior) noexcept {
    auto err=GetLastError();
    if(!sawFirst.exchange(true))atStart=prior;
    ++possible;
    std::wstring_view p(path);
    ++kinds[kind(p)];
    auto c=p.find(L':');
    wchar_t d=(c!=std::wstring_view::npos && c)?(p[c-1]|32):0;
    ++drive[(d>=L'a' && d<=L'z')?d-L'a':26];
    SetLastError(err);
}
inline void observed(std::uint64_t epoch,bool ok) noexcept {
    if(!snapshots.fetch_add(1)) initial=epoch;
    latest=epoch;
    if(!ok)++disabled;
}
inline void entry(bool valid, DWORD flags) noexcept {
    if(!valid){++missing;return;}
    if(flags&FILE_ATTRIBUTE_REPARSE_POINT){++reparse;return;}
    ++usable;
    if(flags&FILE_ATTRIBUTE_DIRECTORY)++dirs;
    else ++files;
}
template<class Log>
inline void report(Log& log){
    log->info("STARTUPSTAT1 {} {} {} {} {} {} {} {} {} {} {} {} {} {} {}",GetCurrentProcessId(),
        atStart.load(),physical.load(),routed.load(),possible.load(),unknownRoot.load(),
        initial.load(),latest.load(),snapshots.load(),disabled.load(),
        usable.load(),files.load(),dirs.load(),missing.load(),reparse.load());
    for(unsigned k=0;k<10;++k)if(kinds[k].load())log->info("STARTUPLOCATION1 {} {} {}",GetCurrentProcessId(),k,kinds[k].load());
    for(unsigned d=0;d<27;++d)if(drive[d].load())log->info("STARTUPDRIVE1 {} {} {}",GetCurrentProcessId(),d,drive[d].load());
}
}
