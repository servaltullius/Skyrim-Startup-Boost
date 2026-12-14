// Windows isolated, read-only catalog differential harness. Fixture mutations
// in the watch test are limited to the private temporary folder created by Python.
#include <windows.h>
#include <cstdint>
#include <string>
#include <vector>
#include <filesystem>
#include <fstream>
#include "Watch.h"
namespace fs=std::filesystem;
namespace usvfs::bulk {
struct Stat {
    std::uint32_t attributes{};
    std::uint64_t endOfFile{};
    bool valid{true};
    bool isValid() const{return valid;}
};
struct ScannedFile {std::string nameU8;Stat stat;};
struct ScannedDir {
    std::string nameU8;
    Stat stat;
    std::vector<ScannedFile> files;
    std::vector<ScannedDir> subdirs;
    bool inventoryOk{true};
};
}
#include "Catalog.inl"

using namespace startup::inventory;

void populate(const fs::path& root,Dir& tree){
    for(const auto& e:fs::directory_iterator(root)){
        const auto u8=e.path().filename().u8string();
        std::string name{u8.begin(),u8.end()};
        DWORD flags=::GetFileAttributesW(e.path().c_str());
        require(flags!=INVALID_FILE_ATTRIBUTES && !(flags&FILE_ATTRIBUTE_REPARSE_POINT));
        if(e.is_directory()){
            auto& d=tree.subdirs.emplace_back();
            d.nameU8=name;
            d.stat.attributes=flags;
            populate(e.path(),d);
        }else tree.files.push_back({name,{flags,e.file_size()}});
    }
}
int wmain(int argc,wchar_t** argv){
    try{
        require(argc>5);
        const fs::path mods=argv[2];
        const auto base=*fs::directory_iterator(mods);
        Dir dir;
        populate(base.path(),dir);
        const auto get=[&](const Wide& path)->const Dir* {
            return path==folder(base.path().native())?&dir:nullptr;
        };
        const auto plain=build(argc,argv,[](const Wide&)->const Dir*{return nullptr;});
        const auto fast=build(argc,argv,get);
        require(plain.reused==0 && fast.reused==1 && plain.stamp==fast.stamp &&
            plain.files==fast.files && fast.enabled==2 && plain.dirs==fast.dirs);
        auto rejects=[&](){
            try{build(argc,argv,get);return false;}
            catch(const std::runtime_error&){return true;}
        };
        dir.inventoryOk=false;
        require(rejects());
        dir.inventoryOk=true;
        dir.files.push_back({"\xff",{1,0}});
        require(rejects());
        dir.files.pop_back();
        require(!dir.subdirs.empty());
        auto saved=dir.subdirs.front().stat;
        dir.subdirs.front().stat.valid=false;
        require(rejects());
        dir.subdirs.front().stat=saved;
        dir.subdirs.front().stat.attributes|=FILE_ATTRIBUTE_REPARSE_POINT;
        require(rejects());
        dir.subdirs.front().stat=saved;
        for(const auto x:fast.stamp)std::printf("%02x",x);
        std::printf(" %llu %llu %llu\n",fast.files,fast.dirs,fast.enabled);
        return 0;
    }catch(...){return 1;}
}
