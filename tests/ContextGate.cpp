// SPDX-License-Identifier: GPL-3.0-or-later
#include "../startup/context/ContextGate.h"
#include <atomic>
#include <chrono>
#include <cstdio>
#include <cstdlib>
#include <mutex>
#include <thread>
#include <vector>
#include <barrier>

namespace sg=startup::context;
void pass(bool ok) {if(!ok) std::abort();}

struct Legacy {
    std::recursive_mutex fallback;
    std::uint64_t enters{},leaves{};
    void wait(DWORD n){pass(n==200);fallback.lock();++enters;}
    void signal(){++leaves;fallback.unlock();}
};

int main(){
    constexpr auto file=L"d:/portable/usvfs_X64.dll";
    constexpr auto exe=L"g:/game/sKyRiMse.ExE";
    pass(sg::enabledFor(exe,file,FILE_ATTRIBUTE_NORMAL));
    pass(!sg::enabledFor(exe,file,INVALID_FILE_ATTRIBUTES));
    pass(!sg::enabledFor(exe,file,FILE_ATTRIBUTE_DIRECTORY));
    pass(!sg::enabledFor(exe,file,FILE_ATTRIBUTE_REPARSE_POINT|FILE_ATTRIBUTE_READONLY));
    pass(!sg::enabledFor(exe,L"usvfs_x64.dll",FILE_ATTRIBUTE_NORMAL));
    pass(!sg::enabledFor(exe,L"d:/portable/usvfs_x86.dll",FILE_ATTRIBUTE_NORMAL));
    pass(!sg::enabledFor(L"C:\\SkyrimSE.exe\\MO2.exe",file,FILE_ATTRIBUTE_NORMAL));
    pass(!sg::enabledFor(L"SkyrimSE.exe2",file,FILE_ATTRIBUTE_NORMAL));
    pass(!sg::enabledFor(L"2SkyrimSE.exe",file,FILE_ATTRIBUTE_NORMAL));
    pass(!sg::requested(nullptr)&&!sg::requested(::GetModuleHandleW(nullptr)));
    for (int n: {1,4,12}) for (int spin: {-1,0,64,400,2000}) {
        Legacy old;
        sg::Gate g(spin>=0,spin>=0?DWORD(spin):0u);
        pass(g.active()==(spin>=0) && g.wanted()==g.active());
        // No scheduling, file or process changes. Exercise exact recursion and
        // exclusion, the selected or fallback route, and balanced release.
        constexpr int iters=40000;
        std::atomic<int> in{};
        std::uint64_t total=0,hidden=0;
        std::barrier line(n+1);
        std::vector<std::thread> threads;
        for(int j=0;j<n;++j){
            threads.emplace_back([&,j](){
                const auto saved=DWORD(1000+j);
                line.arrive_and_wait();
                for(int i=0;i<iters;++i){
                    ::SetLastError(saved);
                    g.enter(old,false);
                    if(spin>=0)pass(::GetLastError()==saved);
                    pass(in.fetch_add(1)==0);
                    ++total;
                    if((i&15)==0){
                        g.enter(old,true);
                        ++hidden;
                        if(spin>=0)pass(g.snapshot().depth==2);
                        g.leave(old);
                    }
                    if((i&255)==0)std::this_thread::yield();
                    pass(in.fetch_sub(1)==1);
                    ::SetLastError(saved);
                    g.leave(old);
                    if(spin>=0)pass(::GetLastError()==saved);
                }
            });
        }
        auto start=std::chrono::steady_clock::now();
        line.arrive_and_wait();
        for(auto& worker:threads)worker.join();
        double ms=std::chrono::duration<double,std::milli>(std::chrono::steady_clock::now()-start).count();
        auto r=g.snapshot();
        pass(total==std::uint64_t(n)*iters && hidden==total/16 && !in && !r.depth);
        if(spin>=0)pass(!old.enters && !old.leaves && r.reads==total && r.writes==hidden &&
                        r.leaves==r.reads+r.writes && r.peak==2);
        else pass(old.enters==total+hidden && old.leaves==old.enters &&
                  !r.leaves && !r.reads && !r.writes && !r.peak);
        std::printf("pass threads %d spin %d entries %llu time_ms %.3f\n",
                    n,spin,(unsigned long long)(total+hidden),ms);
    }
}
