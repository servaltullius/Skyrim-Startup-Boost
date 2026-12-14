// SPDX-License-Identifier: GPL-3.0-or-later
#pragma once
#include <atomic>
#include "Iterator.h"
namespace startup::stream {
// A name in the enumerated list need not resolve to a file or even the
// same type via the current profile. Reject the entire request in that case.
struct Status {
    std::atomic<unsigned> inspected{},missing{},reparse{},changed{},error{},longest{};
    bool accept(const Item& item,DWORD attr,DWORD last=0) noexcept {
        ++inspected;
        if(attr==INVALID_FILE_ATTRIBUTES){
            ++missing;
            unsigned none=0;
            error.compare_exchange_strong(none,static_cast<unsigned>(last));
            auto n=static_cast<unsigned>(item.path().native().size());
            auto prev=longest.load();
            while(prev<n && !longest.compare_exchange_weak(prev,n)){}
            return false;
        }
        constexpr DWORD excluded=FILE_ATTRIBUTE_REPARSE_POINT|FILE_ATTRIBUTE_DEVICE;
        if((attr|item.attributes)&excluded){++reparse;return false;}
        if((attr^item.attributes)&FILE_ATTRIBUTE_DIRECTORY){++changed;return false;}
        return true;
    }
    void check(const Item& item) {
        const DWORD attr=::GetFileAttributesW(item.path().c_str());
        const DWORD last=(attr==INVALID_FILE_ATTRIBUTES)?::GetLastError():ERROR_SUCCESS;
        if(!accept(item,attr,last))throw std::runtime_error("untrusted file attributes");
    }
};
struct Checked : Index {
    Status& status;
    Checked(const Table& t,fs::path path,Status& s):Index(t,std::move(path)),status(s){}
    auto range(const fs::path& path,bool recursive=false) const {
        auto result=Index::range(path,recursive);
        for(const auto& item:result)status.check(item);
        return result;
    }
};
} // namespace startup::stream
