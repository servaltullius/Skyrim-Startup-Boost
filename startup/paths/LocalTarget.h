#pragma once
#include <Windows.h>
#include <string_view>
#include <limits>
#include <cstdint>

// Supplement the upstream ASCII conversion only for ordinary local drive paths.
// These functions do not touch the filesystem or influence write routing.
namespace startup::paths {
inline bool safe(std::wstring_view s, bool slash=false) noexcept {
    if(s.size()<4 || s.size()>=MAX_PATH ||
       !((s[0]>=L'A'&&s[0]<=L'Z')||(s[0]>=L'a'&&s[0]<=L'z')) ||
       s[1]!=L':' || s[2]!=L'\\') return false;
    std::size_t begin=3;
    for(std::size_t i=3;i<s.size();++i) {
        const wchar_t c=s[i];
        if(c==L'\\') {
            if(begin==i || s[i-1]==L'.' || s[i-1]==L' ')return false;
            begin=i+1;
            continue;
        }
        if(c<32 || c==127 || c==L'~' || c==L'/' || c==L':' || c==L'*' ||
           c==L'|' || c==L'?' || c==L'<' || c==L'>' || c==L'"')return false;
    }
    return begin==s.size()?slash:s.back()!=L'.' && s.back()!=L' ';
}
inline bool target(std::string_view utf8, wchar_t* dest, std::size_t capacity,
                   std::size_t& length) noexcept {
    if(!dest || capacity<9 || utf8.size()<4 || utf8.size()>3u*MAX_PATH)return false;
    bool high=false;
    for (const unsigned char c:utf8) high|=c>127;
    if(!high)return false;
    const int size=static_cast<int>(utf8.size());
    const int room=capacity-5>=MAX_PATH?MAX_PATH:static_cast<int>(capacity-5);
    const int n=MultiByteToWideChar(CP_UTF8,MB_ERR_INVALID_CHARS,utf8.data(),size,
                                    dest+4,room);
    if(n<=0)return false;
    const auto w=static_cast<std::size_t>(n);
    const std::wstring_view plain(dest+4,w);
    if(!safe(plain))return false;
    dest[0]=L'\\';dest[1]=L'?';dest[2]=L'?';dest[3]=L'\\';
    length=4+w;
    dest[length]=0;
    return true;
}
} // namespace startup::paths
