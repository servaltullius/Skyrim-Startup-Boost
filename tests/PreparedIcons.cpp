#include "../startup/pixels/PreparedIcons.h"
#include <cstdio>
#include <filesystem>
#include <fstream>
#include <string>
#include <chrono>
namespace startup::suite::Images { bool render(const std::string&,Icon&); }
using namespace startup::suite::Images;

int wmain(int argc,wchar_t** argv) {
    Icon icon;
    std::vector<Icon::Word> data(1024);
    unsigned seed=17;
    for (unsigned i=1;i<=1024;++i) {
        seed=seed*1664525u+1013904223u;
        data[i-1]=i%16<6?0x80000001u:seed;
        std::vector<Icon::Word> result(i);
        if (!icon.pack(int(i),1,{data.data(),i}) || !icon.emit(result.data(),false) ||
            !std::equal(result.begin(),result.end(),data.begin()) || !icon.emit(result.data(),true)) return 1;
        result.back()^=1;
        if (icon.emit(result.data(),true)) return 2;
    }
    icon.data={0xffffffff,1};
    if (icon.emit(data.data(),false) || icon.pack(2049,1,data) || icon.pack(0,0,{})) return 3;
    std::puts("PASS icon runs, literals, exact RGBA, malformed bounds");
    if (argc<2) return 0;
    std::ifstream paths{std::filesystem::path(argv[1])};
    std::string line;
    auto start=std::chrono::steady_clock::now();
    unsigned count{},skip{};
    std::size_t pixels{},storage{};
    while (std::getline(paths,line)) {
        std::ifstream in(std::filesystem::path(std::u8string(line.begin(),line.end())),std::ios::binary);
        if (!in) return 4;
        std::string bytes{std::istreambuf_iterator<char>(in),{}};
        Icon one;
        if (!render(bytes,one)) { ++skip;continue; }
        ++count;
        storage+=one.data.capacity()*sizeof(Icon::Word);
        pixels+=std::size_t(one.width)*one.height;
    }
    std::printf("Icons: %u skipped=%u pixels=%zu bytes=%zu ms=%lld\n",count,skip,pixels,storage,
        std::chrono::duration_cast<std::chrono::milliseconds>(std::chrono::steady_clock::now()-start).count());
    return count?0:5;
}
