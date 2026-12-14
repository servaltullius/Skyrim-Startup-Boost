#pragma once
#include <cstdint>
#include <cstddef>
#include <iterator>
#include <string_view>

// Diagnostic classification for the current virtual Data tree. Path hashes
// help count duplicates in RAM only. They are not logged or used to serve I/O.
namespace startup::census {
using U=std::uint64_t;
using I=std::uint32_t;
enum class Root:unsigned char {none,other,data,mesh,texture,interfaceRoot,sound,music,skse,strings,
    scripts,shaders,seq,video,grass,unknown};
enum class Ext:unsigned char {none,directory,pattern,other,plugin,ini,archive,dll,toml,json,xml,txt,dds,
    hkx,nif,pex,wav,swf,svg,png,hlsl,sub,cache,log};
inline constexpr const char* roots[]={"Unknown","Outside","Top","Meshes","Textures","Interface","Sound","Music","SKSE",
    "Strings","Scripts","Shaders","SEQ","Video","Grass","DataMisc"};
inline constexpr const char* kinds[]={"None","Folder","Pattern","Other","Plugin","INI","BSA","DLL","TOML","JSON",
    "XML","Text","DDS","HKX","NIF","PEX","Audio","SWF","SVG","PNG","HLSL","Subtitles","Cache","Log"};
struct Name {
    U identity{};
    Root root{};
    Ext kind{};
    unsigned short flags{};
    I length{};
};
constexpr wchar_t fold(wchar_t c) {
    if(c==L'/')return L'\\';
    return c>=L'A'&&c<=L'Z'?c+32:c;
}
using W=std::wstring_view;
constexpr bool equal(W a,W b) {
    if(a.size()!=b.size())return false;
    for(std::size_t i=0;i<a.size();i++)if(fold(a[i])!=b[i])return false;
    return true;
}
constexpr Root folder(W part) {
    constexpr W tags[]={L"meshes",L"textures",L"interface",L"sound",L"music",L"skse",L"strings",
        L"scripts",L"shaders",L"seq",L"video",L"grass"};
    for(std::size_t i=0;i<std::size(tags);i++)if(equal(part,tags[i]))return static_cast<Root>(i+3);
    return Root::unknown;
}
constexpr Ext suffix(W e) {
    constexpr W tags[]={L"ini",L"bsa",L"dll",L"toml",L"json",L"xml",L"txt",L"dds",L"hkx",
        L"nif",L"pex",L"wav",L"swf",L"svg",L"png",L"hlsl",L"fuz",L"bin",L"log"};
    if(equal(e,L"esp")||equal(e,L"esm")||equal(e,L"esl"))return Ext::plugin;
    for(std::size_t i=0;i<std::size(tags);i++)if(equal(e,tags[i]))return static_cast<Ext>(i+5);
    return Ext::other;
}
constexpr Name describe(W s,bool dir=false,W pattern={}) noexcept {
    if(s.empty()||s.size()>32767)return {};
    Name n{14695981039346656037ULL,Root::other,Ext::none,0,static_cast<I>(s.size())};
    std::size_t from=0,sep=0,dot=0;
    bool have=false;
    for(std::size_t i=0;i<s.size();++i){
        const auto ch=s[i];
        n.identity=(n.identity^ch)*1099511628211ULL;
        if(ch==L'\\'||ch==L'/'){
            if(!have && equal(s.substr(sep,i-sep),L"data")) {have=true;from=i+1;}
            sep=i+1;dot=0;
        } else if(ch==L'.') dot=i+1;
        else if(ch==L'*') n.flags|=1;
    }
    if(!have && equal(s.substr(sep),L"data")) {have=true;from=s.size();}
    if(have){
        const auto rest=s.substr(from);
        const auto slash=rest.find_first_of(L"\\/");
        n.root=rest.empty() || (slash==W::npos&&!dir)?Root::data:folder(rest.substr(0,slash));
    }
    if(dir || sep==s.size())n.kind=Ext::directory;
    else if(n.flags&1)n.kind=Ext::pattern;
    else if(dot&&dot<s.size())n.kind=suffix(s.substr(dot));
    if(!pattern.empty()) {
        n.flags|=2;
        n.identity=(n.identity^0xfffeU)*1099511628211ULL;
        for(auto ch:pattern)n.identity=(n.identity^ch)*1099511628211ULL;
        auto p=pattern.find_last_of(L'.');
        n.kind=(p!=W::npos && p+1<pattern.size())?suffix(pattern.substr(p+1)):Ext::pattern;
    }
    return n;
}
} // namespace startup::census
