#include "../startup/attributes/AttrTrial.h"
#include <cstdio>
#include <cstdlib>
#include <thread>
using namespace startup::suite::AttrTrial;
#define CHECK(x) do { if (!(x)) { std::fprintf(stderr,"AttrTrial failed line %d\n",__LINE__); std::exit(2); } } while (0)

int wmain(int argc, wchar_t** argv) {
    CHECK(argc == 2 && SetCurrentDirectoryW(argv[1]));
    const auto tick = Clock::now();
    LastMiss m{"test.ini",2,tick};
    CHECK(m.matches("test.ini",tick+std::chrono::milliseconds(1)));
    CHECK(!m.matches("Test.ini",tick) && !m.matches("test.ini",tick+std::chrono::microseconds(1001)));
    CHECK(!m.matches("test.ini",tick-std::chrono::microseconds(1)));
    WIN32_FILE_ATTRIBUTE_DATA out{};
    auto sample = [](Count,bool) { SetLastError(99); };
    for (DWORD error : {ERROR_FILE_NOT_FOUND,ERROR_PATH_NOT_FOUND}) {
        for (bool audit : {false,true}) {
            Trial t;
            CHECK(t.start(argv[1],audit));
            DWORD result = error;
            auto native = [&](LPCSTR,GET_FILEEX_INFO_LEVELS,LPVOID) {
                CHECK(GetLastError()==77);
                SetLastError(result);
                return BOOL(result == 0);
            };
            auto probe = [&](LPCSTR) {
                CHECK(GetLastError()==77);
                SetLastError(error);
                return INVALID_FILE_ATTRIBUTES;
            };
            auto invoke = [&](std::uintptr_t caller=0xD0F98C) {
                SetLastError(77);
                auto ok = t.query("a.ini",GetFileExInfoStandard,&out,caller,native,probe,sample);
                CHECK(GetLastError()==result && !!ok == !result);
            };
            invoke(0xD0FBB2);
            CHECK(t.rejected==1 && !t.last.error);
            for (int i=0;i<160;++i) invoke();
            CHECK(t.checked>=33 && (audit ? !t.skipped : t.skipped>0));
            CHECK(t.calls==t.native+t.skipped && !t.different);
            std::thread worker([&]{ invoke(); });
            worker.join();
            CHECK(t.foreign==1 && t.calls==161);
            t.last={"a.ini",error,Clock::now()};
            t.eligible=63;
            result = audit ? 0 : (error==2 ? 3 : 2);
            invoke();
            CHECK(!t.active && t.different==1);
            auto calls=t.calls;
            invoke();
            CHECK(t.calls==calls);
            t.close();
            CHECK(!t.last.error);
        }
    }
    Trial real;
    CHECK(real.start(argv[1],false));
    auto read = [&](const char* path) {
        return real.query(path,GetFileExInfoStandard,&out,0xD0F98C,GetFileAttributesExA,GetFileAttributesA,sample);
    };
    CHECK(!read("dir\\a.ini") && GetLastError()==ERROR_PATH_NOT_FOUND);
    CHECK(!read("a.ini") && GetLastError()==ERROR_FILE_NOT_FOUND);
    auto file = CreateFileA("a.ini",GENERIC_WRITE,0,nullptr,CREATE_NEW,FILE_ATTRIBUTE_NORMAL,nullptr);
    CHECK(file!=INVALID_HANDLE_VALUE && CloseHandle(file));
    real.eligible=32;
    real.last.end=Clock::now();
    CHECK(read("a.ini") && !real.active && real.probeChanged==1 && real.different==1);
    CHECK(out.nFileSizeLow==0 && !real.skipped);
    real.close();
    Trial drift;
    CHECK(drift.start(argv[1],true) && SetCurrentDirectoryW(L".."));
    drift.query("a.ini",GetFileExInfoStandard,&out,0xD0F98C,GetFileAttributesExA,GetFileAttributesA,sample);
    CHECK(!drift.active && drift.cwd==1 && !drift.skipped);
    std::puts("PASS AttrTrial: error 2/3, success, TTL, exact key, sampling, threads, LastError, creation, CWD and close");
}
