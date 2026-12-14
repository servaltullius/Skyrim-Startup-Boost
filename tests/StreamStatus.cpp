// SPDX-License-Identifier: GPL-3.0-or-later
#define NOMINMAX
#include <Windows.h>
#include <cassert>
#include "../startup/stream/Status.h"
using namespace startup::stream;
int main(){
    Status s;
    Item file{L"item.hkx",FILE_ATTRIBUTE_ARCHIVE};
    Item folder{L"child",FILE_ATTRIBUTE_DIRECTORY};
    assert(s.accept(file,FILE_ATTRIBUTE_NORMAL));
    assert(s.accept(folder,FILE_ATTRIBUTE_DIRECTORY|FILE_ATTRIBUTE_READONLY));
    assert(!s.accept(file,FILE_ATTRIBUTE_DIRECTORY));
    assert(!s.accept(folder,FILE_ATTRIBUTE_NORMAL));
    assert(!s.accept(file,INVALID_FILE_ATTRIBUTES,ERROR_FILE_NOT_FOUND));
    assert(!s.accept(folder,INVALID_FILE_ATTRIBUTES,ERROR_PATH_NOT_FOUND));
    assert(!s.accept(file,FILE_ATTRIBUTE_REPARSE_POINT));
    assert(!s.accept(folder,FILE_ATTRIBUTE_DIRECTORY|FILE_ATTRIBUTE_REPARSE_POINT));
    assert(!s.accept(file,FILE_ATTRIBUTE_DEVICE));
    assert(s.inspected==9 && s.missing==2 && s.error==ERROR_FILE_NOT_FOUND);
    assert(s.longest==8 && s.reparse==3 && s.changed==2);
    Table t;
    assert(pack(t.contents[L""],L"never-there.hkx",FILE_ATTRIBUTE_ARCHIVE));
    Checked check(t,L"Data\\Meshes",s);
    bool threw=false;
    try{(void)check.range(L"Data\\Meshes");}catch(const std::runtime_error&){threw=true;}
    assert(threw && s.inspected==10 && s.missing==3);
}
