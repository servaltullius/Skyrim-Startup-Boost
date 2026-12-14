// SPDX-License-Identifier: GPL-3.0-or-later
#include <string>
#include <cstdint>
#include "Absent.h"
namespace StartupTree {
struct Watch {
    HANDLE parent{INVALID_HANDLE_VALUE},data{INVALID_HANDLE_VALUE};
    std::wstring parentPath,dataPath;
    std::array<std::wstring,5> missing{};
    bool stopped{};
    std::uint64_t attempts{},hits{},signals{},uncertain{};
    void close() noexcept {
        stopped=true;
        for(auto* h:{&parent,&data}) {
            if (*h!=INVALID_HANDLE_VALUE) {
                ::FindCloseChangeNotification(*h);
                *h=INVALID_HANDLE_VALUE;
            }
        }
    }
    bool available() noexcept {
        if (stopped || parent==INVALID_HANDLE_VALUE || data==INVALID_HANDLE_VALUE) return false;
        if (::WaitForSingleObject(parent,0)==WAIT_TIMEOUT && ::WaitForSingleObject(data,0)==WAIT_TIMEOUT)
            return true;
        ++signals;
        close();
        return false;
    }
    template<class Missing>
    bool lookup(Tree t, Missing&& test) noexcept {
        if (stopped || t.slot<0 || t.slot>=static_cast<int>(missing.size())) return false;
        ++attempts;
        try {
            if (parent==INVALID_HANDLE_VALUE) {
                parentPath.assign(t.parent);
                dataPath.assign(t.data);
                parent=::FindFirstChangeNotificationW(parentPath.c_str(),FALSE,FILE_NOTIFY_CHANGE_DIR_NAME);
                if (parent==INVALID_HANDLE_VALUE) { ++uncertain; close(); return false; }
                data=::FindFirstChangeNotificationW(dataPath.c_str(),FALSE,
                           FILE_NOTIFY_CHANGE_FILE_NAME|FILE_NOTIFY_CHANGE_DIR_NAME|FILE_NOTIFY_CHANGE_ATTRIBUTES);
                if (data==INVALID_HANDLE_VALUE) { ++uncertain; close(); return false; }
            }
            if (t.data!=dataPath || !available()) return false;
            auto& proof=missing[static_cast<std::size_t>(t.slot)];
            if (proof.empty()) {
                std::wstring top(t.top);
                if (!test(top) || !available()) return false;
                proof=std::move(top);
            }
            if (proof!=t.top) return false;
            ++hits;
            return true;
        } catch (...) {
            ++uncertain;
            close();
            return false;
        }
    }
};
inline Watch watch;
struct Counts {
    std::uint64_t entered{},eligible{},noSource{},dot{},slash{},first{},finalName{},different{},second{},exact{};
};
inline Counts stats;
inline bool enabled{};
}
