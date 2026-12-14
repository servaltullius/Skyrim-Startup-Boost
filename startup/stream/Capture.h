// SPDX-License-Identifier: GPL-3.0-or-later
#pragma once
#include "Records.h"
namespace startup::stream {
struct Listing {
    std::wstring path,records;
    unsigned dots{},items{};
    bool invalid{},done{};
};
struct Session {
    std::wstring root;
    std::vector<Listing> rows;
    unsigned count{},units{};
    bool invalid{};
    explicit Session(const wchar_t* path):root(path){rows.reserve(16384);}
};
inline std::atomic<DWORD> owner{};
inline Session* capture{};
inline bool active() noexcept {
    const auto thread=owner.load(std::memory_order_relaxed);
    return thread && thread==::GetCurrentThreadId() && capture && !capture->invalid;
}
inline unsigned request(const UnicodeString& folder) noexcept {
    if(!active())return 0;
    auto& x=*capture;
    try{
        std::wstring_view relative;
        const std::wstring_view name(static_cast<LPCWSTR>(folder),folder.size());
        if(!under(name,x.root,relative))return 0;
        if(x.rows.size()>=64000){x.invalid=true;return 0;}
        x.rows.emplace_back();
        x.rows.back().path=relative;
        return static_cast<unsigned>(x.rows.size());
    }catch(...){x.invalid=true;return 0;}
}
inline void observe(unsigned id,const DirectoryRecordLayout& layout,
                    NTSTATUS status,std::span<const std::byte> data) noexcept {
    if(!id || !active())return;
    auto& x=*capture;
    if(id>x.rows.size())return;
    auto& row=x.rows[id-1];
    if(row.invalid || row.done)return;
    try{
        if(status==STATUS_NO_MORE_FILES){
            row.done=true;
            return;
        }
        if(status!=STATUS_SUCCESS || data.empty() ||
           (layout.informationClass!=FileBothDirectoryInformation &&
            layout.informationClass!=FileFullDirectoryInformation)){row.invalid=true;return;}
        while(!data.empty()){
            const DirectoryRecord rec(layout,data);
            if(rec.isTruncated() || data.size()<60 || (rec.fileNameLength()&1)){row.invalid=true;return;}
            const auto name=rec.fileNameView();
            if(name==L"." || name==L"..")row.dots|=name.size()==1?1u:2u;
            else{
                ULONG flags{};
                static_assert(offsetof(FILE_DIRECTORY_INFORMATION,FileAttributes)==56);
                std::memcpy(&flags,data.data()+56,sizeof(flags));
                if(!pack(row.records,name,flags)){row.invalid=true;return;}
                ++row.items;
                x.units+=static_cast<unsigned>(3+name.size());
                if(++x.count>600000 || x.units>(64u<<20)){x.invalid=true;return;}
            }
            const auto off=rec.nextEntryOffset();
            if(!off)return;
            if(off%2 || off<rec.size() || off>=data.size()){row.invalid=true;return;}
            data=data.subspan(off);
        }
    }catch(...){row.invalid=true;}
}
inline int control(unsigned verb,const wchar_t* root,Receive receive,
                   void* client,unsigned* stats) noexcept {
    const auto thread=::GetCurrentThreadId();
    if(!root || !stats || verb<1 || verb>3)return 1;
    try{
        if(verb==1){
            if(std::wcslen(root)>258 || std::wcslen(root)<4)return 2;
            auto fresh=std::make_unique<Session>(root);
            DWORD empty=0;
            if(!owner.compare_exchange_strong(empty,thread))return 3;
            capture=fresh.release();
            return 0;
        }
        if(owner.load()!=thread || !capture || capture->root!=root)return 4;
        std::unique_ptr<Session> session(std::exchange(capture,nullptr));
        owner.store(0);
        auto& x=*session;
        stats[0]=static_cast<unsigned>(x.rows.size());
        stats[1]=x.count;
        stats[2]=stats[3]=stats[4]=0;
        if(verb==3)return 0;
        if(x.invalid || !receive || !client)return 5;
        for(const auto& r:x.rows){
            if(r.invalid){++stats[2];continue;}
            if(!r.done || r.dots!=3){++stats[3];continue;}
            if(!receive(client,r.path.c_str(),static_cast<unsigned>(r.path.size()),
                        r.records.data(),static_cast<unsigned>(r.records.size())))return 6;
            ++stats[4];
        }
        return stats[4]?0:7;
    }catch(...){return 8;}
}
} // namespace startup::stream
extern "C" int WINAPI usvfsStartupDirectoryFeedV1(unsigned verb,const wchar_t* root,
   ::startup::stream::Receive receive,void* client,unsigned* stats) noexcept {
    return ::startup::stream::control(verb,root,receive,client,stats);
}
