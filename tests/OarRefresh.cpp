// Use the actual DLL as read-only PE data. Never execute code from it.
#include "../startup/oar/Refresh.h"
#include "../startup/oar/RefreshSite.h"
#include <algorithm>
#include <array>
#include <cstdio>
#include <stdexcept>
#include <vector>

using namespace startup::suite::OarRefresh;
#define CHECK(x) do { if (!(x)) { std::printf("FAIL %d\n",__LINE__); return false; } } while(false)
using Word=std::uintptr_t;
static unsigned calls{};
static void countCall(void*,void*) { ++calls; }
static void change(void*,void* list) { static_cast<unsigned char*>(list)[0x41]^=1; }

static bool inputs() {
    struct List {
        SRWLOCK lock=SRWLOCK_INIT;
        char pad[32]{};
        void** first{};
        void** end{};
        char rest[9]{};
        unsigned char interrupt{},echo{};
    } list;
    static_assert(offsetof(List,first)==0x28 && offsetof(List,interrupt)==0x41);
    struct Mod {
        char pad[0xd8]{};
        int priority{};
        char pad2[0x86]{};
        unsigned char interrupt{};
        char pad3[13]{};
        unsigned char echo{};
    };
    static_assert(offsetof(Mod,interrupt)==0x162 && offsetof(Mod,echo)==0x170);
    struct Animation { char pad[0x108]{}; Mod* mod{}; };
    static std::array<Mod,Order::maximum+1> mods{};
    static std::array<Animation,Order::maximum+1> anims{};
    std::array<void*,Order::maximum+1> values{};
    for (unsigned i=0;i<values.size();++i) {
        mods[i].priority=15-static_cast<int>(i);
        anims[i].mod=&mods[i];
        values[i]=&anims[i];
    }
    list.first=values.data();
    Order order;
    for (int i=0;i<=33;++i) {
        list.end=list.first+i;
        CHECK(order.stable(&list)==(i>0 && i<=32));
    }
    for (unsigned i=33;i<=Order::maximum+1;++i) {
        list.end=list.first+i;
        CHECK(order.stable(&list,true)==(i<=Order::maximum));
    }
    list.end=list.first+Order::maximum;
    mods.back().priority=INT32_MAX;
    mods[Order::maximum-1].priority=INT32_MAX;
    CHECK(!order.stable(&list,true));
    mods[Order::maximum-1].priority=mods[Order::maximum-2].priority;
    CHECK(order.stable(&list,true));
    static Trial longTrial;
    longTrial.apply(nullptr,&list,countCall);
    CHECK(calls==1 && !longTrial.large && !longTrial.eligible);
    longTrial.partition=true;
    for (unsigned i=0;i<4608;++i) longTrial.apply(nullptr,&list,countCall);
    CHECK(calls==4099 && longTrial.large==4608 && longTrial.largeChecked==4098);
    list.end=list.first+32;
    longTrial.apply(nullptr,&list,countCall);
    CHECK(calls==4100 && longTrial.checked==4099 && !longTrial.different);
    // No copy on unsampled long visits, but check even the last item.
    list.end=list.first+Order::maximum;
    longTrial.before.pointers[0]=0;
    longTrial.apply(nullptr,&list,countCall);
    CHECK(!longTrial.before.pointers[0] && calls==4100);
    mods[Order::maximum-1].priority=INT32_MAX;
    longTrial.apply(nullptr,&list,countCall);
    CHECK(calls==4101 && longTrial.large==4609);
    mods[Order::maximum-1].priority=mods[Order::maximum-2].priority;
    longTrial.audit=true;
    longTrial.apply(nullptr,&list,countCall);
    CHECK(longTrial.before.pointers[0]==reinterpret_cast<Word>(values[0]) &&
          calls==4102 && longTrial.largeChecked==4099 && !longTrial.different);
    calls=0;
    list.end=list.first+32;
    mods[31].priority=INT32_MAX;
    CHECK(!order.stable(&list));
    mods[31].priority=mods[30].priority;
    CHECK(order.stable(&list));
    std::swap(values[30],values[31]);
    Order ties;
    CHECK(ties.stable(&list) && !order.matches(ties));
    mods[0].interrupt=1;
    CHECK(!order.stable(&list));
    list.interrupt=1;
    mods[10].echo=1;
    CHECK(!order.stable(&list));
    list.echo=1;
    CHECK(order.stable(&list));
    AcquireSRWLockShared(&list.lock);
    const bool contended=order.stable(&list);
    ReleaseSRWLockShared(&list.lock);
    CHECK(!contended);
    static Trial trial;
    for (unsigned i=0;i<4608;++i) trial.apply(nullptr,&list,countCall);
    CHECK(calls==4098 && trial.eligible==4608 && !trial.different);
    trial.audit=true;
    trial.apply(nullptr,&list,change);
    CHECK(trial.different==1);
    list.interrupt=1;
    trial.apply(nullptr,&list,countCall);
    CHECK(calls==4099 && trial.eligible==4609);
    anims[0].mod=nullptr;
    CHECK(!order.stable(&list));
    return true;
}

