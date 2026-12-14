// Used only by the controlled, process-local compiler training build.
// The release DLL does not include this file or depend on the profiler.
#pragma once
#include "TrainingTarget.h"
#include <Windows.h>
#include <bcrypt.h>
#include <array>
#include <algorithm>
#include <filesystem>
#include <vector>
#pragma comment(lib, "bcrypt.lib")

namespace startup::compiler {
struct File {
    HANDLE value{INVALID_HANDLE_VALUE};
    ~File() {if(value!=INVALID_HANDLE_VALUE)CloseHandle(value);}
    File()=default;
    File(const File&)=delete;
};

inline bool train() noexcept {
    namespace fs=std::filesystem;
    try {
        if(!fs::equivalent(fs::current_path(),gameRoot) || !fs::is_directory(output) ||
           GetModuleHandleW(L"pgort140.dll")!=nullptr)return false;
        SetLastError(ERROR_SUCCESS);
        if(GetEnvironmentVariableW(L"VCPROFILE_PATH",nullptr,0)!=0 ||
           GetLastError()!=ERROR_ENVVAR_NOT_FOUND)return false;
        const auto flags=GetFileAttributesW(output);
        if(flags==INVALID_FILE_ATTRIBUTES || (flags&FILE_ATTRIBUTE_REPARSE_POINT))return false;
        if(!fs::path(runtimeLibrary).is_absolute() || !fs::path(output).is_absolute() ||
           fs::path(runtimeLibrary).filename()!=L"pgort140.dll")return false;
        File f;
        f.value=CreateFileW(runtimeLibrary,GENERIC_READ,FILE_SHARE_READ,nullptr,OPEN_EXISTING,
                            FILE_FLAG_OPEN_REPARSE_POINT,nullptr);
        if(f.value==INVALID_HANDLE_VALUE)return false;
        BY_HANDLE_FILE_INFORMATION stat{};
        if(!GetFileInformationByHandle(f.value,&stat) || stat.nFileSizeHigh || !stat.nFileSizeLow ||
           stat.nFileSizeLow>2*1024*1024 ||
           (stat.dwFileAttributes&(FILE_ATTRIBUTE_DIRECTORY|FILE_ATTRIBUTE_REPARSE_POINT)))return false;
        std::vector<unsigned char> bytes(stat.nFileSizeLow);
        DWORD got=0;
        std::array<unsigned char,32> digest{};
        if(!ReadFile(f.value,bytes.data(),stat.nFileSizeLow,&got,nullptr) || got!=stat.nFileSizeLow ||
           BCryptHash(BCRYPT_SHA256_ALG_HANDLE,nullptr,0,bytes.data(),got,digest.data(),32)!=0 ||
           !std::equal(digest.begin(),digest.end(),expected.begin(),expected.end()))return false;
        if(!SetEnvironmentVariableW(L"VCPROFILE_PATH",output))return false;
        // Use only the checked, local Microsoft profiling runtime. Keep it
        // referenced until the training process exits and writes its counters.
        auto loaded=LoadLibraryExW(runtimeLibrary,nullptr,
                                   LOAD_LIBRARY_SEARCH_DLL_LOAD_DIR | LOAD_LIBRARY_SEARCH_SYSTEM32);
        if(!loaded || GetModuleHandleW(L"pgort140.dll")!=loaded){
            SetEnvironmentVariableW(L"VCPROFILE_PATH",nullptr);
            return false;
        }
        return true;
    } catch(...) { return false; }
}

// Only those local training images export this opt-in callback. Each one
// has its own pgobootrun entry point. A sweep in the coordinator alone
// cannot collect the other DLLs' profiles.
inline bool ready=false;
inline void capture() {
    using Take=void(*)() noexcept;
    constexpr const char* clients[]{
        "FasterSaveAndStartupLoading.dll","PGLite.dll","po3_KeywordItemDistributor.dll",
        "OpenAnimationReplacer.dll","Modex.dll"};
    unsigned total=0;
    for(auto n:clients) {
        auto client=GetModuleHandleA(n);
        if(!client)continue;
        if(auto call=reinterpret_cast<Take>(GetProcAddress(client,"ZStartupProfileMenuV1"))) {
            call();
            ++total;
        }
    }
    std::error_code ec;
    unsigned files=0;
    for(auto it=std::filesystem::directory_iterator(output,ec);
        !ec && it!=std::filesystem::directory_iterator{};it.increment(ec)) {
        if(it->path().extension()==L".pgc" &&
           it->path().filename().native().find(L"-Startup!")!=std::wstring::npos)++files;
    }
    SKSE::log::info("TrainingMenu1 pid={} calls={} files={} err={}",
                    GetCurrentProcessId(),total,files,ec.value());
}
struct MainMenu final : RE::BSTEventSink<RE::MenuOpenCloseEvent> {
    bool called=false;
    RE::BSEventNotifyControl ProcessEvent(const RE::MenuOpenCloseEvent* e,
        RE::BSTEventSource<RE::MenuOpenCloseEvent>*) override {
        if(!called && e && e->opening && e->menuName==RE::MainMenu::MENU_NAME) {
            called=true;
            try{capture();}catch(...){SKSE::log::error("Training capture unavailable");}
        }
        return RE::BSEventNotifyControl::kContinue;
    }
};
inline void registerMenu(SKSE::MessagingInterface::Message* msg){
    if(ready && msg && msg->type==SKSE::MessagingInterface::kDataLoaded){
        ready=false;
        static MainMenu sink;
        if(auto* ui=RE::UI::GetSingleton())ui->AddEventSink(&sink);
    }
}
} // namespace startup::compiler
