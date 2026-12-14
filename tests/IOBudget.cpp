// SPDX-License-Identifier: GPL-3.0-or-later
#include "../startup/vfsbudget/Measure.h"
#include <cassert>
#include <thread>
#include <vector>

int main(){
    using namespace startup::budget;
    constexpr auto base="G:\\Client\\Data\\";
    static_assert(classify(base,"G:\\Client\\DATA\\A.ESP")==Route::root);
    static_assert(classify(base,"g:\\client\\data\\meshes\\a.nif")==Route::branch);
    static_assert(classify(base,"G:\\Client\\Database\\a.ini")==Route::elsewhere);
    static_assert(classify(base,"G:\\Client\\Data\\")==Route::elsewhere);
    static_assert(classify("","G:\\file.ini")==Route::elsewhere);
    {
        Scope s(Kind::Profile);assert(!current);
    }
    SetLastError(78);
    assert(meter.begin(L"G:\\Client"));
    assert(GetLastError()==78);
    {
        Scope s(Kind::WinAttributes);
        observe("g:\\Client\\Data\\file.bsa",false);
        realBegin();
        {
            Scope inner(Kind::Attributes);
            observe("g:\\elsewhere\\a",true);
            realBegin();realEnd();inner.nt(0);
        }
        SetLastError(ERROR_FILE_NOT_FOUND);
        realEnd();
        s.win(false);
        assert(s.result==Outcome::missingName&&s.route==Route::root&&s.counted);
    }
    assert(GetLastError()==ERROR_FILE_NOT_FOUND&&!current);
    static_assert(resolved(base,"g:\\client\\data\\a.esp",true)==Route::mappedRoot);
    static_assert(resolved(base,"g:\\client\\data\\a\\x.txt",true)==Route::mappedBranch);
    static_assert(resolved(base,"G:\\Client\\Database\\x",false)==Route::inGame);
    static_assert(resolved(base,"G:\\Client2\\Data\\x",false)==Route::elsewhere);
    {
        Scope a(Kind::AnsiAttributes);
        realBegin();
        assert(!a.depth);
        {
            Scope w(Kind::WinAttributes);
            observe("g:\\Client\\data\\x\\something.ini",false);
            realBegin();
            assert(a.depth==1);
            {
                Scope inner(Kind::FullAttributes);
                recordTarget("G:\\Client\\Data\\Mapped");
                realBegin();realEnd();
                assert(a.depth==1);
            }
            realEnd();w.win(true);
        }
        SetLastError(ERROR_PATH_NOT_FOUND);
        realEnd();a.win(false);
        assert(a.depth==0&&a.counted&&a.route==Route::branch&&a.result==Outcome::missingPath);
    }
    {
        Scope a(Kind::AnsiExtended);
        Scope w(Kind::WideExtended);
        observe("G:\\Client\\Data\\x\\a.json",true);
        assert(a.route==Route::shortcut&&!a.counted);
    }
    {
        Scope a(Kind::AnsiAttributes);
        {Scope w(Kind::WideExtended);bypassed();realBegin();realEnd();}
        assert(!a.counted&&a.route==Route::unknown);
        {Scope w(Kind::WinAttributes);bypassed();}
        assert(a.route==Route::bypass);
    }
    meter.signal(2);
    std::vector<std::thread> workers;
    for(unsigned i=0;i<8;++i)workers.emplace_back([]{
        for(unsigned j=0;j<5000;++j){
            Scope s(Kind::Create);
            observe("g:\\Client\\Data\\x\\file.bsa",false);
            s.nt(LONG(0xc000003au));
            assert(s.route==Route::branch&&s.result==Outcome::missingPath);
        }
    });
    for(auto& w:workers)w.join();
    meter.signal(3);
    {Scope s(Kind::Open);s.nt(0);assert(s.result==Outcome::success);}
    meter.stop();
    U total=0;
    for(auto& entry:meter.table){
        assert(entry.direct<=entry.ticks&&entry.timed<=entry.calls);
        total+=entry.calls;
    }
    assert(total==40005&&!meter.lost);
    assert(!meter.begin(L"G:\\Client"));
    return 0;
}
