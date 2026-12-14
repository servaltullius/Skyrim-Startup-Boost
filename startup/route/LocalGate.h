#pragma once
#include <windows.h>
#include <mutex>
#include <string_view>
#include <iterator>

namespace startup::route {
// A process-local experiment. The shared tree's read/write guards remain in place.
// Construction and selection happen before the context is published, not mid-scan.
inline bool selected(std::wstring_view exe,std::wstring_view toggle) noexcept {
    if (toggle!=L"1") return false;
    constexpr auto target=std::wstring_view(L"skyrimse.exe");
    exe.remove_prefix(exe.find_last_of(L"/\\")+1);
    if(exe.size()!=target.size()) return false;
    for(std::size_t i=0;i<target.size();++i){
        auto c=exe[i];
        if(c>=L'A' && c<=L'Z') c+=32;
        if(c!=target[i])return false;
    }
    return true;
}
inline constexpr wchar_t trialEvent[]=L"Local\\SkyrimStartupRoutingBench_v2";
inline bool requested() noexcept {
    auto handle=OpenEventW(SYNCHRONIZE,FALSE,trialEvent);
    if (!handle) return false;
    const bool result=WaitForSingleObject(handle,0)==WAIT_OBJECT_0;
    CloseHandle(handle);
    return result;
}
inline bool configured() noexcept {
    wchar_t path[1024]{};
    auto error=GetLastError();
    auto n=GetModuleFileNameW(nullptr,path,static_cast<DWORD>(std::size(path)));
    const bool result=n>0 && n<std::size(path) && selected({path,n},L"1") && requested();
    SetLastError(error);
    return result;
}
class Gate {
    std::recursive_mutex local;
    const bool opt;
public:
    explicit Gate(bool mode) :opt(mode){}
    bool enabled() const noexcept { return opt; }
    template<class M> void enter(M& fallback) {
        if(!opt) {fallback.wait(200);return;}
        local.lock();
    }
    template<class M> void leave(M& fallback) {
        if(!opt) {fallback.signal();return;}
        local.unlock();
    }
};
inline Gate& gate() {
    static Gate choice(configured());
    return choice;
}
} // namespace startup::route
