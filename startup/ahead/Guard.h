#pragma once
#include <array>
#include "WatchIO.h"
#include <filesystem>
#include <string>
#include <string_view>

// A short-lived view, scoped to files read during one startup. If there is
// any doubt about provenance use ordinary live reads. Not a persistent cache.
namespace startup::ahead {
namespace fs=std::filesystem;
struct Notify {
    HANDLE handle{INVALID_HANDLE_VALUE};
    Notify()=default;
    Notify(const Notify&)=delete;
    Notify& operator=(const Notify&)=delete;
    ~Notify() { if(handle!=INVALID_HANDLE_VALUE)::FindCloseChangeNotification(handle); }
    bool open(const fs::path& path,bool subtree) noexcept {
        const auto info=::GetFileAttributesW(path.c_str());
        if (info==INVALID_FILE_ATTRIBUTES || !(info&FILE_ATTRIBUTE_DIRECTORY) ||
            (info&FILE_ATTRIBUTE_REPARSE_POINT))return false;
        constexpr auto mask=FILE_NOTIFY_CHANGE_FILE_NAME | FILE_NOTIFY_CHANGE_DIR_NAME |
            FILE_NOTIFY_CHANGE_ATTRIBUTES | FILE_NOTIFY_CHANGE_SIZE | FILE_NOTIFY_CHANGE_LAST_WRITE |
            FILE_NOTIFY_CHANGE_CREATION | FILE_NOTIFY_CHANGE_SECURITY;
        handle=::FindFirstChangeNotificationW(path.c_str(),subtree,subtree? mask:FILE_NOTIFY_CHANGE_DIR_NAME);
        return handle!=INVALID_HANDLE_VALUE;
    }
    bool current() const noexcept {
        return handle!=INVALID_HANDLE_VALUE && ::WaitForSingleObject(handle,0)==WAIT_TIMEOUT;
    }
};

struct Guard {
    using View=int(WINAPI*)(unsigned,const wchar_t*,const wchar_t*,unsigned*);
    View view{};
    fs::path base,branch;
    std::wstring watched;
    std::array<Notify,2> monitors;
    WatchIO gameChanges,modsChanges;
    int first{-1},second{-1};
    unsigned nodes{},nodes2{};
    bool captured{};
    ~Guard(){ if(captured){unsigned ignored{};view(3,branch.c_str(),watched.c_str(),&ignored);} }

    unsigned changed() noexcept {
        unsigned flags{};
        for(std::size_t i=0;i<monitors.size();++i)
            if(!monitors[i].current()) flags|=1u<<i;
        if(!gameChanges.current())flags|=4;
        if(!modsChanges.current())flags|=8;
        return flags;
    }
    int arm() {
        const auto vfs=::GetModuleHandleW(L"usvfs_x64.dll");
        if(!vfs)return 20;
        view=reinterpret_cast<View>(::GetProcAddress(vfs,"usvfsStartupViewV2"));
        if(!view)return 21;
        base=fs::current_path();
        if(!base.is_absolute() || base.native().size()>210 ||
           ::GetDriveTypeW(base.root_path().c_str())!=DRIVE_FIXED)return 22;
        const auto root=base.parent_path();
        const auto sources=root/L"mods",extra=root/L"overwrite", data=base/L"Data";
        branch=data/L"meshes";
        watched=sources.native()+L"\\";
        if(!monitors[0].open(root,false))return 23;
        if(!gameChanges.open(base,WatchIO::Kind::Game))return 24;
        if(!modsChanges.open(sources,WatchIO::Kind::Mods))return 25;
        const auto dataInfo=::GetFileAttributesW(data.c_str());
        if(dataInfo==INVALID_FILE_ATTRIBUTES || !(dataInfo&FILE_ATTRIBUTE_DIRECTORY) ||
           (dataInfo&FILE_ATTRIBUTE_REPARSE_POINT))return 26;
        if(!monitors[1].open(extra,false))return 27;
        // Other layouts are valid in MO2 but require independent monitors.
        const auto other=extra/L"meshes";
        if(::GetFileAttributesW(other.c_str())!=INVALID_FILE_ATTRIBUTES)return 28;
        if(auto ec=::GetLastError();ec!=ERROR_FILE_NOT_FOUND && ec!=ERROR_PATH_NOT_FOUND)return 29;
        const auto result=view(1,branch.c_str(),watched.c_str(),&nodes);
        captured=result==0;
        return result;
    }
    int verify() {
        if(!captured)return 30;
        if(fs::current_path()!=base)return 31;
        return view(2,branch.c_str(),watched.c_str(),&nodes2);
    }
};
} // namespace startup::ahead
