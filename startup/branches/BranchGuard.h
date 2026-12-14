// SPDX-License-Identifier: GPL-3.0-or-later
#pragma once
#include <Windows.h>
#include <array>
#include <atomic>
#include <string>
#include "BranchPath.h"

namespace startup::branches {
enum class Mode:unsigned { off,audit,fast };
enum class Decision:unsigned { original,compare,skip };
struct Ticket {
    Decision decision{};
    Region region{};
};
struct SaveError {
    const DWORD old=::GetLastError();
    ~SaveError(){::SetLastError(old);}
};
struct Hold {
    SRWLOCK& lock;
    explicit Hold(SRWLOCK& s):lock(s){::AcquireSRWLockExclusive(&lock);}
    ~Hold(){::ReleaseSRWLockExclusive(&lock);}
    Hold(const Hold&)=delete;
    Hold& operator=(const Hold&)=delete;
};
struct Stats {
    unsigned armed{},examined{},odd{},relative{},game{},data{},queries{},absent{},changes{},
        failed{},pending{},checked{},different{},used{},wrongCwd{},unknownStatus{};
};
class Session {
    struct Parent {std::wstring spelling;unsigned count{};bool absent{};};
    std::array<Parent,96> parents{};
    std::array<HANDLE,18> watches{};
    SRWLOCK gate=SRWLOCK_INIT;
    Stats st{};
    std::wstring base;
    std::atomic<Mode> state{Mode::off};
    unsigned count{},dirs{};
    bool initialized{};
    void clear() noexcept {
        while(dirs)::FindCloseChangeNotification(watches[--dirs]);
        count=0;
    }
    void stopLocked() noexcept {
        state.store(Mode::off,std::memory_order_release);
        clear();
    }
    bool watch(const std::wstring& path,DWORD flags) noexcept {
        if(dirs>=watches.size())return false;
        HANDLE h=::FindFirstChangeNotificationW(path.c_str(),FALSE,flags);
        if(!h||h==INVALID_HANDLE_VALUE)return false;
        watches[dirs++]=h;
        return true;
    }
    static bool ordinaryDirectory(const std::wstring& path) noexcept {
        const auto attr=::GetFileAttributesW(path.c_str());
        return attr!=INVALID_FILE_ATTRIBUTES&&(attr&FILE_ATTRIBUTE_DIRECTORY)&&
            !(attr&FILE_ATTRIBUTE_REPARSE_POINT);
    }
    static bool caseInsensitive(const std::wstring& path) noexcept {
        HANDLE h=::CreateFileW(path.c_str(),FILE_READ_ATTRIBUTES,
            FILE_SHARE_READ|FILE_SHARE_WRITE|FILE_SHARE_DELETE,nullptr,OPEN_EXISTING,
            FILE_FLAG_BACKUP_SEMANTICS|FILE_FLAG_OPEN_REPARSE_POINT,nullptr);
        if(h==INVALID_HANDLE_VALUE)return false;
        FILE_CASE_SENSITIVE_INFO info{};
        const bool ok=::GetFileInformationByHandleEx(h,FileCaseSensitiveInfo,&info,sizeof(info))&&
            !(info.Flags&FILE_CS_FLAG_CASE_SENSITIVE_DIR);
        ::CloseHandle(h);
        return ok;
    }
    DWORD status() noexcept {
        return dirs?::WaitForMultipleObjects(dirs,watches.data(),FALSE,0):WAIT_FAILED;
    }
    // Install each ancestor's nonrecursive watch before visiting its child.
    // A change discards all evidence, including alternate Data spellings.
    bool arm(){
        clear();
        if(base.size()<4||base.size()>220||base[1]!=L':'||base[2]!=L'\\')return false;
        const auto drive=base.substr(0,3);
        wchar_t kind[32]{};
        if(::GetDriveTypeW(drive.c_str())!=DRIVE_FIXED||
           !::GetVolumeInformationW(drive.c_str(),nullptr,0,nullptr,nullptr,nullptr,kind,32)||
           Text(kind)!=L"NTFS")return false;
        constexpr DWORD ancestry=FILE_NOTIFY_CHANGE_DIR_NAME|FILE_NOTIFY_CHANGE_SECURITY|
                                 FILE_NOTIFY_CHANGE_ATTRIBUTES;
        constexpr DWORD roots=ancestry|FILE_NOTIFY_CHANGE_FILE_NAME;
        if(!watch(drive,ancestry))return false;
        for(auto p=base.find(L'\\',3);p!=Text::npos;p=base.find(L'\\',p+1)){
            const auto ancestor=base.substr(0,p);
            if(!ordinaryDirectory(ancestor)||!watch(ancestor,ancestry))return false;
        }
        if(!ordinaryDirectory(base)||!watch(base,roots)||!caseInsensitive(base))return false;
        const auto data=base+L"\\Data";
        if(!ordinaryDirectory(data)||!watch(data,roots))return false;
        return status()==WAIT_TIMEOUT;
    }
public:
    // Session belongs to one startup in one game process. The caller uses the
    // same physical-only context as USVFS's built-in physical root snapshot.
    void begin(Mode mode,Text path) noexcept {
        SaveError preserve;
        Hold guard(gate);
        if(initialized)return;
        initialized=true;
        if(mode==Mode::off)return;
        try {
            base.assign(path);
            if(arm()){
                st.armed=1;
                state.store(mode,std::memory_order_release);
                return;
            }
        }catch(...){}
        ++st.failed;
        stopLocked();
    }
    template<class Physical>
    Ticket decide(Text input,Text normalized,Physical physical) noexcept {
        if(state.load(std::memory_order_acquire)==Mode::off)return {};
        SaveError preserve;
        const auto c=locate(base,input,normalized);
        Hold guard(gate);
        const auto mode=state.load(std::memory_order_relaxed);
        if(mode==Mode::off)return {};
        ++st.examined;
        if(c.region==Region::none){++st.odd;return {};}
        if(c.relative){
            wchar_t actual[MAX_PATH]{};
            auto size=::GetCurrentDirectoryW(MAX_PATH,actual);
            if(!size||size>=MAX_PATH||Text(actual,size)!=base){++st.wrongCwd;return {};}
        }
        try {
            unsigned i=0;
            while(i<count&&parents[i].spelling!=c.parent)++i;
            if(i>=parents.size())return {};
            auto& item=parents[i];
            if(i==count){
                item.spelling.assign(c.parent);
                item.count=0;
                const auto target=base+L"\\"+item.spelling;
                item.absent=physical([&](){
                    const auto bits=::GetFileAttributesW(target.c_str());
                    const auto last=::GetLastError();
                    if(bits==INVALID_FILE_ATTRIBUTES&&last!=ERROR_FILE_NOT_FOUND)++st.unknownStatus;
                    return bits==INVALID_FILE_ATTRIBUTES&&last==ERROR_FILE_NOT_FOUND;
                });
                ++count;++st.queries;
                if(item.absent)++st.absent;
            }
            // No positive or per-file result is cached. A stale 'present'
            // decision can only request the real Windows lookup.
            if(!item.absent)return {};
            const auto result=status();
            if(result!=WAIT_TIMEOUT){
                if(result<dirs&&++st.changes<=128&&physical([&](){return arm();}))return {};
                ++st.failed;
                stopLocked();
                return {};
            }
            if(c.relative)++st.relative;
            if(c.region==Region::game)++st.game;else ++st.data;
            const unsigned n=++item.count;
            if(mode==Mode::audit||n<=16||st.pending||(n&127u)==0){
                ++st.pending;
                return {Decision::compare,c.region};
            }
            ++st.used;
            return {Decision::skip,c.region};
        }catch(...){
            ++st.failed;
            stopLocked();
            return {};
        }
    }
    // Inspect the uncorrected, physical result. Leave correction for a live
    // virtual parent and all caller-visible return codes to the original code.
    void compare(Ticket t,bool success,DWORD code) noexcept {
        if(t.decision!=Decision::compare)return;
        SaveError preserve;
        Hold guard(gate);
        if(!st.pending||t.region==Region::none){++st.failed;stopLocked();return;}
        --st.pending;++st.checked;
        if(success||code!=ERROR_PATH_NOT_FOUND){
            ++st.different;
            stopLocked();
        }
    }
    Stats stop() noexcept {
        SaveError preserve;
        Hold guard(gate);
        stopLocked();
        return st;
    }
};
inline Session session;
} // namespace startup::branches
