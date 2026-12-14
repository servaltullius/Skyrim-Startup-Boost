#pragma once
#include <cstddef>
#include <array>
#include <filesystem>
#include <memory>
#include <mutex>
#include <string_view>

namespace startup::ahead {
// Consume the actual NTFS change records for two local directory trees.
// File names from this buffer are never logged. Overflow, malformed data,
// cancellation and unfamiliar short names invalidate the entire batch.
class WatchIO {
public:
    enum class Kind { Game, Mods };
    static bool touches(Kind which,std::wstring_view name) noexcept {
        if(name.empty() || name.size()>16384 || name.front()==L'\\' ||
           name.find_first_of(L":/*?")!=name.npos ||
           name.find(L'\0')!=name.npos)return true;
        const auto cut=name.find(L'\\');
        const auto parent=name.substr(0,cut);
        auto matches=[](std::wstring_view word,LPCWSTR target) noexcept{
            if(word.empty() || word.back()==L' ' || word.back()==L'.' ||
               word.find(L'~')!=word.npos)return true;
            auto result=::CompareStringOrdinal(word.data(),static_cast<int>(word.size()),target,-1,TRUE);
            return result==0 || result==CSTR_EQUAL;
        };
        if(which==Kind::Game && !matches(parent,L"data"))return false;
        if(cut==name.npos)return true;
        const auto tail=name.substr(cut+1);
        return matches(tail.substr(0,tail.find(L'\\')),L"meshes");
    }

    WatchIO()=default;
    WatchIO(const WatchIO&)=delete;
    WatchIO& operator=(const WatchIO&)=delete;
    ~WatchIO() {
        if(folder!=INVALID_HANDLE_VALUE){
            if(pending){
                ::CancelIoEx(folder,&request);
                DWORD size{};
                ::GetOverlappedResult(folder,&request,&size,TRUE);
            }
            ::CloseHandle(folder);
        }
        if(completion)::CloseHandle(completion);
    }
    bool open(const std::filesystem::path& where,Kind which,bool includeAccess=false) {
        access=includeAccess;
        if(!where.is_absolute() || where.native().size()>240 || folder!=INVALID_HANDLE_VALUE)return false;
        kind=which;
        folder=::CreateFileW(where.c_str(),FILE_LIST_DIRECTORY,
            FILE_SHARE_READ|FILE_SHARE_WRITE|FILE_SHARE_DELETE,nullptr,OPEN_EXISTING,
            FILE_FLAG_BACKUP_SEMANTICS|FILE_FLAG_OVERLAPPED|FILE_FLAG_OPEN_REPARSE_POINT,nullptr);
        if(folder==INVALID_HANDLE_VALUE){error=1;return false;}
        wchar_t path[512]{};
        auto n=::GetFinalPathNameByHandleW(folder,path,512,FILE_NAME_NORMALIZED|VOLUME_NAME_DOS);
        const auto wanted=L"\\\\?\\"+where.native();
        BY_HANDLE_FILE_INFORMATION info{};
        if(n==0 || n>=512 || ::CompareStringOrdinal(path,static_cast<int>(n),wanted.c_str(),-1,TRUE)!=CSTR_EQUAL ||
           !::GetFileInformationByHandle(folder,&info) ||
           (info.dwFileAttributes&FILE_ATTRIBUTE_REPARSE_POINT) || !(info.dwFileAttributes&FILE_ATTRIBUTE_DIRECTORY)){
            error=2;return false;
        }
        completion=::CreateEventW(nullptr,TRUE,FALSE,nullptr);
        if(!completion){error=3;return false;}
        return submit();
    }
    bool current() noexcept {
        return poll([this](std::wstring_view relative) noexcept{return touches(kind,relative);});
    }
    template<class Match> bool poll(Match&& match) noexcept {
        std::scoped_lock guard(lock);
        if(error || !pending)return false;
        for(unsigned i=0;i<128;++i){
            auto state=::WaitForSingleObject(completion,0);
            if(state==WAIT_TIMEOUT)return true;
            if(state!=WAIT_OBJECT_0){error=5;return false;}
            DWORD bytes{};
            if(!::GetOverlappedResult(folder,&request,&bytes,FALSE)){error=6;return false;}
            pending=false;
            if(!bytes || bytes>sizeof(storage)){error=7;return false;}
            std::size_t at{};
            while(at<bytes){
                constexpr std::size_t skip=offsetof(FILE_NOTIFY_INFORMATION,FileName);
                if(bytes-at<skip || at%alignof(DWORD)){error=8;return false;}
                const auto* row=reinterpret_cast<const FILE_NOTIFY_INFORMATION*>(storage.data()+at);
                auto length=row->FileNameLength;
                auto jump=row->NextEntryOffset;
                if(length==0 || length%sizeof(wchar_t) || length>bytes-at-skip ||
                   (jump && (jump<skip+length || jump>=bytes-at)) ||
                   row->Action<FILE_ACTION_ADDED || row->Action>FILE_ACTION_RENAMED_NEW_NAME){error=9;return false;}
                ++changes;
                if(match(std::wstring_view(row->FileName,length/sizeof(wchar_t)))){error=10+row->Action;return false;}
                if(!jump)break;
                at+=jump;
            }
            if(!submit())return false;
        }
        error=20;
        return false;
    }
    unsigned changes{},error{};
private:
    bool submit() noexcept {
        request={};
        request.hEvent=completion;
        constexpr DWORD mask=FILE_NOTIFY_CHANGE_FILE_NAME|FILE_NOTIFY_CHANGE_DIR_NAME|
            FILE_NOTIFY_CHANGE_ATTRIBUTES|FILE_NOTIFY_CHANGE_SIZE|FILE_NOTIFY_CHANGE_LAST_WRITE|
            FILE_NOTIFY_CHANGE_CREATION|FILE_NOTIFY_CHANGE_SECURITY;
        pending=::ResetEvent(completion) && ::ReadDirectoryChangesW(folder,storage.data(),
           static_cast<DWORD>(storage.size()),TRUE,mask | (access?FILE_NOTIFY_CHANGE_LAST_ACCESS:0),nullptr,&request,nullptr);
        if(!pending)error=4;
        return pending;
    }
    Kind kind{};
    bool pending{},access{};
    HANDLE folder{INVALID_HANDLE_VALUE}, completion{};
    OVERLAPPED request{};
    std::mutex lock;
    alignas(DWORD) std::array<std::byte,65536> storage{};
};
} // namespace startup::ahead
