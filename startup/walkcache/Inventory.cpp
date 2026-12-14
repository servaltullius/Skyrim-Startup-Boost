// Private metadata check for closed MO2. No access to the contents of game files.
#define NOMINMAX
#define WIN32_LEAN_AND_MEAN
#include <Windows.h>
#include <bcrypt.h>
#include <algorithm>
#include <array>
#include <atomic>
#include <chrono>
#include <cstdint>
#include <filesystem>
#include <fstream>
#include <iostream>
#include <sstream>
#include <stdexcept>
#include <string>
#include <thread>
#include <vector>
#pragma comment(lib,"bcrypt.lib")

namespace {
using namespace std::string_literals;
using Wide=std::wstring;
using Buffer=std::vector<unsigned char>;
using Hash=std::array<unsigned char,32>;
using Clock=std::chrono::steady_clock;
void require(bool yes) { if(!yes) throw std::runtime_error("Unsupported or changed resource tree"); }
Hash fingerprint(Buffer& a) {
    Hash out{};
    require(a.size()<=ULONG_MAX && BCryptHash(BCRYPT_SHA256_ALG_HANDLE,nullptr,0,
              a.data(),static_cast<ULONG>(a.size()),out.data(),32)==0);
    return out;
}
void add(Buffer& b,const Wide& s) {
    const auto first=reinterpret_cast<const unsigned char*>(s.c_str());
    b.insert(b.end(),first,first+sizeof(wchar_t)*(s.size()+1));
}
bool same(const Wide& a,const Wide& b){
    return CompareStringOrdinal(a.c_str(),-1,b.c_str(),-1,TRUE)==CSTR_EQUAL;
}
Wide readList(const std::filesystem::path& list) {
    std::ifstream f(list,std::ios::binary|std::ios::ate);
    require(f.good() && f.tellg()>0 && f.tellg()<(16<<20));
    std::string bytes(static_cast<std::size_t>(f.tellg()),'\0');
    f.seekg(0);
    require(bool(f.read(bytes.data(),static_cast<std::streamsize>(bytes.size()))));
    require(bytes.find('\0')==std::string::npos);
    Wide result(bytes.size(),L'\0');
    const int count=MultiByteToWideChar(CP_UTF8,MB_ERR_INVALID_CHARS,bytes.data(),static_cast<int>(bytes.size()),
                                        result.data(),static_cast<int>(result.size()));
    require(count>0);
    result.resize(count);
    if(result.starts_with(L'\ufeff'))result.erase(0,1);
    return result;
}
Wide folder(const Wide& path) {
    auto full=std::filesystem::absolute(path).lexically_normal();
    require(full.is_absolute() && full.root_name().native().size()==2);
    auto name=L"\\\\?\\"s+full.native();
    auto flags=GetFileAttributesW(name.c_str());
    require(flags!=INVALID_FILE_ATTRIBUTES && (flags&FILE_ATTRIBUTE_DIRECTORY) && !(flags&FILE_ATTRIBUTE_REPARSE_POINT));
    return name;
}
struct Handle {
    HANDLE id{INVALID_HANDLE_VALUE};
    Handle()=default;
    Handle(const Handle&)=delete;
    ~Handle(){if(id!=INVALID_HANDLE_VALUE)FindClose(id);}
};
struct Item {
    Wide name;
    DWORD flags{};
    std::uint64_t size{};
};
struct Digest {
    Hash sum{};
    std::size_t files{},dirs{};
};
enum class Level { Base,Root,Resource };
void scan(const Wide& base,Level level,Buffer& out,Digest& d,const std::vector<Wide>& groups,unsigned depth=0) {
    require(depth<192 && base.size()<32400);
    std::vector<Item> items;
    WIN32_FIND_DATAW data{};
    Handle search;
    search.id=FindFirstFileExW((base+L"\\*").c_str(),FindExInfoBasic,&data,FindExSearchNameMatch,nullptr,0);
    if(search.id==INVALID_HANDLE_VALUE){
        require(GetLastError()==ERROR_FILE_NOT_FOUND);
    }else{
        do{
            if(wcscmp(data.cFileName,L".")==0 || wcscmp(data.cFileName,L"..")==0)continue;
            Wide n(data.cFileName);
            if(level==Level::Base && !same(n,L"root") &&
               std::none_of(groups.begin(),groups.end(),[&](const auto& s){return same(s,n);}))continue;
            if(level==Level::Root && !same(n,L"data"))continue;
            require(!(data.dwFileAttributes&FILE_ATTRIBUTE_REPARSE_POINT));
            items.push_back({std::move(n),data.dwFileAttributes,
                (static_cast<std::uint64_t>(data.nFileSizeHigh)<<32)|data.nFileSizeLow});
        }while(FindNextFileW(search.id,&data));
        require(GetLastError()==ERROR_NO_MORE_FILES);
    }
    std::sort(items.begin(),items.end(),[](const auto& a,const auto& b){return a.name<b.name;});
    for(auto& entry:items) {
        add(out,entry.name);
#ifdef INCLUDE_CATALOG_ATTRIBUTES
        // In the optional MO2 mapper, a changed attribute may affect visibility or
        // eligibility even if the exact spelling and length remain the same.
        const auto attr=reinterpret_cast<const unsigned char*>(&entry.flags);
        out.insert(out.end(),attr,attr+sizeof(entry.flags));
#endif
        if(entry.flags&FILE_ATTRIBUTE_DIRECTORY) {
            out.push_back(1);
            if(level==Level::Resource)++d.dirs;
            auto next=level==Level::Base && same(entry.name,L"root")?Level::Root:
                      level==Level::Root?Level::Base:Level::Resource;
            scan(base+L"\\"+entry.name,next,out,d,groups,depth+1);
        }else{
            require(level==Level::Resource);
            out.push_back(2);
            ++d.files;
            const auto p=reinterpret_cast<unsigned char*>(&entry.size);
            out.insert(out.end(),p,p+sizeof(entry.size));
        }
    }
    out.push_back(0);out.push_back(0);
}
} // namespace

