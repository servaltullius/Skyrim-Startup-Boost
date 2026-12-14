// SPDX-License-Identifier: GPL-3.0-or-later
#define NOMINMAX
#include <Windows.h>
#include <cassert>
#include "../startup/stream/DirectoryTable.h"
using namespace startup::stream;
int main(){
    std::wstring_view leaf;
    auto root=L"G:\\Stock Game\\Data\\meshes";
    assert(under(L"\\??\\g:\\Stock Game\\Data\\Meshes\\폴더\\",root,leaf) && leaf==L"폴더");
    assert(under(L"\\\\?\\G:\\STOCK GAME\\Data\\Meshes",root,leaf) && leaf.empty());
    assert(!under(L"G:\\Stock Game\\Data\\Meshes2",root,leaf));
    assert(!under(L"G:\\Stock Game\\Data\\Meshes\\..\\x",root,leaf));
    assert(!under(L"G:\\Stock Game\\Data\\Meshes\\folder\\mod.",root,leaf));
    assert(!under(L"G:\\Stock Game\\Data\\Meshes\\foo:bar",root,leaf));
    assert(!under(L"Z:\\Stock Game\\Data\\Meshes",root,leaf));
    std::wstring wire;
    assert(!pack(wire,L"..",FILE_ATTRIBUTE_DIRECTORY));
    assert(!pack(wire,L"bad",FILE_ATTRIBUTE_REPARSE_POINT|FILE_ATTRIBUTE_DIRECTORY));
    assert(!pack(wire,L"bad\\x.txt",FILE_ATTRIBUTE_NORMAL));
    assert(pack(wire,L"하위 폴더",FILE_ATTRIBUTE_DIRECTORY));
    auto first=wire.size();
    assert(pack(wire,L"모션.hkx",0x20020));
    Table table;
    auto add=[&](std::wstring_view p,std::wstring_view w){
        return table.add(&table,p.data(),static_cast<unsigned>(p.size()),
                         w.data(),static_cast<unsigned>(w.size()));
    };
    assert(add(L"",wire));
    assert(add(L"Actors\\폴더",wire));
    assert(add(L"actors\\폴더",wire));
    assert(table.duplicates==1);
    assert(!add(L"Actors\\폴더",L""));
    assert(add(L"Empty",L""));
    auto yes=[](std::wstring_view,unsigned){return true;};
    assert(!table.list(L"missing",yes) && table.list(L"empty",yes));
    std::vector<std::wstring> order;
    std::vector<unsigned> attrs;
    assert(table.list(L"ACTORS\\폴더",[&](std::wstring_view name,unsigned flags){
        order.emplace_back(name);attrs.push_back(flags);return true;
    }));
    assert(order.size()==2 && order[0]==L"하위 폴더" && order[1]==L"모션.hkx");
    assert(attrs[0]==FILE_ATTRIBUTE_DIRECTORY && attrs[1]==0x20020);
    for(size_t i=1;i<wire.size();++i){
        assert(unpack(std::wstring_view(wire).substr(0,i),yes)==(i==first));
    }
    assert(!unpack(wire,[](std::wstring_view,unsigned){return false;}));
    wire[2]=0;
    assert(!unpack(wire,yes));
}
