#pragma once
#include <windows.h>
#include <string>
#include <cstdint>
#include <algorithm>
#include <utility>

// One short lived watch, armed BEFORE the first read. Never clear its signal.
// A signal, an unsupported mount or even an ambiguous wait disables reuse.
namespace startup::dirs {
struct Identity {
    DWORD volume,high,low;
    bool operator==(const Identity&) const = default;
};
inline bool identify(const std::wstring& root, Identity& id) noexcept {
    HANDLE h=::CreateFileW(root.c_str(),FILE_READ_ATTRIBUTES,
        FILE_SHARE_READ|FILE_SHARE_WRITE|FILE_SHARE_DELETE,nullptr,OPEN_EXISTING,
        FILE_FLAG_BACKUP_SEMANTICS|FILE_FLAG_OPEN_REPARSE_POINT,nullptr);
    if(h==INVALID_HANDLE_VALUE)return false;
    BY_HANDLE_FILE_INFORMATION info{};
    const bool ok=::GetFileInformationByHandle(h,&info)!=FALSE;
    ::CloseHandle(h);
    if(!ok || !(info.dwFileAttributes&FILE_ATTRIBUTE_DIRECTORY) ||
       (info.dwFileAttributes&FILE_ATTRIBUTE_REPARSE_POINT))return false;
    id={info.dwVolumeSerialNumber,info.nFileIndexHigh,info.nFileIndexLow};
    return id.high||id.low;
}
class Watch {
    HANDLE handle{INVALID_HANDLE_VALUE};
    Identity id{};
    std::wstring path;
public:
    Watch()=default;
    Watch(const Watch&)=delete;
    Watch& operator=(const Watch&)=delete;
    ~Watch(){reset();}
    void reset() noexcept {
        auto h=std::exchange(handle,INVALID_HANDLE_VALUE);
        if(h!=INVALID_HANDLE_VALUE)::FindCloseChangeNotification(h);
    }
    DWORD status(const std::wstring& root) const noexcept {
        Identity now{};
        if(handle==INVALID_HANDLE_VALUE)return 51;
        if(path!=root)return 52;
        if(!identify(root,now) || !(now==id))return 53;
        const auto state=::WaitForSingleObject(handle,0);
        if(state==WAIT_TIMEOUT)return 0;
        return state==WAIT_OBJECT_0?54:55;
    }
    bool clean(const std::wstring& root) const noexcept {return status(root)==0;}

    // The scanner has signalled completion before it gets here. Exiting the
    // initiating thread early can signal the notification even on a clean root.
    // Only this thread waits. Do not hold an SRW lock, delay linking or start
    // a watcher thread per mod. Check the same 15s limit as takePreScannedMods.
    template<class Pending>
    static void retain(Pending pending,ULONGLONG limit=15000) noexcept {
        const auto start=::GetTickCount64();
        while(pending() && ::GetTickCount64()-start<limit)::Sleep(32);
    }
    bool begin(const std::wstring& root) noexcept {
        reset();
        try {
            if(root.size()>=MAX_PATH||root.size()<=3||root[1]!=L':'||root[2]!=L'\\')return false;
            std::wstring drive=root.substr(0,3);
            wchar_t filesystem[32]{};
            if(::GetDriveTypeW(drive.c_str())!=DRIVE_FIXED ||
               !::GetVolumeInformationW(drive.c_str(),nullptr,0,nullptr,nullptr,nullptr,filesystem,32) ||
               wcscmp(filesystem,L"NTFS")!=0)return false;
            for(size_t n=3;n<root.size();++n)if(root[n]==L'\\'){
                DWORD attr=::GetFileAttributesW(root.substr(0,n).c_str());
                if(attr==INVALID_FILE_ATTRIBUTES||(attr&FILE_ATTRIBUTE_REPARSE_POINT))return false;
            }
            if(!identify(root,id))return false;
            path=root;
            handle=::FindFirstChangeNotificationW(path.c_str(),TRUE,
                FILE_NOTIFY_CHANGE_FILE_NAME|FILE_NOTIFY_CHANGE_DIR_NAME|FILE_NOTIFY_CHANGE_ATTRIBUTES|
                FILE_NOTIFY_CHANGE_SIZE|FILE_NOTIFY_CHANGE_LAST_WRITE|FILE_NOTIFY_CHANGE_CREATION|
                FILE_NOTIFY_CHANGE_SECURITY);
            if(clean(root))return true;
        }catch(...){}
        reset();
        return false;
    }
};
} // namespace startup::dirs