int wmain(int argc,wchar_t** argv) {
    try{
        const auto start=Clock::now();
        require(argc>=6);
        const std::filesystem::path profile=argv[1];
        const auto list=readList(profile);
        auto mods=folder(argv[2]);
        std::vector<Wide> bases{folder(argv[3])}, groups;
        for(int i=5;i<argc;++i){
            Wide root=argv[i];
            require(!root.empty() && root.find_first_not_of(L"0123456789abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ_-")==Wide::npos);
            groups.push_back(root);
        }
        std::wistringstream lines(list);
        Wide row;
        while(std::getline(lines,row)){
            if(!row.empty() && row.back()==L'\r')row.pop_back();
            if(!row.starts_with(L"+"))continue;
            auto name=row.substr(1);
            require(!name.empty() && name!=L"." && name!=L".." && name.find_first_of(L"\\/:\r\n\t")==Wide::npos);
            if(name.size()>=10 && same(name.substr(name.size()-10),L"_separator"))continue;
            bases.push_back(mods+L"\\"+name);
        }
        require(bases.size()>1);
        bases.push_back(folder(argv[4]));
        std::vector<Digest> digests(bases.size());
        std::atomic<std::size_t> cursor{};
        std::atomic_bool failed{};
        const auto run=[&]() noexcept {
            try{
                Buffer scratch;
                for(;;){
                    if(failed.load())return;
                    auto i=cursor.fetch_add(1);
                    if(i>=bases.size())return;
                    scratch.clear();
                    const auto& base=bases[i];
                    DWORD flags=GetFileAttributesW(base.c_str());
                    require(flags!=INVALID_FILE_ATTRIBUTES && (flags&FILE_ATTRIBUTE_DIRECTORY) &&
                            !(flags&FILE_ATTRIBUTE_REPARSE_POINT));
                    add(scratch,base);
                    scan(base,Level::Base,scratch,digests[i],groups);
                    digests[i].sum=fingerprint(scratch);
                }
            }catch(...){failed=true;}
        };
        const unsigned count=std::clamp(std::thread::hardware_concurrency()/2,1u,10u);
        {
            std::vector<std::jthread> readers;
            for(unsigned i=1;i<count;++i)readers.emplace_back(run);
            run();
        }
        require(!failed && readList(profile)==list);
        Buffer out;
#ifdef INCLUDE_CATALOG_ATTRIBUTES
        add(out,L"catalog-2");
#endif
        add(out,list);
        for(const auto& s:groups)add(out,s);
        std::size_t files{},dirs{};
        for(const auto& d:digests) {
            files+=d.files;dirs+=d.dirs;
            out.insert(out.end(),d.sum.begin(),d.sum.end());
        }
        require(files>0);
        const auto stamp=fingerprint(out);
        std::cout<<"{\"stamp\":\"";
        for(unsigned char x:stamp){
            constexpr auto digits="0123456789abcdef";
            std::cout<<digits[x>>4]<<digits[x&15];
        }
        auto elapsed=std::chrono::duration<double>(Clock::now()-start).count();
        std::cout<<"\",\"files\":"<<files<<",\"subfolders\":"<<dirs<<",\"enabled\":"<<bases.size()-2
                 <<",\"workers\":"<<count<<",\"elapsed\":"<<elapsed<<"}\n";
        return 0;
    }catch(...){
        std::cerr<<"No valid inventory. Regenerate using the original directory walker.\n";
        return 1;
    }
}
