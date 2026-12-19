#include "../startup/suite/RaceProbeSite.h"
#include <fstream>
#include <vector>
#include <cstdio>
using namespace startup::suite::RaceModelProbe;

// Offline developer check. Only the local files supplied on the command
// line are read. Neither DLL is loaded and their code is never executed.
int check(const wchar_t* path, bool expected) {
    std::ifstream input(path,std::ios::binary);
    if (!input) return 1;
    IMAGE_DOS_HEADER dos{};
    IMAGE_NT_HEADERS64 nt{};
    input.read(reinterpret_cast<char*>(&dos),sizeof(dos));
    input.seekg(dos.e_lfanew);
    input.read(reinterpret_cast<char*>(&nt),sizeof(nt));
    if (!input || dos.e_magic!=IMAGE_DOS_SIGNATURE || nt.Signature!=IMAGE_NT_SIGNATURE ||
        nt.FileHeader.Machine!=IMAGE_FILE_MACHINE_AMD64 || nt.OptionalHeader.SizeOfImage>256*1024*1024 ||
        nt.FileHeader.NumberOfSections>96) return 2;
    std::vector<IMAGE_SECTION_HEADER> sections(nt.FileHeader.NumberOfSections);
    input.read(reinterpret_cast<char*>(sections.data()),sections.size()*sizeof(sections[0]));
    std::vector<unsigned char> data(nt.OptionalHeader.SizeOfImage);
    Image image{{data,{},{},{},nt.OptionalHeader.ImageBase}};
    for (auto& s:sections) {
        std::size_t p=s.VirtualAddress, end=p+s.Misc.VirtualSize;
        if (end>data.size() || p+s.SizeOfRawData>data.size()) return 3;
        input.seekg(s.PointerToRawData);
        input.read(reinterpret_cast<char*>(data.data()+p),s.SizeOfRawData);
        if (!input) return 4;
        if (!std::memcmp(s.Name,".text\0\0",8)) image.code={p,end};
        if (!std::memcmp(s.Name,".rdata\0",8)) image.constants={p,end};
    }
    const auto& dir=nt.OptionalHeader.DataDirectory[IMAGE_DIRECTORY_ENTRY_EXCEPTION];
    if (!dir.Size || dir.Size%sizeof(RUNTIME_FUNCTION) ||
        std::size_t(dir.VirtualAddress)+dir.Size>data.size()) return 5;
    std::vector<RUNTIME_FUNCTION> rows(dir.Size/sizeof(RUNTIME_FUNCTION));
    std::memcpy(rows.data(),data.data()+dir.VirtualAddress,dir.Size);
    image.functions=rows;
    const auto site=image.find();
    if (bool(site)!=expected) return 6;
    if (!expected) return 0;
    const auto p=site.afterCtor-image.base-13;
    // Changing a call, a good slot, branch, cleanup local, dtor, or ABI must
    // prevent any intervention, even when all log strings still match.
    for (auto offset:{8,29,34,38,75,83,84}) {
        data[p+offset]^=1;
        if (image.find()) return 7;
        data[p+offset]^=1;
    }
    const auto ctor=site.ctor-image.base, dtor=site.dtor-image.base;
    for (auto index:{ctor+10, dtor+37, dtor+66, image.relative(ctor+24)+49}) {
        data[index]^=1;
        if (image.find()) return 8;
        data[index]^=1;
    }
    const auto unmodified=image;
    image.constants={};
    if (image.find()) return 9;
    image=unmodified;
    for (const auto& row:image.functions)
        if (p>=row.BeginAddress && p<row.EndAddress) {
            auto duplicate=rows;
            duplicate.push_back(row);
            image.functions=duplicate;
            if (image.find()) return 10;
            image=unmodified;
            // Relocated local slots and unchanged data flow still match.
            data[p+7]+=8; data[p+83]+=8;
            return image.find() ? 0 : 11;
        }
    return 12;
}
int wmain(int argc, wchar_t** argv) {
    if (argc!=3) return 20;
    if (auto e=check(argv[1],true)) return e;
    if (auto e=check(argv[2],false)) return 20+e;
    std::puts("PASS stock probe, relocated local, modified plugin, ambiguous and unsafe expressions");
}
