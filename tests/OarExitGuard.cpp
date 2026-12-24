#include <Windows.h>
#include <array>
#include "../startup/suite/SuiteMinHook.h"
#include "../startup/oar/ExitGuard.h"
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <map>
#include <random>
#include <set>
#include <utility>

#define CHECK(test) do { if (!(test)) {std::fprintf(stderr,"FAIL line %d\n",__LINE__);std::abort();} } while(false)
using namespace startup::suite;
using namespace startup::suite::OarExit;

// A small engine. The real hooks go onto its three functions.
struct Form {std::uint32_t handle{}; bool character{},scene{};};
static std::map<std::uint32_t,Form*> handles;
static std::set<std::pair<std::uint32_t,Form*>> given;  // A handle comes back, but never for the same address.
static std::mt19937 handleRandom(5);
static int holders{};
static int released{},foreign{},shutdowns{};
static bool sceneManager=true,stopped{};
static std::set<void*> detached;

__declspec(noinline) static void engineMake(void* form) {
    auto& f=*static_cast<Form*>(form);
    do f.handle=1+handleRandom()%32; while (handles.contains(f.handle) || !given.insert({f.handle,&f}).second);
    handles[f.handle]=&f;
}
__declspec(noinline) static void engineRelease(const void* object) {
    released+=object!=nullptr;
}
__declspec(noinline) static void foreignRelease(const void* object) {
    foreign+=object!=nullptr;
}
__declspec(noinline) static void engineShutdown() {
    for (auto& [handle,f]:handles) CHECK(!f->scene || !f->character || detached.empty() || !detached.contains(f));
    ++shutdowns;
}

struct Held {
    Form* form{};
    explicit Held(Form* at):form(at) {holders+=form!=nullptr;}
    Held(const Held&)=delete;
    ~Held() {holders-=form!=nullptr;}
    void* get() const {return form;}
};
struct Engine {
    static bool isCharacter(void* form) {return static_cast<Form*>(form)->character;}
    static std::uint32_t handle(void* form) {return static_cast<Form*>(form)->handle;}
    static bool alive() {return sceneManager;}
    static Held find(std::uint32_t handle) {auto it=handles.find(handle); return Held(it==handles.end()?nullptr:it->second);}
    static void detach(void* form) {
        CHECK(!shutdowns && holders==1);
        static_cast<Form*>(form)->scene=false;
        CHECK(detached.insert(form).second);
    }
    static void stopped();
    static void note(const char*) {}
};
using Exit=Guard<Engine>;
static void* targets[]{reinterpret_cast<void*>(&engineMake),reinterpret_cast<void*>(&engineShutdown),reinterpret_cast<void*>(&engineRelease)};
void Engine::stopped() {
    CHECK(shutdowns==1);
    ::stopped=true;
    void* late[]{targets[2]};
    CHECK(SuiteMinHook::enableTargets(late)==MH_OK);
}

// The plugin is a section of its own. Its last call can be a plain jump, as in
// the reference wrapper of CommonLib.
#pragma code_seg(push,".plug")
static void (*volatile make)(void*)=engineMake;
static void (*volatile release)(const void*)=engineRelease;
__declspec(noinline) static int pluginMake(void* form) {make(form); return 1;}
__declspec(noinline) static void pluginWrapper(const void* object) {release(object);}
__declspec(noinline) static int pluginRelease(const void* object) {pluginWrapper(object); return 1;}
#pragma code_seg(pop)
__declspec(noinline) static int otherMake(void* form) {make(form); return 1;}
__declspec(noinline) static int otherRelease(const void* object) {release(object); return 1;}

// Another mod can put its own long jump on the last function while the game runs.
static void write(const std::array<std::uint8_t,14>& code) {
    DWORD old{};
    CHECK(VirtualProtect(targets[2],code.size(),PAGE_EXECUTE_READWRITE,&old));
    std::memcpy(targets[2],code.data(),code.size());
    CHECK(VirtualProtect(targets[2],code.size(),old,&old) && FlushInstructionCache(GetCurrentProcess(),targets[2],code.size()));
}

static Range section(const char* name) {
    const auto base=reinterpret_cast<std::uintptr_t>(GetModuleHandleW(nullptr));
    const auto* nt=reinterpret_cast<const IMAGE_NT_HEADERS64*>(base+reinterpret_cast<const IMAGE_DOS_HEADER*>(base)->e_lfanew);
    const auto* s=IMAGE_FIRST_SECTION(nt);
    for (unsigned i=0;i<nt->FileHeader.NumberOfSections;++i,++s)
        if (!std::strncmp(reinterpret_cast<const char*>(s->Name),name,8))
            return {base+s->VirtualAddress,base+s->VirtualAddress+s->Misc.VirtualSize};
    return {};
}

