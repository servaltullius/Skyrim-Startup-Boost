#define NOMINMAX
#include <windows.h>
#include "../startup/catalog/Guard.h"
#include <fstream>
#include <iostream>
#include <source_location>

static void require(bool pass,std::source_location line=std::source_location::current()) {
    if(!pass){std::cerr<<"failed at "<<line.line()<<"\n";std::exit(4);}
}
int wmain(int argc,wchar_t** argv){
    if(argc!=2)return 2;
    namespace fs=std::filesystem;
    fs::path root=argv[1];
    auto mods=root/L"mods",left=mods/L"One",right=mods/L"두번째";
    if(!fs::create_directory(root))return 3;
    require(fs::create_directory(mods) && fs::create_directory(left) && fs::create_directory(right));
    auto file=left/L"foo",other=right/L"file";
    std::ofstream(file)<<"old";
    std::ofstream(other)<<"old";
    {
        auto guard=std::make_unique<startup::catalog::Guard>();
        require(guard->arm(root));
        require(guard->mod(other.native())==L"두번째");
        require(guard->mod((mods/L".."/L"foo").native()).empty());
        require(guard->mod((root/L"mods2"/L"One").native()).empty());
        require(guard->mod((mods/L"One." / L"foo").native()).empty());
        require(guard->valid(L"One") && guard->valid(L"두번째"));
        std::ofstream(file)<<"new";
        for(int i=0;i<100 && guard->valid(L"one");++i)::Sleep(2);
        require(!guard->valid(L"ONE") && guard->valid(L"두번째"));
        fs::rename(right,mods/L"새이름");
        for(int i=0;i<100 && guard->valid(L"두번째");++i)::Sleep(2);
        require(!guard->valid(L"두번째"));
        for(int i=0;i<100 && guard->valid(L"새이름");++i)::Sleep(2);
        require(!guard->valid(L"새이름"));
        fs::rename(mods/L"새이름",right);
        require(guard->valid(L"unrelated"));
    }
    require(fs::remove(file) && fs::remove(other));
    require(fs::remove(left) && fs::remove(right) && fs::remove(mods) && fs::remove(root));
    std::cout<<"catalog watch passed\n";
    return 0;
}
