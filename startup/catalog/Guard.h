// SPDX-License-Identifier: GPL-3.0-or-later
#pragma once
#include "WatchIO.h"
#include <atomic>

namespace startup::catalog {
// Never return metadata across launches. Every direct source is watched before
// reading it. Rename, attribute or file changes suppress the entire affected mod.
struct Guard {
    struct Change { std::array<wchar_t,260> key{}; };
    std::array<Change,256> changed{};
    unsigned count{};
    HANDLE parent{INVALID_HANDLE_VALUE};
    std::filesystem::path mods;
    std::wstring prefix;
    ahead::WatchIO watch;
    std::mutex mutex;
    ~Guard() {
        if(parent!=INVALID_HANDLE_VALUE)::FindCloseChangeNotification(parent);
    }
    bool arm(const std::filesystem::path& root) {
        if(!root.is_absolute() || root.native().size()>166 ||
           ::GetDriveTypeW(root.root_path().c_str())!=DRIVE_FIXED)return false;
        wchar_t fsName[64]{};
        if(!::GetVolumeInformationW(root.root_path().c_str(),nullptr,0,nullptr,nullptr,nullptr,fsName,64) ||
           _wcsicmp(fsName,L"NTFS")!=0)return false;
        parent=::FindFirstChangeNotificationW(root.c_str(),FALSE,FILE_NOTIFY_CHANGE_DIR_NAME);
        if(parent==INVALID_HANDLE_VALUE)return false;
        mods=root/L"mods";
        prefix=mods.native()+L"\\";
        return watch.open(mods,ahead::WatchIO::Kind::Mods,true);
    }
    std::wstring_view mod(std::wstring_view path) const noexcept {
        if(path.size()<=prefix.size() || path.size()>=MAX_PATH || path[1]!=L':' ||
           ::CompareStringOrdinal(path.data(),static_cast<int>(prefix.size()),prefix.data(),
               static_cast<int>(prefix.size()),TRUE)!=CSTR_EQUAL)return {};
        path.remove_prefix(prefix.size());
        const auto src=path.substr(0,path.find(L'\\'));
        while(!path.empty()){
            auto n=path.find(L'\\');
            auto part=path.substr(0,n);
            if(part.empty() || part.back()==L'.' || part.back()==L' ' ||
               part.find_first_of(L"/:*?~")!=part.npos || part.find(L'\0')!=part.npos)return {};
            if(n==path.npos)break;
            path.remove_prefix(n+1);
        }
        return src;
    }
    bool busy(std::wstring_view entry) noexcept {
        auto len=entry.find(L'\\');
        auto component=entry.substr(0,len);
        if(component.empty() || component.size()>=260 || component.find_first_of(L"~:/*?")!=component.npos ||
           component.find(L'\0')!=component.npos || component.back()==L'.' || component.back()==L' ')return true;
        for(unsigned i=0;i<count;++i)
            if(component==changed[i].key.data())return false;
        if(count==changed.size())return true;
        auto& key=changed[count++].key;
        std::copy(component.begin(),component.end(),key.begin());
        return false;
    }
    bool valid(std::wstring_view modName) noexcept {
        std::scoped_lock lock(mutex);
        if(modName.empty() || ::WaitForSingleObject(parent,0)!=WAIT_TIMEOUT ||
           !watch.poll([this](std::wstring_view s) noexcept { return busy(s); }))return false;
        for(unsigned i=0;i<count;++i){
            auto r=::CompareStringOrdinal(modName.data(),static_cast<int>(modName.size()),changed[i].key.data(),-1,TRUE);
            if(!r || r==CSTR_EQUAL)return false;
        }
        return true;
    }
};
}
