#include "../startup/oar/NameScanSession.h"
#include <Windows.h>
#include <array>
#include <cstdio>
#include <cstdlib>

#define CHECK(test) do { if (!(test)) {std::printf("FAIL line %d\n",__LINE__);std::abort();} } while(false)
using namespace startup::suite::OarNameScan;
using Word=std::uintptr_t;
using State=std::array<Word,23>;
static Session session;
extern "C" {
    void RawName();
    void WipeVolatile();
    void* OarNameNative=reinterpret_cast<void*>(&RawName);
    Word OarNameReturn{};
    void ReturnBX();
    void ReturnDI();
    void ReturnBX_R14();
    void ReturnDI_RDX();
    void OarResumeBX();
    void OarResumeDI();
    void OarResumeBX_R14();
    void OarResumeDI_RDX();
    Word RunBX(State*);
    Word RunDI(State*);
    Word RunBX_R14(State*);
    Word RunDI_RDX(State*);
    std::uint64_t OarSelectPrefix(const void* element,const void* array,const char* path,
                                  std::size_t length,Word index) noexcept {
        const auto result=session.select(element,array,path,length,index);
        WipeVolatile();
        return 0xDEADBEEF00000000ULL | result;
    }
}

// Positions in State: rdx=1, rbx=6, rsi=7, rdi=8, r14=9, r15=10.
struct Form {
    Word (*run)(State*);
    void (*after)();
    void (*resume)();
    unsigned array,index,query,length;
};
static constexpr Form forms[]{
    {RunBX,ReturnBX,OarResumeBX,1,6,10,8},
    {RunDI,ReturnDI,OarResumeDI,6,8,9,7},
    {RunBX_R14,ReturnBX_R14,OarResumeBX_R14,1,6,9,8},
    {RunDI_RDX,ReturnDI_RDX,OarResumeDI_RDX,1,8,7,6},
};

