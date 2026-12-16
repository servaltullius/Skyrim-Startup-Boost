#include "../startup/suite/SuiteConfig.h"
#include "../startup/oar/ProjectIndex.h"
#ifdef STARTUP_ENGINE_TRIAL
#include "../startup/engine/Location.h"
#endif
#include <cstdio>
#include <cstring>
#include <stdexcept>

#define CHECK(x) do { if (!(x)) throw std::runtime_error(#x); } while(false)
extern "C" {
    extern void* const KidLoops[19][2];
    void* KidResume[19]{};
    void* KidAdvance[19]{};
    void KidSelect() {}
    void KidObserve() {}
}

static void chain() {
    // A v1 frame with PUSH RBX / SUB RSP,20h. Model the MinHook jump out of
    // the function and the untouched CMP nine bytes after the detour site.
    alignas(16) BYTE image[512]{0x53,0x48,0x83,0xec,0x20};
    const BYTE code[]{0xe9,0x70,0,0,0,0x90,0x90,0x90,0x90,0x49,0x3b,0xf5};
    const BYTE info[]{1,5,2,0,5,0x32,1,0x30};
    std::memcpy(image+0x10d,code,sizeof code);
    std::memcpy(image+0x180,info,sizeof info);
    RUNTIME_FUNCTION function{0,0x140,0x180};
    const auto base=reinterpret_cast<DWORD64>(image);
    CHECK(RtlAddFunctionTable(&function,1,base));
    for (auto& pair:KidLoops) {
        auto stub=reinterpret_cast<const BYTE*>(pair[1]);
        CHECK(stub[7]==0x4d && stub[8]==0x8d && stub[9]==0x9b);
        DWORD offset{};
        std::memcpy(&offset,stub+10,sizeof offset);
        CHECK(7+offset==0x10d+9);
        DWORD64 owner{};
        const auto entry=RtlLookupFunctionEntry(reinterpret_cast<DWORD64>(stub),&owner,nullptr);
        CHECK(entry);
        for (bool patched:{true,false}) {
            alignas(16) DWORD64 stack[16]{};
            stack[5]=base+(patched?0x10d:7+offset);
            stack[6]=0xdead;
            stack[10]=1234;
            stack[11]=0x56789;
            CONTEXT c{};
            c.Rip=reinterpret_cast<DWORD64>(stub)+reinterpret_cast<const BYTE*>(owner+entry->UnwindData)[1]+8;
            c.Rsp=reinterpret_cast<DWORD64>(stack);
            PVOID data{};
            DWORD64 frame{};
            RtlVirtualUnwind(0,owner,c.Rip,entry,&c,&data,&frame,nullptr);
            CHECK(c.Rip==stack[5] && c.Rsp==reinterpret_cast<DWORD64>(stack+6));
            DWORD64 found{};
            const auto kid=RtlLookupFunctionEntry(c.Rip,&found,nullptr);
            CHECK(kid && found==base && kid->BeginAddress==0);
            RtlVirtualUnwind(0,found,c.Rip,kid,&c,&data,&frame,nullptr);
            if (patched) CHECK(c.Rip==stack[6] && c.Rsp==reinterpret_cast<DWORD64>(stack+7));
            else CHECK(c.Rip==stack[11] && c.Rsp==reinterpret_cast<DWORD64>(stack+12) && c.Rbx==stack[10]);
        }
    }
    CHECK(RtlDeleteFunctionTable(&function));
    std::puts("PASS 19 two-frame RtlVirtualUnwind v1: E9 false epilogue reproduced, +9 restored");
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
#ifdef STARTUP_ENGINE_TRIAL
    {
        using namespace GlobalLocations;
        int a{},b{};
        Node second{nullptr,&b}, first{&second,&a};
        const char* prefix="X:\\Data\\";
        Visit x{&first,&second,&a,prefix}, y{&second,nullptr,&b,prefix};
        for (auto* v:{&x,&y}) {
            CHECK(Visit::copy(v->text,prefix) && Visit::copy(v->name,"test.ini"));
            CHECK(Visit::copy(v->path,"X:\\Data\\test.ini"));
            v->queries=v->result=1;
            v->error=ERROR_FILE_NOT_FOUND;
        }
        CHECK(x.eligible(y,2,x.end) && x.agrees(y));
        CHECK(!x.eligible(y,1,x.end) && !x.eligible(y,3,x.end));
        CHECK(!x.eligible(y,2,x.end+std::chrono::milliseconds(2)));
        for (int i=0;i<10;++i) {
            auto f=x;
            switch (i) {
            case 0: f.next=nullptr; break;
            case 1: f.prefix=nullptr; break;
            case 2: f.name[0]='a'; break;
            case 3: f.text[0]='a'; break;
            case 4: f.success=true; f.directory=true; break;
            case 5: f.error=ERROR_ACCESS_DENIED; break;
            case 6: f.path[1]='a'; break;
            case 7: f.queries=2; break;
            case 8: f.result=0; break;
            case 9: f.object=&b; break;
            }
            CHECK(!f.eligible(y,2,x.end));
        }
        y.error=ERROR_PATH_NOT_FOUND;
        CHECK(!x.agrees(y));
        y.error=x.error=ERROR_PATH_NOT_FOUND;
        CHECK(x.eligible(y,2,x.end) && x.agrees(y));
        y.path[0]='Y';
        CHECK(!x.agrees(y));
        std::puts("PASS adjacent loose node, exact inputs, two error classes, expiry and no directory reuse");
    }
#endif
#if defined(STARTUP_ENGINE_TRIAL) || defined(STARTUP_BETA2)
    for (unsigned mask=0;mask<32;++mask) {
        std::string ini;
        constexpr Module all[]{Module::KidQueries,Module::OarBatch,Module::FclCompletion,
#ifdef STARTUP_BETA2
                               Module::KidIndex,Module::OarProjects};
#else
                               Module::GlobalLocations,Module::MasterSize};
#endif
        for (unsigned i=0;i<5;++i)
            ini+="["+std::string(moduleNames[static_cast<std::size_t>(all[i])])+"]\nEnabled="+
                 std::to_string((mask>>i)&1)+"\nAudit=1\n";
        const auto result=parseConfig(ini);
        CHECK(!result.invalidValues);
        for (unsigned i=0;i<5;++i)
            CHECK(result.config.allows(all[i])==bool(mask&(1u<<i)) && result.config.audit(all[i]));
    }
    std::puts("PASS 32 independent toggle combinations");
#endif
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
    CHECK(!check.include(Order{}) && !check.include(state) && !check.invalid && !check.failed());
    state.stable=2;
    state.repeated=true;
    CHECK(check.include(state));
    EndCheck stale;
    state.stable=0;
    CHECK(!stale.include(state) && stale.invalid==1 && stale.failed());
    std::puts("PASS VerifyEnd ignores unrelated empty/unready lists and fails on lost stability");
    check.verify(read,[&]{std::swap(state.after[0],state.after[1]);});
    CHECK(check.orderDiff==1 && !check.flagDiff);
    for (unsigned bit:{1u,2u}) check.verify(read,[&]{state.flags^=bit;});
    CHECK(check.orderDiff==1 && check.flagDiff==2);
    check.verify([](Order&){return false;},[]{CHECK(false);});
    CHECK(check.invalid==1 && check.lists==4);
    std::puts("PASS 8 toggle combinations, VerifyEnd scope, tied pointers and both output flags");
    unwind();
    chain();
}
