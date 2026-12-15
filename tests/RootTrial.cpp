#include "../startup/walkcache/RootTrial.h"
#include <cstdio>
#include <cstdlib>
#include <thread>
using namespace startup::suite::RootTrial;
#define CHECK(x) do { if (!(x)) { std::fprintf(stderr,"RootTrial failed line %d\n",__LINE__); std::exit(2); } } while (0)

int wmain(int argc, wchar_t** argv) {
    CHECK(argc == 2 && SetCurrentDirectoryW(argv[1]));
    for (auto path : {"x.esp","hello world.ESM","mod.esl"}) CHECK(plugin(path));
    for (auto path : {"", ".esp","..\\x.esp","x:abc.esp","/x.esm","C:\\mod.esm","a?.esp","*.esp","x.esp.",
                      "mod.esp ","CON.esp","Lpt1.esm","AUX.x.esp","x~1.esp","x\x80.esl","x.bsa","x|y.esp"})
        CHECK(!plugin(path));
    auto now = Clock::now();
    Entry e{"A.esp",now};
    CHECK(e.valid("A.esp",now+std::chrono::milliseconds(1)));
    CHECK(!e.valid("a.esp",now) && !e.valid("A.esp",now+std::chrono::microseconds(1001)));

    static Trial t;
    WIN32_FIND_DATAA data{};
    CHECK(CreateDirectoryW(L"other",nullptr));
    CHECK(t.start(argv[1],true,false));
    auto miss = [](LPCSTR, LPWIN32_FIND_DATAA) {
        CHECK(GetLastError() == 431);
        SetLastError(ERROR_FILE_NOT_FOUND);
        return INVALID_HANDLE_VALUE;
    };
    auto query = [&] {
        SetLastError(431);
        CHECK(t.find("a.esp",&data,miss) == INVALID_HANDLE_VALUE && GetLastError() == ERROR_FILE_NOT_FOUND);
    };
    for (int i=0;i<150;++i) query();
    CHECK(t.skipped && t.checked >= 32 && t.misses == 150 && t.calls == t.native+t.skipped);
    auto changed = [&] {
        CHECK(WaitForSingleObject(t.watch,10000) == WAIT_OBJECT_0);
        auto old = t.changes;
        CHECK(!t.stable() && t.active && t.changes == old+1);
        for (auto& slot : t.table) CHECK(!slot.name[0]);
    };
    HANDLE file = CreateFileW(L"a.esp",GENERIC_WRITE,0,nullptr,CREATE_NEW,0,nullptr);
    CHECK(file != INVALID_HANDLE_VALUE);
    changed();
    DWORD written{};
    CHECK(WriteFile(file,"x",1,&written,nullptr) && written == 1 && CloseHandle(file));
    changed();
    auto h = t.find("a.esp",&data,FindFirstFileA);
    CHECK(h != INVALID_HANDLE_VALUE && FindClose(h));
    // The parent PowerShell build script recycles this specific fixture file.
    std::puts("RECYCLE fixture");
    std::fflush(stdout);
    changed();
    CHECK(GetFileAttributesW(L"a.esp") == INVALID_FILE_ATTRIBUTES && GetLastError() == ERROR_FILE_NOT_FOUND);
    query();
    file = CreateFileW(L"a.esp",GENERIC_WRITE,0,nullptr,CREATE_NEW,0,nullptr);
    CHECK(file != INVALID_HANDLE_VALUE && CloseHandle(file));
    changed();
    CHECK(MoveFileW(L"a.esp",L"other\\a.esp"));
    changed();
    query();
    CHECK(SetCurrentDirectoryW(L"other"));
    h = t.find("a.esp",&data,FindFirstFileA);
    CHECK(h != INVALID_HANDLE_VALUE && FindClose(h) && !t.active && t.cwdDrift == 1);
    CHECK(SetCurrentDirectoryW(argv[1]) && t.close());

    static Trial audit;
    CHECK(audit.start(argv[1],true,true));
    for (int i=0;i<100;++i) audit.find("x.esp",&data,FindFirstFileA);
    CHECK(audit.checked && audit.checked == audit.eligible && !audit.skipped);
    auto denied = [](LPCSTR,LPWIN32_FIND_DATAA) {
        SetLastError(ERROR_ACCESS_DENIED);
        return INVALID_HANDLE_VALUE;
    };
    for (int i=0;i<20 && audit.active;++i) {
        audit.find("x.esp",&data,FindFirstFileA);
        CHECK(audit.find("x.esp",&data,denied) == INVALID_HANDLE_VALUE && GetLastError() == ERROR_ACCESS_DENIED);
    }
    CHECK(!audit.active && audit.different == 1 && audit.close());
    static Trial off;
    CHECK(off.start(argv[1],false,false));
    for (int i=0;i<100;++i) off.find("x.esp",&data,FindFirstFileA);
    CHECK(off.eligible && !off.skipped && !off.checked && off.native == 100);
    std::thread worker([&] {
        CHECK(off.find("x.esp",&data,denied) == INVALID_HANDLE_VALUE && GetLastError() == ERROR_ACCESS_DENIED);
    });
    worker.join();
    CHECK(!off.active && off.close());
    std::puts("PASS RootTrial names, TTL, CWD, create/write/delete/rename, errors, owner, audit, rollback, control");
}
