// SPDX-License-Identifier: GPL-3.0-or-later
#define NOMINMAX
#include <Windows.h>
#include <cassert>
#include "../startup/attributes/Projection.h"
using namespace startup::projection;
struct Basic{
    LARGE_INTEGER CreationTime,LastAccessTime,LastWriteTime,ChangeTime;
    DWORD FileAttributes;
};
struct Full{
    LARGE_INTEGER CreationTime,LastAccessTime,LastWriteTime,ChangeTime,AllocationSize,EndOfFile;
    DWORD FileAttributes;
};
struct Directory{
    DWORD NextEntryOffset,FileIndex;
    LARGE_INTEGER CreationTime,LastAccessTime,LastWriteTime,ChangeTime,EndOfFile,AllocationSize;
    DWORD FileAttributes;
};
int main(){
    static_assert(offsetof(Directory,FileAttributes)==56);
    Directory d{};
    d.CreationTime.QuadPart=1001;
    d.LastAccessTime.QuadPart=1234;
    d.LastWriteTime.QuadPart=2244;
    d.ChangeTime.QuadPart=3876;
    d.EndOfFile.QuadPart=(1LL<<34)+1;
    d.AllocationSize.QuadPart=(1LL<<34)+4096;
    d.FileAttributes=FILE_ATTRIBUTE_NORMAL;
    auto raw=reinterpret_cast<const std::byte*>(&d);
    Metadata sample{};
    assert(!Metadata::decode(nullptr,60,sample)&&!Metadata::decode(raw,59,sample));
    assert(Metadata::decode(raw,60,sample));
    assert(sample.created==1001 && sample.accessed==1234 && sample.written==2244 && sample.changed==3876);
    Basic basicInfo{};
    Full fullInfo{};
    sample.project(basicInfo);
    sample.project(fullInfo);
    assert(basicInfo.FileAttributes==FILE_ATTRIBUTE_NORMAL);
    assert(fullInfo.AllocationSize.QuadPart==d.AllocationSize.QuadPart && fullInfo.EndOfFile.QuadPart==d.EndOfFile.QuadPart);
    assert(sample.same(basicInfo)&&sample.same(fullInfo));
    fullInfo.AllocationSize.QuadPart++;
    assert(!sample.same(fullInfo));
    basicInfo.ChangeTime.QuadPart++;
    assert(!sample.same(basicInfo));
    sample.project(basicInfo);
    basicInfo.FileAttributes=FILE_ATTRIBUTE_HIDDEN;
    assert(!sample.same(basicInfo));
    for(auto attr:{0u,0x10u,0x400u,0x1000u,0x800u,0x120u}){
        d.FileAttributes=attr;
        assert(!Metadata::decode(raw,sizeof d,sample));
    }
    d.FileAttributes=FILE_ATTRIBUTE_ARCHIVE|FILE_ATTRIBUTE_READONLY;
    assert(Metadata::decode(raw,sizeof d,sample));
    d.EndOfFile.QuadPart=-1;
    assert(!Metadata::decode(raw,sizeof d,sample));
    assert(path(L"\\??\\G:\\mods\\a\\a.esp")==L"G:\\mods\\a\\a.esp");
    assert(path(L"G:\\mods\\a\\a.esp").empty() && path(L"\\??\\G:\\mods\\a\\").empty());
    assert(path(L"\\??\\UNC\\share\\file").empty());
    assert(path(std::wstring_view(L"\\??\\G:\\x\0y",10)).empty());
    Proof<1> a{},b{};
    assert(!a.confirmed(raw)&&!a.confirmed(nullptr));
    a.note(raw);
    assert(a.confirmed(raw)&&!b.confirmed(raw));
    a.note(raw+2);
    assert(!a.confirmed(raw) && a.confirmed(raw+2));
    a.forget(raw+2);
    assert(!a.confirmed(raw+2));
}