static void unwind(Word pc) {
    DWORD64 base{};
    const auto row=RtlLookupFunctionEntry(pc,&base,nullptr);
    CHECK(row && base+row->BeginAddress<pc && pc<base+row->EndAddress);
    alignas(16) DWORD64 values[30]{};
    values[25]=0x12345678;
    CONTEXT ctx{};
    ctx.Rip=pc;
    ctx.Rsp=reinterpret_cast<DWORD64>(values);
    ctx.Rbx=37;
    ctx.Rdi=43;
    PVOID data{};
    DWORD64 frame{};
    RtlVirtualUnwind(UNW_FLAG_NHANDLER,base,pc,row,&ctx,&data,&frame,nullptr);
    CHECK(ctx.Rip==values[25] && ctx.Rsp==reinterpret_cast<DWORD64>(values+26));
    CHECK(ctx.Rbx==37 && ctx.Rdi==43);
}
static void test(const Form& form) {
    alignas(8) char a[]="ab", b[]="abb", c[]="Ab", d[]="a";
    const auto ptr=[](const void* s) { return reinterpret_cast<Word>(s); };
    Word names[]{ptr(a)|1,ptr(b),ptr(c)|1,ptr(d)};
    struct Strings { unsigned char pad[48]; Array names; } list{{},{names,4,0x80000004}};
    auto invoke=[&](unsigned start,unsigned expected,bool match) {
        OarNameReturn=match?reinterpret_cast<Word>(form.after):0;
        State state{};
        for (Word j=0;j<state.size();++j) state[j]=0x1020304050607080ull+j;
        state[0]=ptr(names+start);
        state[form.array]=ptr(&list);
        state[form.index]=start;
        state[form.query]=ptr(c);
        state[form.length]=2;
        State want=state;
        want[form.index]=expected;
        const Word value=form.run(&state);
        CHECK(state==want && value==(names[expected]&~Word{1}));
    };
    session={};
    invoke(0,0,false);
    CHECK(!session.loops && !session.visits);
    session.audit=true;
    invoke(0,0,true);
    invoke(1,1,true);
    invoke(2,2,true);
    session.close();
    CHECK(session.visits==3 && session.checked==1 && session.skipped==0 && !session.different);
    session.audit=false;
    for (unsigned i=0;i<15;++i) {
        invoke(0,0,true);
        invoke(1,1,true);
        invoke(2,2,true);
    }
    invoke(0,2,true);
    session.close();
    CHECK(session.checked==16 && session.skipped==2 && session.loops==17 && !session.different);
    list.names.flags=3;
    invoke(0,0,true);
    CHECK(session.fallback==1);
    list.names.flags=4;
    session.audit=true;
    invoke(0,0,true);
    invoke(2,2,true); // A missing native visit invalidates the session.
    CHECK(session.different==1);
    invoke(0,0,true);
    CHECK(session.loops==19);
}
static void blockTest() {
    if (!IsProcessorFeaturePresent(PF_AVX2_INSTRUCTIONS_AVAILABLE)) return;
    // Two readable pages and one inaccessible page. A name or a query
    // can end exactly at the guard. The caller never promises a query NUL.
    constexpr std::size_t page=4096;
    auto* region=static_cast<char*>(VirtualAlloc(nullptr,3*page,MEM_RESERVE|MEM_COMMIT,PAGE_READWRITE));
    DWORD old{};
    CHECK(region && VirtualProtect(region+2*page,page,PAGE_NOACCESS,&old));
    auto* end=region+2*page;
    alignas(16) char target[2050]{};
    auto address=[](const char* p){return reinterpret_cast<Word>(p);};
    for (std::size_t n:{1u,62u,63u,64u,65u,127u,128u,2048u}) {
        std::memset(target,'x',n);
        target[n]=0;
        Word names[]{0,address(target)|1,address(end),address(end)};
        const Query q{names,4,target,n};
        for (unsigned space=2;space<=160;space+=2) {
            auto* candidate=end-space;
            names[0]=address(candidate)|1;
            std::memset(candidate,'x',space-1);
            candidate[space-1]=0;
            const auto hit=unequalPrefix(q,&OarBlockPrefix);
            CHECK(hit.eligible && hit.skip==referenceEnd(q));
            for (unsigned i=0;i<space-1;++i) {
                candidate[i]='X';
                const auto diff=unequalPrefix(q,&OarBlockPrefix);
                CHECK(diff.eligible && diff.skip==1);
                candidate[i]='x';
            }
        }
        names[0]=address(region+page-2);
        std::memcpy(region+page-2,target,n+1);
        CHECK(unequalPrefix(q,&OarBlockPrefix).skip==0);
        names[0]=1;
        CHECK(!unequalPrefix(q,&OarBlockPrefix).eligible);
        names[0]=address(target);
        std::memset(end-n,'x',n);
        const auto edge=unequalPrefix({names,4,end-n,n},&OarBlockPrefix);
        CHECK(edge.eligible && !edge.skip);
        target[n/2]=0;
        CHECK(!unequalPrefix(q,&OarBlockPrefix).eligible);
    }
    std::memset(target,'x',128);
    target[128]=0;
    Word slots[]{address(target+2),address(target+4)|1,address(target)};
    Array list{slots,3,3};
    Session s{};
    s.blocks=&OarBlockPrefix;
    for (unsigned i=0;i<17;++i) {
        CHECK(s.select(slots,&list,target,128,0)==(i<16?0u:2u));
        if (i<16) for (unsigned j=1;j<3;++j) CHECK(s.select(slots+j,&list,target,128,j)==0);
    }
    s.close();
    CHECK(!s.different && !s.fallback && s.blockLoops==17 && s.blockSkipped==34 && s.skipped==2);
    CHECK(VirtualFree(region,0,MEM_RELEASE));
    std::puts("PASS OAR AVX2 block search: byte changes, tags, page boundaries, exact lengths and native visits");
}
int main() {
    blockTest();
    for (const auto& form:forms) {
        unwind(reinterpret_cast<Word>(form.resume));
        test(form);
    }
    std::puts("PASS OAR name access: all four register forms, passthrough, unwind, strict native visit checks");
}
