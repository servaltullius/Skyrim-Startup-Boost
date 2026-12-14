// Compile with /MT /O2 /std:c++latest /EHsc without NDEBUG.
#include "../startup/recycle/Scope.h"
#include <array>
#include <cassert>
#include <chrono>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <limits>
#include <malloc.h>
#include <new>
#include <string>
#include <thread>
#include <vector>

using namespace startup::reuse;
static_assert(alignof(std::max_align_t)<=__STDCPP_DEFAULT_NEW_ALIGNMENT__);
using Clock=std::chrono::steady_clock;
void valid(Totals t,Run run) {
    assert((run!=Run::off)==t.active);
    assert(t.caught==t.possible+t.drained && t.offered>=t.caught && !t.rejected);
    assert(t.requests>=t.eligible && t.eligible>=t.possible && t.peak<=limit);
    if(run==Run::measure)assert(t.checked==t.caught && t.released==0 && !t.reused);
    if(run==Run::reuse)assert(t.released==t.drained && t.possible==t.reused);
}
void memory(Run run) {
    std::array<void*,1025> hold{};
    Scope s(run);
    for(std::size_t i=1;i<=1024;++i) {
        void* p=::operator new(i);
        assert(_msize(p)>=i);
        assert((reinterpret_cast<uintptr_t>(p)%__STDCPP_DEFAULT_NEW_ALIGNMENT__)==0);
        std::memset(p,0xa5,i);
        ::operator delete(p,i);
        void* q=::operator new(i);
        if(run==Run::reuse)assert(q==p);
        std::memset(q,0x55,i);
        hold[i]=q;
    }
    auto result=s.stop();
    valid(result,run);
    if(run!=Run::off)assert(result.possible==1024 && result.peak==1024);
    assert(!s.stop().active);
    // A live result outlasts the scope. No private header is required.
    for(std::size_t i=1;i<=1024;++i) {
        auto* m=static_cast<unsigned char*>(hold[i]);
        for(std::size_t k=0;k<i;++k)assert(m[k]==0x55);
        ::operator delete(m,i);
    }
}
void lifetime() {
    std::array<void*,4096> hold{};
    for(std::size_t i=0;i<hold.size();++i)hold[i]=::operator new(900+i%64);
    Scope s(Run::reuse);
    { Scope inner(Run::reuse);
      assert(!inner.stop().active);
      for(std::size_t i=0;i<hold.size();++i)::operator delete(hold[i],900+i%64); }
    auto t=s.stop();
    valid(t,Run::reuse);
    assert(t.peak<=limit && limit-t.peak<1024 && t.offered==4096);
    assert(!t.reused && t.released==t.caught);
    auto* outside=::operator new(112);
    void* inside=nullptr;
    std::thread other([&]{
        Scope local(Run::reuse);
        ::operator delete(outside,112);
        inside=::operator new(112);
        assert(inside==outside);
        std::memset(inside,0xad,112);
        valid(local.stop(),Run::reuse);
    });
    other.join();
    assert(static_cast<unsigned char*>(inside)[111]==0xad);
    ::operator delete(inside);
    try{
        Scope interrupted(Run::reuse);
        auto* p=::operator new(288);
        ::operator delete(p,288);
        throw 2;
    }catch(int n){assert(n==2);}
    Scope after(Run::reuse);
    assert(after.stop().active);
}
void exceptions(){
    Scope s(Run::reuse);
    auto* empty=::operator new(0);
    assert(empty);
    ::operator delete(empty);
    auto* p=::operator new(8193);
    ::operator delete(p,8193);
    auto* over=::operator new(8192,std::align_val_t{256});
    assert(reinterpret_cast<std::uintptr_t>(over)%256==0);
    ::operator delete(over,std::align_val_t{256});
    ::operator delete(nullptr,32);
    ::operator delete(nullptr);
    auto* a=::operator new[](52);
    ::operator delete[](a,52);
    volatile size_t maximumSize=(std::numeric_limits<std::size_t>::max)();
    bool caught=false;
    try{ auto* impossible=::operator new(maximumSize);::operator delete(impossible); }
    catch(const std::bad_array_new_length&){caught=true;}
    assert(caught);
    auto* n=::operator new(maximumSize,std::nothrow);
    assert(!n);
    auto t=s.stop();
    valid(t,Run::reuse);
    assert(t.drained==1);
}
std::uint64_t strings(Run run,bool verbose) {
    auto start=Clock::now();
    std::uint64_t signature=1;
    Scope s(run);
    for(int k=0;k<60000;++k){
        std::vector<std::wstring> v;
        for(int i=1;i<=8;++i){
            auto z=std::wstring(10+((k+i)%64),wchar_t(67+i));
            z+=L"\\Data\\Meshes\\File"+std::to_wstring(k%347);
            v.push_back(z);
            signature=(signature^v.back().at(13)^z.size())*1099511628211ULL;
        }
    }
    auto t=s.stop();
    auto us=std::chrono::duration_cast<std::chrono::microseconds>(Clock::now()-start).count();
    valid(t,run);
    if(run!=Run::off)assert(t.possible>1000000);
    if(verbose)std::printf("run=%u us=%lld requests=%llu possible=%llu used=%llu checked=%llu peak=%llu unsized=%llu signature=%llu\n",
        unsigned(run),static_cast<long long>(us),t.requests,t.possible,t.reused,t.checked,t.peak,t.unsized,signature);
    return signature;
}
int main(){
    _set_error_mode(_OUT_TO_STDERR);
    for(auto run:{Run::off,Run::measure,Run::reuse})memory(run);
    lifetime();
    exceptions();
    auto ref=strings(Run::off,true);
    for(auto r:{Run::measure,Run::reuse,Run::reuse,Run::off})assert(strings(r,true)==ref);
    std::array<std::thread,8> work;
    for(std::size_t j=0;j<work.size();++j)work[j]=std::thread([&,j]{
        auto r=j%2 ? Run::reuse:Run::measure;
        memory(r);
        assert(strings(r,false)==ref);
    });
    for(auto& w:work)w.join();
    std::puts("OK 8 concurrent clients, cross-thread release, lifetime, OOM and alignments");
}
