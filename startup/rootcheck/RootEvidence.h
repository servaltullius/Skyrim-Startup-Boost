// SPDX-License-Identifier: GPL-3.0-or-later
#pragma once
#include <Windows.h>
#include <array>
#include <atomic>
#include <cstdint>
#include <string>
#include "Path.h"

namespace startup::roots {
enum class Mode:unsigned { off,audit,fast };
enum class Choice { original,compare,missing };
struct Preserve {
    DWORD old{GetLastError()};
    ~Preserve(){SetLastError(old);}
};
struct Lock {
    SRWLOCK& m;
    explicit Lock(SRWLOCK& s):m(s){AcquireSRWLockExclusive(&m);}
    ~Lock(){ReleaseSRWLockExclusive(&m);}
    Lock(const Lock&)=delete;
    Lock& operator=(const Lock&)=delete;
};
struct Stats {
    unsigned armed{},probed{},absent{},changes{},failed{},examined{},eligible{},used{},
             relative{},checked{},different{},pending{},foreign{};
};
struct Evidence {
private:
    SRWLOCK gate=SRWLOCK_INIT;
    std::atomic<Mode> state{Mode::off};
    std::array<HANDLE,2> events{INVALID_HANDLE_VALUE,INVALID_HANDLE_VALUE};
    struct Top { std::wstring name; bool missing{}; unsigned matches{}; };
    std::array<Top,64> table{};
    Stats counts;
    std::wstring base;
    bool started{},physicalStatus{};
    unsigned occupied{};
    bool changedBelowRoot() noexcept {
        // Only this generation of negative information is retired. A moved
        // Data directory or an error still stops the experiment completely.
        const auto status=::WaitForMultipleObjects(2,events.data(),FALSE,0);
        if(status==WAIT_TIMEOUT)return false;
        if(status<2)++counts.changes;else ++counts.failed;
        if(status==1 && counts.changes<=32 && ::FindNextChangeNotification(events[1])){
            occupied=0;
            if(::WaitForMultipleObjects(2,events.data(),FALSE,0)==WAIT_TIMEOUT)return true;
        }
        close();
        return true;
    }
    void close() noexcept {
        state.store(Mode::off,std::memory_order_release);
        for(auto& h:events)if(h!=INVALID_HANDLE_VALUE) {
            ::FindCloseChangeNotification(h);
            h=INVALID_HANDLE_VALUE;
        }
    }
    bool stable() noexcept {
        auto status=::WaitForMultipleObjects(2,events.data(),FALSE,0);
        if(status==WAIT_TIMEOUT)return true;
        if(status<2)++counts.changes;else ++counts.failed;
        close();
        return false;
    }
    static bool directory(const std::wstring& dir) noexcept {
        const auto attrs=::GetFileAttributesW(dir.c_str());
        return attrs!=INVALID_FILE_ATTRIBUTES && (attrs&FILE_ATTRIBUTE_DIRECTORY) &&
               !(attrs&FILE_ATTRIBUTE_REPARSE_POINT);
    }
    bool arm() {
        if(base.size()<4 || base.size()>=240 || base[1]!=L':'||base[2]!=L'\\')return false;
        auto drive=base.substr(0,3);
        wchar_t kind[32]{};
        if(::GetDriveTypeW(drive.c_str())!=DRIVE_FIXED||
           !::GetVolumeInformationW(drive.c_str(),nullptr,0,nullptr,nullptr,nullptr,kind,32)||
           std::wstring_view(kind)!=L"NTFS")return false;
        for(auto p=base.find(L'\\',3);p!=Text::npos;p=base.find(L'\\',p+1))
            if(!directory(base.substr(0,p)))return false;
        if(!directory(base))return false;
        events[0]=::FindFirstChangeNotificationW(base.c_str(),FALSE,FILE_NOTIFY_CHANGE_DIR_NAME);
        auto data=base+L"\\Data";
        if(events[0]==INVALID_HANDLE_VALUE||!directory(data))return false;
        events[1]=::FindFirstChangeNotificationW(data.c_str(),FALSE,
            FILE_NOTIFY_CHANGE_FILE_NAME|FILE_NOTIFY_CHANGE_DIR_NAME|FILE_NOTIFY_CHANGE_ATTRIBUTES);
        return events[1]!=INVALID_HANDLE_VALUE && stable();
    }
public:
    // First call and physical lookups are made with MO2 rerouting suspended.
    // No new callbacks are registered. The session is single use and never persisted.
    void begin(Mode mode,Text dir,bool queryPhysical=false) noexcept {
        Preserve error;
        Lock guard(gate);
        if(started)return;
        started=true;
        physicalStatus=queryPhysical;
        if(mode==Mode::off)return;
        try{
            base.assign(dir);
            if(arm()){
                counts.armed=1;
                state.store(mode,std::memory_order_release);
                return;
            }
        }catch(...){}
        ++counts.failed;
        close();
    }
    // The caller still looks up the exact name and its parent in the live VFS.
    // The original test predicts FILE_NOT_FOUND with a virtual parent. The new
    // test predicts PATH_NOT_FOUND on disk, before MO2 corrects the final result.
    template<class Missing>
    Choice decide(Text input,Text normalized,bool parent,Missing physical) noexcept {
        if(state.load(std::memory_order_acquire)==Mode::off)return Choice::original;
        Preserve error;
        Lock guard(gate);
        const auto mode=state.load(std::memory_order_relaxed);
        if(mode==Mode::off)return Choice::original;
        ++counts.examined;
        if(!parent && !physicalStatus)return Choice::original;
        if(physicalStatus && input.size()>2 && input[0]==L'.' && separator(input[1]))
            input.remove_prefix(2);
        bool relative=false;
        const auto top=rootOf(base,input,normalized,relative);
        if(top.empty()){++counts.foreign;return Choice::original;}
        if(relative){
            wchar_t actual[MAX_PATH]{};
            const auto len=::GetCurrentDirectoryW(MAX_PATH,actual);
            if(!len||len>=MAX_PATH||base!=Text(actual,len))return Choice::original;
        }
        try {
            unsigned i=0;
            while(i<occupied && table[i].name!=top)++i;
            if(i>=table.size())return Choice::original;
            auto& item=table[i];
            if(i==occupied){
                item.matches=0;
                item.name.assign(top);
                item.missing=physical(base+L"\\Data\\"+item.name);
                ++occupied;
                ++counts.probed;
                if(item.missing)++counts.absent;
            }
            if(!item.missing || (physicalStatus?changedBelowRoot():!stable()))return Choice::original;
            ++counts.eligible;
            if(relative)++counts.relative;
            auto n=++item.matches;
            if(mode==Mode::audit || counts.pending || n<=8 || (n&127u)==0){
                ++counts.pending;
                return Choice::compare;
            }
            ++counts.used;
            return Choice::missing;
        }catch(...){
            ++counts.failed;
            close();
            return Choice::original;
        }
    }
    void compare(Choice c,bool success,DWORD errorCode) noexcept {
        if(c!=Choice::compare)return;
        Preserve error;
        Lock guard(gate);
        --counts.pending;
        ++counts.checked;
        const DWORD expected=physicalStatus?ERROR_PATH_NOT_FOUND:ERROR_FILE_NOT_FOUND;
        if(success || errorCode!=expected){
            ++counts.different;
            close();
        }
    }
    Stats stop() noexcept {
        Preserve error;
        Lock guard(gate);
        close();
        return counts;
    }
};
inline Evidence evidence;
} // namespace startup::roots
