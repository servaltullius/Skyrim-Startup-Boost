// SPDX-License-Identifier: GPL-3.0-or-later
#define NOMINMAX
#include <Windows.h>
#include <cassert>
#include "../startup/stream/Iterator.h"
using namespace startup::stream;
int main(){
    Table table;
    auto& root=table.contents[L"actors"];
    assert(pack(root,L"B",FILE_ATTRIBUTE_DIRECTORY));
    assert(pack(root,L"item.hkx",FILE_ATTRIBUTE_ARCHIVE));
    assert(pack(root,L"C",FILE_ATTRIBUTE_DIRECTORY));
    auto& next=table.contents[L"actors\\B"];
    assert(pack(next,L"test.hkx",FILE_ATTRIBUTE_ARCHIVE));
    assert(pack(next,L"다음",FILE_ATTRIBUTE_DIRECTORY));
    assert(pack(table.contents[L"actors\\B\\다음"],L"1.hkx",FILE_ATTRIBUTE_READONLY));
    table.contents[L"actors\\C"]=L"";
    Index index(table,L"data\\meshes");
    auto base=L"Data\\Meshes\\Actors";
    auto files=index.range(base);
    assert(files.size()==3 && files[0].is_directory() && !files[0].is_regular_file());
    assert(files[1].is_regular_file() && files[1].path()==L"Data\\Meshes\\Actors\\item.hkx");
    auto all=index.range(base,true);
    assert(all.size()==6 && all[3].path()==L"Data\\Meshes\\Actors\\B\\다음\\1.hkx");
    assert(all[4].path().filename()==L"item.hkx");
    for(auto path:{L"data\\other",L"data\\meshes\\actors\\..",L"data\\meshes\\unknown"}){
        bool failed=false;
        try{(void)index.range(path,true);}catch(const std::runtime_error&){failed=true;}
        assert(failed);
    }
    table.contents.erase(L"actors\\C");
    bool partial=false;
    try{(void)index.range(base,true);}catch(const std::runtime_error&){partial=true;}
    assert(partial);
}