// The trail only fetches early. Whatever it remembers, each list gets the same answer.
static bool trails() {
    struct Mod { char pad[0xd8]{}; int priority{}; char rest[0x100]{}; };
    struct Animation { char pad[0x108]{}; Mod* mod{}; };
    struct List { SRWLOCK lock=SRWLOCK_INIT; char pad[32]{}; void** first{}; void** end{}; char rest[16]{}; };
    static Trail trail;
    static char objects[Trail::maximum+100];
    for (int walk=0;walk<3;++walk) for (unsigned i=0;i<std::size(objects);++i) {
        const auto step=trail.visit(objects+i);
        CHECK(i<Trail::maximum?step && step->list==objects+i:!step);
    }
    CHECK(trail.visit(objects+5)->list==objects+5 && trail.visit(objects)->list==objects && trail.visit(objects+9)->list==objects+9);

    constexpr unsigned count=600;
    const auto area=[](std::size_t n) { return static_cast<char*>(VirtualAlloc(nullptr,n,MEM_RESERVE|MEM_COMMIT,PAGE_READWRITE)); };
    static Trial trial;
    static Mod mods[2]{};
    mods[1].priority=1;
    std::array<char*,count> pages{};
    std::vector<List> lists(count);
    // An animation that is gone, a list that grows and one that is in the wrong order.
    for (unsigned i=0;i<count;++i) {
        CHECK(pages[i]=area(4096));
        const auto items=reinterpret_cast<void**>(pages[i]);
        for (unsigned k=0;k<8;++k) {
            const auto animation=reinterpret_cast<Animation*>(pages[i]+0x100+k*sizeof(Animation));
            animation->mod=&mods[0];
            items[k]=animation;
        }
        lists[i].first=items;
        lists[i].end=items+1+i%7;
    }
    calls=0;
    for (int walk=0;walk<20;++walk) for (auto& list:lists) trial.apply(nullptr,&list,countCall);
    const auto sampled=calls;
    CHECK(trial.eligible==20*count && sampled==trial.checked && !trial.different);
    for (unsigned i=0;i<count;i+=2) {
        const auto moved=area(4096);
        CHECK(moved);
        std::memcpy(moved,pages[i],4096);
        for (unsigned k=0;k<8;++k) reinterpret_cast<void**>(moved)[k]=moved+0x100+k*sizeof(Animation);
        lists[i].first=reinterpret_cast<void**>(moved);
        lists[i].end=lists[i].first+8;
        CHECK(VirtualFree(pages[i],0,MEM_RELEASE));
        pages[i]=moved;
        if (i%4==0) reinterpret_cast<Animation*>(moved+0x100+7*sizeof(Animation))->mod=&mods[1];
    }
    const auto before=trial.eligible;
    trial.audit=true;
    calls=0;
    for (auto& list:lists) trial.apply(nullptr,&list,countCall);
    CHECK(trial.eligible-before==count-count/4 && calls==count && !trial.different);
    std::reverse(lists.begin(),lists.begin()+count/2);
    for (auto& list:lists) trial.apply(nullptr,&list,countCall);
    CHECK(trial.eligible-before==2*(count-count/4) && calls==2*count && !trial.different);
    for (const auto page:pages) CHECK(VirtualFree(page,0,MEM_RELEASE));
    return true;
}

