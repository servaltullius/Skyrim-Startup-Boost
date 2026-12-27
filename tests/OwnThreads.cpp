// Compare the thread list MinHook gets with the Toolhelp snapshot it replaces.
#define OWN_THREADS_LIMIT 256
#include "../startup/suite/OwnThreads.h"
#undef CreateToolhelp32Snapshot
#undef Thread32First
#undef Thread32Next
#undef CloseHandle
#include <chrono>
#include <cstdio>
#include <set>
#include <vector>

#define CHECK(x) do { if (!(x)) { std::printf("FAIL %d error=%lu\n",__LINE__,GetLastError()); return 1; } } while(false)
using Ids=std::set<DWORD>;

template<class Create,class Entry,class Close>
static Ids walk(Create create,Entry entry,Close close,DWORD& error) {
    Ids ids;
    const auto snapshot=create(TH32CS_SNAPTHREAD,0);
    THREADENTRY32 te{sizeof(te)};
    for (BOOL ok=entry(snapshot,&te,TRUE);ok;ok=entry(snapshot,&te,FALSE)) {
        if (te.th32OwnerProcessID==GetCurrentProcessId()) ids.insert(te.th32ThreadID);
        te.dwSize=sizeof(te);
    }
    error=GetLastError();
    return close(snapshot) ? ids : Ids{};
}
static Ids own(DWORD& error) { return walk(OwnThreadsSnapshot,OwnThreadsEntry,OwnThreadsClose,error); }
static Ids real(DWORD& error) {
    return walk(CreateToolhelp32Snapshot,[](HANDLE h,LPTHREADENTRY32 e,BOOL first) {
        return first ? Thread32First(h,e) : Thread32Next(h,e);
    },CloseHandle,error);
}
static DWORD WINAPI wait(void* event) { return WaitForSingleObject(event,INFINITE); }

int main() {
    const auto stop=CreateEventW(nullptr,TRUE,FALSE,nullptr);
    CHECK(stop);
    DWORD error{};
    std::vector<HANDLE> threads;
    std::vector<DWORD> ids;
    const auto start=[&](DWORD flags) {
        DWORD id{};
        threads.push_back(CreateThread(nullptr,65536,wait,stop,flags|STACK_SIZE_PARAM_IS_A_RESERVATION,&id));
        ids.push_back(id);
        return threads.back()!=nullptr;
    };
    for (int i=0;i<100;++i) CHECK(start(i%10 ? 0 : CREATE_SUSPENDED));
    int same{};
    for (int round=0;round<40;++round) {
        const auto before=real(error);
        SetLastError(0);
        const auto list=own(error);
        CHECK(error==ERROR_NO_MORE_FILES && ownThreads.count==list.size());
        const auto after=real(error);
        CHECK(error==ERROR_NO_MORE_FILES);
        // Windows may start or end a thread of its own in this process meanwhile.
        if (before!=after) continue;
        CHECK(list==after);
        ++same;
        CHECK(list.contains(GetCurrentThreadId()));
        for (const auto id:ids) CHECK(list.contains(id));
    }
    CHECK(same>=20);
    DWORD handles{},after{};
    CHECK(GetProcessHandleCount(GetCurrentProcess(),&handles));
    using Clock=std::chrono::steady_clock;
    const auto time=[&](auto read) {
        const auto begin=Clock::now();
        for (int i=0;i<20;++i) read(error);
        return std::chrono::duration<double,std::milli>(Clock::now()-begin).count()/20;
    };
    const double mine=time(own),toolhelp=time(real);
    CHECK(GetProcessHandleCount(GetCurrentProcess(),&after) && after==handles);
    // One thread too many for the array must give the real snapshot instead.
    while (threads.size()<OWN_THREADS_LIMIT) CHECK(start(0));
    const auto large=OwnThreadsSnapshot(TH32CS_SNAPTHREAD,0);
    CHECK(large!=(HANDLE)&ownThreads && large!=INVALID_HANDLE_VALUE && OwnThreadsClose(large));
    CHECK(own(error)==real(error));
    SetEvent(stop);
    for (const auto thread:threads) {
        ResumeThread(thread);
        CHECK(WaitForSingleObject(thread,INFINITE)==WAIT_OBJECT_0);
    }
    // An ended thread is gone even while its handle is open.
    const auto left=own(error);
    CHECK(left==real(error));
    for (const auto id:ids) CHECK(!left.contains(id));
    CHECK(!OwnThreadsClose(reinterpret_cast<HANDLE>(0x7ffffff0)));
    for (const auto thread:threads) CloseHandle(thread);
    std::printf("PASS own thread list %.3f ms, Toolhelp %.3f ms\n",mine,toolhelp);
    return 0;
}
