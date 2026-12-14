#include "../startup/loose/List.h"
#include <iostream>
#include <cassert>
using namespace startup::loose;
int main(){
    assert(root("Meshes\\") && root("data\\textures\\"));
    for(auto bad:{"", "Mesh", "\\", "c:\\", "A\\\\", "..\\", "m\\..\\", "A\\.\\", "A/\\", "A.\\","*\\","a?\\","폴더\\"})
        assert(!root(bad));
    Directory v("meshes\\");
    auto* a=v.subdir("meshes\\a\\");
    v.file("meshes\\b.nif");
    auto* c=v.subdir("meshes\\c\\");
    for(int i=0;i<2048;++i)v.subdir("meshes\\deferred\\");
    c->file(c->path+"c.nif");
    auto* leaf=a->subdir(a->path+"x\\");
    a->file(a->path+"a.nif");
    leaf->file(leaf->path+"1.nif");
    std::vector<std::string> list;
    auto emit=[&](const char* name){list.emplace_back(name);};
    v.walk(emit);
    assert((list==std::vector<std::string>{"meshes\\a\\x\\1.nif","meshes\\a\\a.nif","meshes\\b.nif","meshes\\c\\c.nif"}));
    Fingerprint first,second;
    first.append("a");first.append("bc");
    second.append("ab");second.append("c");
    assert(first.hash!=second.hash && first.bytes==second.bytes);
    std::cout<<"DFS order, prefix validation and hashes OK\n";
}