static bool inspect(HMODULE image) {
    Reader view{Reader::mapped(image)};
    CHECK(view.base);
    const auto dos=view.read<IMAGE_DOS_HEADER>(0);
    const auto pe=view.read<IMAGE_NT_HEADERS64>(dos.e_lfanew);
    auto at=pe.OptionalHeader.DataDirectory[IMAGE_DIRECTORY_ENTRY_IMPORT].VirtualAddress;
    std::vector<unsigned char> bytes(view.data.size());
    for (const auto region:{view.code,view.constants})
        std::memcpy(bytes.data()+region.begin,view.data.data()+region.begin,region.end-region.begin);
    const auto locks=Reader::kernelLocks();
    unsigned found{};
    for (;at;at+=sizeof(IMAGE_IMPORT_DESCRIPTOR)) {
        const auto lib=view.read<IMAGE_IMPORT_DESCRIPTOR>(at);
        if (!lib.Name) break;
        if (!lib.OriginalFirstThunk || !lib.FirstThunk) continue;
        for (Word index=0;;index+=8) {
            const auto name=view.read<Word>(lib.OriginalFirstThunk+index);
            if (!name) break;
            if (name>view.data.size()-64) continue;
            const auto proc=reinterpret_cast<Word>(GetProcAddress(GetModuleHandleW(L"kernel32.dll"),
                reinterpret_cast<const char*>(view.data.data()+name+2)));
            const auto slot=lib.FirstThunk+index;
            if (!proc || std::find(locks.begin(),locks.end(),proc)==locks.end()) continue;
            CHECK(view.constants.contains(slot,8));
            std::memcpy(bytes.data()+slot,&proc,8);
            ++found;
        }
    }
    CHECK(found==4);
    view.data=bytes;
    if (!view.find(locks)) view.base=pe.OptionalHeader.ImageBase;
    const auto site=view.find(locks);
    CHECK(site && site.partition);
    const auto action=site.action-view.base;
    const auto project=site.caller-view.base-0x59;
    const auto sort=view.relative(action+0x103);
    const auto loop=view.relative(sort+0x46);
    const auto priority=view.relative(loop+0x34);
    const auto median=view.relative(sort+0x7e);
    for (auto pos:{sort+0x7d,sort+0x9b,sort+0x28f,sort+0x29b,sort+0x2b7,
                    median+0x53,median+0x60,median+0x27c,median+0x295}) {
        bytes[pos]^=1;
        const auto fallback=view.find(locks);
        CHECK(fallback && !fallback.partition);
        bytes[pos]^=1;
    }
    auto wrong=locks;
    std::swap(wrong[0],wrong[2]);
    CHECK(!view.find(wrong));
    for (const auto pos:{action,action+0x39,action+0x43,action+0x6f,action+0x120,action+0x12d,
                         action+0x19d,action+0x20d,action+0xa6,project+0x56,priority+9,sort+0x3d,
                         loop+0x40,loop+0x32,view.relative(action+0x58)+3}) {
        bytes[pos]^=1;
        CHECK(!view.find(locks));
        bytes[pos]^=1;
    }
    // Move a complete priority getter and all of its call destinations together.
    const auto moved=view.code.end-16;
    std::memcpy(bytes.data()+moved,bytes.data()+priority,14);
    for (unsigned end:{0x34,0x3e,0x78,0x82}) {
        const auto disp=static_cast<std::int32_t>(moved-(loop+end));
        std::memcpy(bytes.data()+loop+end-4,&disp,4);
    }
    CHECK(view.find(locks).action==site.action && !view.find(locks).partition);
    auto relocate=[&](Word start,Word end) {
        for (Word i=start;i+5<=end;++i)
            if (bytes[i]==0xe8 && view.relative(i+5)==priority) {
                const auto disp=static_cast<std::int32_t>(moved-(i+5));
                std::memcpy(bytes.data()+i+1,&disp,4);
            }
    };
    relocate(sort,loop);
    relocate(median,median+0x296);
    CHECK(view.find(locks).partition);
    std::vector<RUNTIME_FUNCTION> rows(view.functions.begin(),view.functions.end());
    for (auto row:view.functions) if (row.BeginAddress==project) rows.push_back(row);
    view.functions=rows;
    CHECK(!view.find(locks));
    return true;
}

int wmain(int argc,wchar_t** argv) {
    if (!inputs() || !trails()) return 1;
    std::puts("PASS OAR refresh order, flags, bounds, contended lock, sampled rollback and stale addresses");
    if (argc==1) return 0;
    if (argc!=2) return 2;
    const auto file=CreateFileW(argv[1],GENERIC_READ,FILE_SHARE_READ,nullptr,OPEN_EXISTING,0,nullptr);
    if (file==INVALID_HANDLE_VALUE) return 3;
    const auto map=CreateFileMappingW(file,nullptr,PAGE_READONLY|SEC_IMAGE_NO_EXECUTE,0,0,nullptr);
    CloseHandle(file);
    if (!map) return 4;
    const auto image=MapViewOfFile(map,FILE_MAP_READ,0,0,0);
    CloseHandle(map);
    if (!image) return 5;
    const bool ok=inspect(static_cast<HMODULE>(image));
    if (!UnmapViewOfFile(image) || !ok) return 6;
    std::puts("PASS read-only OAR refresh identification, relocated call, changed semantics and ambiguity");
    return 0;
}
