#define NOMINMAX
#include "../startup/pacing/Rest.h"
#include <cassert>
#include "../startup/pacing/Compatibility.h"
#include <chrono>
#include <cstdio>
int main(){
    using namespace std::chrono;
    using startup::pacing::compatible;
    constexpr std::uintptr_t base=0x140000000ull;
    constexpr auto pc=base+0x285c4;
    static_assert(!compatible(pc,base-0x80000000,0,64));
    static_assert( compatible(pc,base+0x92000-0x80000000,0,64));
    static_assert(!compatible(pc,pc+0x80000000,0,64));
    static_assert( compatible(pc,pc+0x7fffffff,0,64));
    static_assert(!compatible(pc,0,0,64));
    static_assert(!compatible(pc,pc+64,1,64));
    static_assert(!compatible(pc,pc+64,0,3));
    startup::pacing::Rest rest;
    assert(!rest.pause() && rest.open() && rest.open());
    const auto start=steady_clock::now();
    int failed=0;
    for(int i=0;i<400;++i){
        if(!rest.pause())++failed;
    }
    const auto wall=duration_cast<microseconds>(steady_clock::now()-start);
    assert(wall.count()>0);
    rest.close();
    rest.close();
    assert(!rest.pause());
    std::printf("timer n=400 timeout=%d wall_us=%lld\n",failed,static_cast<long long>(wall.count()));
    assert(failed<2);
}
