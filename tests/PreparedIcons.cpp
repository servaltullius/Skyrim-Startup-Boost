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
    constexpr const char* sizes[][2]{
        // Without a size, as Wheeler Refined 1.3.4 writes it.
        {"<?xml?>\n<svg viewBox=\"0 0 512 256\" a=\"1\"><g/></svg>",
         "<?xml?>\n<svg height=\"256\" width=\"512\" viewBox=\"0 0 512 256\" a=\"1\"><g/></svg>"},
        {"<svg\r\n style=\"width: 9px\" stroke-width=\"2\"\r\n viewBox=\"0 0 64 64\"/>",
         "<svg height=\"64\" width=\"64\"\r\n style=\"width: 9px\" stroke-width=\"2\"\r\n viewBox=\"0 0 64 64\"/>"},
        {"<svg width=\"100%\" height=\"100%\" viewBox=\"0 0 512 256\"/>","<svg width=\"512\" height=\"256\" viewBox=\"0 0 512 256\"/>"},
        {"<svg height=\"9\" width=\"50%\" viewBox=\"0 0 8 4\"/>","<svg height=\"4\" width=\"8\" viewBox=\"0 0 8 4\"/>"},
        {"<svg width=\"512\" viewBox=\"0 0 64 32\"/>","<svg height=\"32\" width=\"64\" viewBox=\"0 0 64 32\"/>"},
        {"<svg height=\"5\" viewBox=\"0 0 64 32\"/>","<svg width=\"64\" height=\"32\" viewBox=\"0 0 64 32\"/>"},
        // With both sizes, or in a form that stays with Wheeler.
        {"<svg width=\"512\" height=\"9\" viewBox=\"0 0 64 64\"/>",nullptr},{"<svg width=\"100%\" height=\"100%\"/>",nullptr},
        {"<svg><g viewBox=\"0 0 64 64\"/></svg>",nullptr},{"<svg viewBox=\"0 0 64\"/>",nullptr},
        {"<svg viewBox=\"1 0 64 64\"/>",nullptr},{"<svg viewBox=\"0 0 6.5 64\"/>",nullptr},
        {"<svg viewBox=\"0 0 -4 64\"/>",nullptr},{"<svg viewBox=\"0 0 64 64",nullptr},{"",nullptr}};
    for (const auto& [text,expected]:sizes) if (withSize(text)!=(expected?expected:text)) return 6;
    std::puts("PASS icons without a size");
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
