#define WIN32_LEAN_AND_MEAN
#define NOMINMAX
#include "../startup/loose/Scan.h"
#include <filesystem>
#include <cassert>
#include <iostream>
#include <fstream>
namespace fs=std::filesystem;
using namespace startup::loose;
int main() {
    const auto work=fs::current_path();
    assert(work.filename().wstring().starts_with(L"loose-test-"));
    const auto fixture=fs::path("Data")/"meshes";
    assert(!fs::exists(fixture));
    for(unsigned i=0;i<120;++i) {
        const auto p=fixture/("sub"+std::to_string(i))/"layer";
        fs::create_directories(p);
        for(int j=0;j<6;++j){
            std::ofstream stream(p/("file"+std::to_string(j)+".test"));
            stream<<i;
        }
    }
    fs::create_directory(fixture/"empty");
    Fingerprint reference;
    for(unsigned i=0;i<12;++i) {
        Scan tree("Data\\","meshes\\");
        const auto state=tree.run(i%5);
        assert(state==Result::ok);
        assert(tree.dirs.load()==242 && tree.files.load()==720);
        Fingerprint check;
        auto call=[&](const char* path){check.append(path);};
        tree.tree.walk(call);
        if(!i) reference=check;
        else assert(reference.hash==check.hash && reference.names==check.names);
    }
    Scan missing("Data\\","none\\");
    assert(missing.run(2)==Result::wrongRoot);
    Scan dot("Data\\","..\\");
    assert(dot.run(1)==Result::nonRelative);
    std::cout<<"12 scans x 242 directories and 720 records; missing and parent paths checked\n";
}
