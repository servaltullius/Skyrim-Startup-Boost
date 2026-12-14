#include "Watch.h"
#include <cstdio>
#include <thread>
#include <latch>
#include <atomic>

int wmain(int argc,wchar_t** argv){
    if(argc!=2)return 1;
    startup::dirs::Watch watch;
    std::latch opened(1),release(1);
    bool accepted=false;
    std::thread scanner([&](){
        accepted=watch.begin(argv[1]);
        opened.count_down();
        release.wait();
    });
    opened.wait();
    Sleep(125);
    const bool before=watch.clean(argv[1]);
    release.count_down();
    scanner.join();
    Sleep(125);
    const bool after=watch.clean(argv[1]);
    printf("armed=%d before=%d after=%d\n",accepted,before,after);
    if(!accepted||!before)return 2;
    std::latch published(1);
    std::atomic_bool pending{true},done{false};
    std::thread retained([&](){
        accepted=watch.begin(argv[1]);
        published.count_down();
        watch.retain([&](){return pending.load();},1800);
        done.store(true);
    });
    published.wait();
    Sleep(125);
    const bool available=accepted&&watch.clean(argv[1])&&!done.load();
    pending.store(false);
    retained.join();
    if(!available||!done.load())return 3;
    watch.reset();
    auto start=GetTickCount64();
    watch.retain([](){return true;},80);
    auto elapsed=GetTickCount64()-start;
    printf("retained=%d expiry=%llu\n",available,elapsed);
    return elapsed>=80 && elapsed<1250?0:4;
}
