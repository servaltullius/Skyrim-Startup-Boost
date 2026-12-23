#include "../startup/progress/Completion.h"
#include "../startup/oar/ProjectBatch.h"
#include "../startup/oar/ProjectIndex.h"
#include <thread>
#include <cstdio>
#include <cstdlib>

#define CHECK(x) do { if (!(x)) { std::fprintf(stderr,"failed line %d\n",__LINE__); std::abort(); } } while(false)

int main() {
    using namespace startup::suite::FclCompletion;
    using namespace startup::suite::OarProjects;
    Completion c;
    auto broken=addDelay;
    broken[3]^=1;
    std::int64_t t=900000000;
    c.sample(Read::delay,t,true,true,false,broken);
    c.sample(Read::delay,t,false,true,false,addDelay);
    c.sample(Read::delay,t,true,false,false,addDelay);
    c.sample(Read::joined,t,false,true,false,addDelay);
    CHECK(!c.skipped && !c.joined && t==900000000);
    std::thread ui([&]{
        c.sample(Read::delay,t,true,true,false,addDelay);
        CHECK(t+600000000==900000000);
        std::int64_t now=900000001;
        c.sample(Read::poll,now,true,true,false,addDelay);
        CHECK(now==900000001 && now>=t+600000000);
    });
    std::thread worker([&]{
        std::int64_t n=900000000;
        for (int i=0;i<1000;++i) c.sample(Read::delay,n,false,true,false,addDelay);
        CHECK(n==900000000);
    });
    ui.join();
    worker.join();
    c.sample(Read::joined,t,false,true,true,addDelay);
    CHECK(c.skipped==1 && c.polls==1 && c.joined==1);
    Completion native;  // An audit counts the same delay and leaves it in place.
    native.audit=true;
    t=900000000;
    native.sample(Read::delay,t,true,true,false,addDelay);
    CHECK(t==900000000 && !native.skipped && native.kept==1 && !c.kept);
    ProjectBatch first,second;
    Entry rows[]={{&first,4,false,true},{&second,4,true,false}};
    Order order;
    auto get=[&](std::size_t i){return rows[i];};
    for (unsigned i=0;i<4;++i) {
        CHECK(!first.enter(&first,1,false));
        const auto repeat=order.same(2,3,get);
        first.observe(1,repeat && order.ready(),false);
        order.remember(2,3,get,repeat);
    }
    CHECK(first.enter(&first,1,false) && !second.enter(&second,1,false));
    CHECK(!first.enter(&first,1,true));
    CHECK(!order.same(2,2,get));
    rows[0].echo=false;
    CHECK(!order.same(2,3,get));
    rows[0].echo=true;
    std::swap(rows[0],rows[1]);
    CHECK(!order.same(2,3,get));
    first.observe(1,0,false);
    CHECK(first.failed && !first.enter(&first,1,false));
    CHECK(!second.enter(&first,1,false) && second.failed);
    ProjectBatch cycle;
    for (int i=0;i<512;++i) {
        CHECK(!cycle.enter(&first,2,false));
        cycle.observe(2,1,false);
    }
    std::puts("PASS FCL fingerprint, clock, join, error and foreign thread; OAR ties, flags, scope, cycles and fallback");
}
