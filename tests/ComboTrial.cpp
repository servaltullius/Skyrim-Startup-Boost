#include "../startup/suite/SuiteConfig.h"
#include "../startup/oar/ProjectIndex.h"
#include <cstdio>
#include <stdexcept>

#define CHECK(x) do { if (!(x)) throw std::runtime_error(#x); } while(false)
extern "C" {
    extern void* const KidLoops[19][2];
    void* KidResume[19]{};
    void* KidAdvance[19]{};
    void KidSelect() {}
    void KidObserve() {}
}

static void unwind() {
    for (const auto& pair:KidLoops) for (const auto stub:pair) {
        DWORD64 base{};
        auto pc=reinterpret_cast<DWORD64>(stub);
        const auto entry=RtlLookupFunctionEntry(pc,&base,nullptr);
        CHECK(entry && base+entry->BeginAddress==pc);
        const auto info=reinterpret_cast<const BYTE*>(base+entry->UnwindData);
        // Skip the prologue, MOV RCX,reg and relative CALL. Simulate the
        // callback's return with the native loop PC above its home area.
        pc+=info[1];
        CHECK(*reinterpret_cast<const BYTE*>(pc+3)==0xe8);
        alignas(16) DWORD64 stack[8]{};
        stack[5]=0x12345678;
        CONTEXT ctx{};
        ctx.Rip=pc+8;
        ctx.Rsp=reinterpret_cast<DWORD64>(stack);
        ctx.Rsi=123;
        ctx.Rbx=456;
        PVOID data{};
        DWORD64 frame{};
        RtlVirtualUnwind(UNW_FLAG_NHANDLER,base,ctx.Rip,entry,&ctx,&data,&frame,nullptr);
        CHECK(ctx.Rip==stack[5] && ctx.Rsp==reinterpret_cast<DWORD64>(stack+6));
        CHECK(ctx.Rsi==123 && ctx.Rbx==456);
    }
    std::puts("PASS 38 KID callback PCs, RtlVirtualUnwind, aligned RSP and nonvolatiles");
}

int main() {
    using namespace startup::suite;
    using namespace OarProjects;
    constexpr Module ids[]{Module::KidQueries,Module::OarBatch,Module::FclCompletion};
    CHECK(!Config{}.verifyEnd);
    for (unsigned mask=0;mask<8;++mask) {
        std::string ini;
        for (unsigned i=0;i<3;++i)
            ini+="["+std::string(moduleNames[static_cast<std::size_t>(ids[i])])+"]\nEnabled="+
                 std::to_string((mask>>i)&1)+"\nAudit=0\n";
        auto result=parseConfig(ini+"VerifyEnd=1\n");
        CHECK(!result.invalidValues && !result.config.verifyEnd);
        for (unsigned i=0;i<3;++i)
            CHECK(result.config.allows(ids[i])==bool(mask&(1u<<i)) && !result.config.audit(ids[i]));
        CHECK(parseConfig(ini+"[OarBatch]\nVerifyEnd=1").config.verifyEnd);
    }
    CHECK(parseConfig("[OarBatch]\nVerifyEnd=x").invalidValues==1);
    Order state;
    state.after={{&ids[0],5,true,false},{&ids[1],5,true,false}};
    auto read=[&](Order& out){out=state; return true;};
    EndCheck check;
    check.verify(read,[]{});
    CHECK(check.lists==1 && check.rows==2 && check.ties==1 && !check.orderDiff && !check.flagDiff);
    check.verify(read,[&]{std::swap(state.after[0],state.after[1]);});
    CHECK(check.orderDiff==1 && !check.flagDiff);
    for (unsigned bit:{1u,2u}) check.verify(read,[&]{state.flags^=bit;});
    CHECK(check.orderDiff==1 && check.flagDiff==2);
    check.verify([](Order&){return false;},[]{CHECK(false);});
    CHECK(check.invalid==1 && check.lists==4);
    std::puts("PASS 8 toggle combinations, VerifyEnd scope, tied pointers and both output flags");
    unwind();
}
