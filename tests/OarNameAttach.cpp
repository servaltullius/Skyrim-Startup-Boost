#include <Windows.h>
#include "../startup/suite/SuiteMinHook.h"
#include "../startup/oar/NameScanGate.h"
#include <array>
#include <cstdio>
#include <thread>
#include <vector>
#include <cstdlib>

#define CHECK(test) do { if (!(test)) {std::printf("FAIL line %d\n",__LINE__);std::abort();} } while(false)
using namespace startup::suite::OarNameScan;
using Word=std::uintptr_t;
using State=std::array<Word,23>;
static Gate gate;
extern "C" {
    Word RawName(const Word*);
    void ReturnAttached();
    Word RunAttached(State*);
    void OarEntryDI();
    void* OarNameNative{};
    Word OarNameReturn{};
    std::uint32_t OarSelectPrefix(const void* element,const void* array,const char* path,
                                  std::size_t length,Word index) noexcept {
        return gate.select(GetCurrentThreadId(),element,array,path,length,index);
    }
}

static void races() {
    const auto tid=GetCurrentThreadId();
    Gate nested;
    CHECK(!nested.begin(tid));
    nested.start(tid,false);
    CHECK(nested.begin(tid));
    CHECK(!nested.begin(tid) && !nested.commit(123) && nested.finish().other);
    Gate foreign;
    foreign.start(tid,false);
    CHECK(foreign.begin(tid));
    std::thread worker([&] {CHECK(!foreign.begin(GetCurrentThreadId()));});
    worker.join();
    CHECK(!foreign.commit(123) && !foreign.begin(tid) && foreign.finish().other);
    Gate finish;
    finish.start(tid,false);
    CHECK(finish.begin(tid));
    std::thread closer([&] {CHECK(finish.finish().busy);});
    closer.join();
    CHECK(!finish.commit(123) && !finish.begin(tid) && !finish.finish().busy);
    Gate early;
    early.start(Gate::firstCaller,false);
    std::thread loader([&] {
        const auto id=GetCurrentThreadId();
        for (int i=0;i<3;++i) {CHECK(early.begin(id)); CHECK(early.commit(7)==7);}
    });
    loader.join();
    CHECK(!early.begin(tid) && early.finish().other);
    Gate idle;
    idle.start(Gate::firstCaller,false);
    const auto unused=idle.finish();
    CHECK(!unused.busy && !unused.other && !idle.begin(tid));
    for (int round=0;round<200;++round) {
        Gate contested;
        contested.start(Gate::firstCaller,false);
        std::atomic_int ready{},decided{},owners{};
        std::vector<std::thread> callers;
        for (int i=0;i<4;++i) callers.emplace_back([&] {
            ++ready;
            while (ready.load()<4) std::this_thread::yield();
            const auto id=GetCurrentThreadId();
            const bool mine=contested.begin(id);
            owners+=mine;
            ++decided;
            while (decided.load()<4) std::this_thread::yield();
            if (mine) CHECK(!contested.commit(9));
        });
        for (auto& caller:callers) caller.join();
        CHECK(owners<=1 && contested.finish().other);
    }
    std::puts("PASS OAR name session: first caller owns an early gate, any other thread ends it");
    std::puts("PASS OAR name session: cancellation of pending advances on reentry, foreign thread and shutdown");
}

// Use the real MinHook library exclusively on the test executable's own
// eight-byte getter. Keep an unrelated reader active across both transitions.
int main() {
    races();
    using startup::suite::SuiteMinHook;
    CHECK(SuiteMinHook::initialize()==MH_OK);
    alignas(8) char a[]="abc",b[]="Abc",c[]="a";
    const auto ptr=[](const void* s) { return reinterpret_cast<Word>(s); };
    Word names[]{ptr(a)|1,ptr(b)|1,ptr(c)|1};
    struct Strings { unsigned char pad[48]; Array array; } list{{},{names,3,3}};
    const auto target=reinterpret_cast<void*>(&RawName);
    void* targets[]{target};
    const unsigned char original[]{0x48,0x8b,1,0x48,0x83,0xe0,0xfe,0xc3};
    CHECK(!std::memcmp(target,original,sizeof(original)));
    OarNameReturn=reinterpret_cast<Word>(&ReturnAttached);
    CHECK(MH_CreateHook(target,reinterpret_cast<void*>(&OarEntryDI),&OarNameNative)==MH_OK);
    std::atomic_bool stop{};
    std::atomic_uint64_t calls{};
    std::thread reader([&] {
        while (!stop.load()) {
            CHECK(RawName(names)==ptr(a));
            ++calls;
        }
    });
    const auto traffic=[&] {
        auto n=calls.load();
        while (calls.load()<n+10000) std::this_thread::yield();
    };
    auto invoke=[&](Word index,Word want) {
        State state{};
        state[0]=ptr(names+index);
        state[6]=ptr(&list);
        state[7]=1;
        state[8]=index;
        state[9]=ptr(c);
        CHECK(RunAttached(&state)==(names[want]&~Word{1}) && state[8]==want);
    };
    traffic();
    CHECK(SuiteMinHook::enableTargets(targets)==MH_OK);
    gate.start(GetCurrentThreadId(),false);
    traffic();
    for (int i=0;i<16;++i) for (Word j=0;j<3;++j) invoke(j,j);
    invoke(0,2);
    CHECK(gate.session.skipped==2 && gate.session.checked==16);
    const auto ended=gate.finish();
    CHECK(!ended.busy && !ended.other);
    gate.session.close();
    CHECK(!gate.session.different);
    invoke(0,0);
    CHECK(SuiteMinHook::disableTargets(targets)==MH_OK);
    traffic();
    invoke(0,0);
    stop.store(true);
    reader.join();
    CHECK(gate.session.loops==17 && !std::memcmp(target,original,sizeof(original)));
    std::puts("PASS OAR name session: real attach, concurrent getter, late call, detach and restoration");
}