int main() {
    Exit::plugin=section(".plug");
    CHECK(Exit::plugin.contains(reinterpret_cast<void*>(&pluginMake)) && !Exit::plugin.contains(reinterpret_cast<void*>(&otherMake)));
    CHECK(!Range{}.contains(nullptr) && !Exit::plugin.contains(reinterpret_cast<void*>(Exit::plugin.end)));
    CHECK(SuiteMinHook::initialize()==MH_OK);
    CHECK(MH_CreateHook(targets[0],reinterpret_cast<void*>(&Exit::make),reinterpret_cast<void**>(&Exit::makeTemporary))==MH_OK);
    CHECK(MH_CreateHook(targets[1],reinterpret_cast<void*>(&Exit::shutdown),reinterpret_cast<void**>(&Exit::shutdownEngine))==MH_OK);
    CHECK(MH_CreateHook(targets[2],reinterpret_cast<void*>(&Exit::release),reinterpret_cast<void**>(&Exit::releaseReference))==MH_OK);
    void* early[]{targets[0],targets[1]};
    CHECK(SuiteMinHook::enableTargets(early)==MH_OK);
    Exit::late.take(targets[2]);
    static void (*volatile quit)()=engineShutdown;

    std::array<std::uint8_t,14> engine{},jump{0xff,0x25};
    std::memcpy(engine.data(),targets[2],engine.size());
    const auto to=reinterpret_cast<std::uintptr_t>(&foreignRelease);
    std::memcpy(jump.data()+6,&to,sizeof to);

    std::mt19937 random(1597);
    int tracked{},gone{},missing{},patched{};
    for (int round=0;round<400;++round) {
        Form pool[12]{};
        handles.clear(); given.clear(); detached.clear(); released=foreign=shutdowns=0; ::stopped=false; Exit::count=0;
        sceneManager=random()%8!=0;
        const bool taken=random()%4==0;
        std::set<void*> mine;  // The living characters of the plugin.
        int calls{},made{};
        for (int step=0;step<40;++step) {
            auto& f=pool[random()%std::size(pool)];
            const bool plugin=random()%2,character=random()%3!=0;
            switch (random()%4) {
            case 0:  // A new form, perhaps at the address of a deleted one.
                if (f.handle || (plugin && character && made==static_cast<int>(std::size(Exit::made)))) break;
                f.character=character; f.scene=true;
                plugin?pluginMake(&f):otherMake(&f);
                if (plugin && character) {mine.insert(&f); ++made;}
                break;
            case 1:  // Deleted during play.
                if (!f.handle) break;
                gone+=mine.erase(&f)!=0;
                handles.erase(f.handle); f={};
                break;
            default:  // Before the shutdown every release belongs to the engine.
                plugin?pluginRelease(&f):otherRelease(&f);
                CHECK(released==++calls);
            }
        }
        CHECK(Exit::count==static_cast<std::size_t>(made));
        if (taken) write(jump);
        quit();
        CHECK(shutdowns==1 && ::stopped==!taken);
        CHECK(detached==(sceneManager?mine:std::set<void*>{}));
        for (auto& f:pool) if (f.handle && !detached.contains(&f)) CHECK(f.scene);
        for (int i=0;i<20;++i) {
            const bool plugin=random()%2;
            plugin?pluginRelease(&pool[0]):otherRelease(&pool[0]);
            CHECK(taken ? released==calls && foreign==i+1 : released==(calls+=!plugin) && !foreign);
        }
        tracked+=static_cast<int>(detached.size()); missing+=!sceneManager; patched+=taken;
        void* late[]{targets[2]};
        CHECK(SuiteMinHook::disableTargets(late)==MH_OK);
        if (taken) write(engine);
    }
    CHECK(tracked && gone && missing && patched);

    // More characters than slots: the first ones stay tracked and nothing is overwritten.
    Form many[std::size(Exit::made)+3]{};
    handles.clear(); given.clear(); detached.clear(); shutdowns=0; sceneManager=true; Exit::count=0;
    for (auto& f:many) {f.character=f.scene=true; pluginMake(&f);}
    quit();
    CHECK(detached.size()==std::size(Exit::made) && !detached.contains(&many[std::size(Exit::made)]));
    std::printf("PASS OAR exit guard: %d characters detached, %d deleted before, %d rounds without a scene manager, %d with foreign code\n",tracked,gone,missing,patched);
}
