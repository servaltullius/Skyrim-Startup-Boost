#include "PCH.h"
#include "../suite/SuiteModules.h"
#include "../suite/SuiteMinHook.h"
#include "../combo/MatchModule.h"
#include "ProjectIndex.h"
#ifdef STARTUP_UNIVERSAL
#include "OarExit.h"
#endif
#include <intrin.h>
#ifdef STARTUP_OAR_FCL_TRIAL
#include "ProjectBatch.h"
#endif

namespace startup::suite::OarProjects {
#ifdef STARTUP_BETA1
    void withAttributes(std::uintptr_t image, void(*load)(void*), void* self);
#endif
    namespace {
        using Address=std::uintptr_t;
        using Index=std::uint16_t;
        using Hash=std::optional<std::string>;
        using HashTable=std::unordered_map<std::string,Index>;
        using Load=void(*)(void*);
        using Build=void(*)(void*,const char*,void*,void*);
        using Add=Index(*)(void*,std::string_view,const Hash&);
        using Refresh=void(*)(void*,void*);
        using Final=void(*)(void*,void**);
        Load load{};
        Build build{};
        Add add{};
        Refresh refresh{};
        Final finalize{};
        Address image{};
        std::array<void*,5> targets{};
        bool installed{},audit{};
        std::atomic_bool enabled{};
        thread_local bool initial{};
        struct Array { Address* data; int size; unsigned capacity; };
        struct Read {
            void* lock;
            explicit Read(void* list) {
                reinterpret_cast<void*(*)(Read*,void*)>(image+0x22b8a0)(this,list);
            }
            ~Read() { reinterpret_cast<void(*)(Read*)>(image+0x22bb10)(this); }
            Read(const Read&)=delete;
        };
        struct Digest {
            std::uint64_t state=14695981039346656037ull;
            void number(std::uint64_t n) { state=(state^n)*1099511628211ull; }
            void text(std::string_view s) {
                number(s.size());
                for(unsigned char c:s) number(c);
            }
            void sorted(std::vector<std::uint64_t>& values) {
                std::sort(values.begin(),values.end());
                number(values.size());
                for(auto value:values) number(value);
            }
        };
#ifdef STARTUP_OAR_FCL_TRIAL
        struct Batches;
#endif
        struct Scope {
            void* strings;
            void* owner{};
            Names names;
            std::unordered_map<void*,Order> orders;
            std::size_t calls{},appends{},found{},hashed{},slow{},checks{},different{};
            std::size_t updates{},repeated{},compared{},changed{};
            std::size_t rows{};
            std::vector<std::pair<Index,std::uint64_t>> results;
            Digest inputs,base;
            std::vector<std::uint64_t> requests,members;
            std::size_t verified{};
            bool failed{};
#ifdef STARTUP_OAR_FCL_TRIAL
            Batches* batches{};
#endif
        };
        thread_local Scope* current{};
        template<class T>
        T& field(void* p,std::size_t offset) {
            return *reinterpret_cast<T*>(static_cast<std::byte*>(p)+offset);
        }
#ifdef STARTUP_OAR_FCL_TRIAL
#include "BatchHooks.inl"
#endif
        void onLoad(void* self) {
            const auto caller=reinterpret_cast<Address>(_ReturnAddress())-image;
            const auto saved=initial;
            initial=caller==0x151cc4 && enabled.load();
            struct Reset { bool value; ~Reset(){ initial=value; } } reset{saved};
#ifdef STARTUP_BETA1
            if (initial && settings().reuseFileAttributes) return withAttributes(image, load, self);
#endif
            load(self);
        }
        // The final pass is distinct from the per-submod refresh. Always run
        // it natively. Fingerprint the resulting order, never pointer values.
        void finalPass(void* fn,void** arg) {
            finalize(fn,arg);
            auto* s=current;
            if(!s || !arg || !*arg) return;
            auto* list=*arg;
            Read guard(list);
            auto first=field<void**>(list,0x28);
            auto last=field<void**>(list,0x30);
            if(!first || last<=first) return;
            Digest data,canonical;
            data.number(field<bool>(list,0x41));
            data.number(field<bool>(list,0x42));
            canonical.state=data.state;
            canonical.number(field<Index>(*first,0xa8));
            std::vector<std::uint64_t> tied;
            std::int32_t previous{};
            for(auto i=first;i!=last;++i) {
                const auto priority=field<std::int32_t>(field<void*>(*i,0x108),0xd8);
                const auto& path=field<std::string>(*i,0xb0);
                auto disabled=field<bool>(*i,0xaa);
                data.text(path);
                data.number(priority);
                data.number(disabled);
                // Normalize *only* the diagnostic for equal priority. Keep
                // the actual sequence and a separate order-sensitive digest.
                if (i==first || priority!=previous) {
                    if (i!=first) canonical.sorted(tied);
                    tied.clear();
                    canonical.number(priority);
                    previous=priority;
                }
                Digest row;
                row.text(path);
                row.number(disabled);
                try { tied.push_back(row.state); }
                catch(const std::bad_alloc&) { s->failed=true; return; }
                ++s->rows;
            }
            canonical.sorted(tied);
            try {
                s->members.push_back(canonical.state);
                s->results.emplace_back(field<Index>(*first,0xa8),data.state);
            }
            catch(const std::bad_alloc&) { s->failed=true; }
        }
#ifdef STARTUP_COMBO_TRIAL
        void verifyEnd(Scope& scope) {
            const auto begin=Clock::now();
            EndCheck check;
            for (const auto& [list,history]:scope.orders) {
                if (!check.include(history)) continue;
                auto snapshot=[&](Order& out) {
                    Read guard(list);
                    auto first=field<void**>(list,0x28);
                    auto last=field<void**>(list,0x30);
                    if (!first || last<=first || last-first>UINT16_MAX) return false;
                    out.flags=unsigned(field<bool>(list,0x41))+2u*field<bool>(list,0x42);
                    out.after.reserve(last-first);
                    for (auto i=first;i!=last;++i) {
                        auto* sub=field<void*>(*i,0x108);
                        out.after.push_back({*i,field<std::int32_t>(sub,0xd8),
                                             field<bool>(sub,0x162),field<bool>(sub,0x170)});
                    }
                    return true;
                };
                // The fingerprinted refresh reads only the list argument.
                // Drop the read guard before native refresh takes its own locks.
                try { check.verify(snapshot,[&]{ refresh(nullptr,list); }); }
                catch (const std::bad_alloc&) { ++check.invalid; break; }
            }
            if (check.failed()) {
                scope.failed=true;
                enabled=false;
            }
            SKSE::log::info("OAR_END lists={} rows={} ties={} order_diff={} flag_diff={} invalid={} ns={}",
                check.lists,check.rows,check.ties,check.orderDiff,check.flagDiff,check.invalid,elapsed(begin));
        }
#endif
        void create(void* self,const char* path,void* strings,void* db) {
            if(!initial || !strings || current ||
               reinterpret_cast<Address>(_ReturnAddress())-image!=0x1454bc)
                return build(self,path,strings,db);
            Scope scope{strings};
#ifdef STARTUP_OAR_FCL_TRIAL
            std::optional<Batches> batch;
            if (batching) scope.batches=&batch.emplace();
#endif
            auto& names=field<Array>(strings,0x30);
            for(int i=0;i<names.size;++i) {
                const auto name=reinterpret_cast<const char*>(names.data[i]&~Address(1));
                scope.base.text(name?name:"");
            }
            current=&scope;
            struct Clear { ~Clear(){current=nullptr;} } clear;
            build(self,path,strings,db);
            current=nullptr;
#ifdef STARTUP_COMBO_TRIAL
            if (batch && batch->skipped && !batchAudit && settings().verifyEnd) verifyEnd(scope);
#endif
#ifdef STARTUP_OAR_FCL_TRIAL
            if (batch) SKSE::log::info("OAR_BATCH projects={} submods={} visits={} skipped={} bypassed={} proven={} different={}",
                batch->projects.size(),batch->submods,batch->visits,batch->skipped,batch->bypassed,batch->proven,batch->different);
#endif
            Digest nameDigest,orderDigest;
            for(int i=0;i<names.size;++i) {
                const auto name=reinterpret_cast<const char*>(names.data[i]&~Address(1));
                nameDigest.text(name?name:"");
            }
            std::sort(scope.results.begin(),scope.results.end());
            for(const auto& [id,hash]:scope.results) {
                orderDigest.number(id);
                orderDigest.number(hash);
            }
            SKSE::log::info("OAR_RESULT names={} lists={} rows={} paths={} order={}",
                names.size,scope.results.size(),scope.rows,nameDigest.state,orderDigest.state);
            Digest requests,members;
            requests.sorted(scope.requests);
            members.sorted(scope.members);
            SKSE::log::info("OAR_INPUT base={} sequence={} requests={} members={} verified={}",
                scope.base.state,scope.inputs.state,requests.state,members.state,scope.verified);
            SKSE::log::info("OAR_NAMES calls={} new={} existing={} hashes={} native={} checked={} different={}",
                scope.calls,scope.appends,scope.found,scope.hashed,scope.slow,scope.checks,scope.different);
            SKSE::log::info("OAR_ORDER lists={} updates={} stationary={} checked={} different={} fallback={}",
                scope.orders.size(),scope.updates,scope.repeated,scope.compared,scope.changed,scope.failed);
        }

        // These layouts refer to the one verified OAR 3.0.2.0 build.
        // The plugin owns its array, string storage and hash nodes. Only it
        // constructs the strings, grows the array and allocates map entries.
        struct Insert { void* node; bool inserted; };
        static_assert(sizeof(Array)==16 && sizeof(HashTable)==64 && sizeof(Hash)==40);
        Index append(void* project,std::string_view path,const Hash& hash) {
            const auto caller=reinterpret_cast<Address>(_ReturnAddress())-image;
            auto* s=current;
            if(!s || s->failed || (caller!=0x1d3459 && caller!=0x1d3602) ||
               !project || field<void*>(project,0x98)!=s->strings)
                return add(project,path,hash);
            if(!s->owner) s->owner=project;
            auto& names=field<Array>(s->strings,0x30);
            const auto n=names.size;
            auto slow=[&]{ ++s->slow; return add(project,path,hash); };
            if(s->owner!=project || !names.data || n<=0 || n>=UINT16_MAX ||
               unsigned(n)>(names.capacity&0x3fffffff) || path.empty() || path.contains('\0')) {
                s->failed=true;
                return slow();
            }
            const auto useHash=hash && *reinterpret_cast<const bool*>(image+0x362571);
            const auto& table=field<HashTable>(project,0xb0);
            Digest request;
            request.text(path);
            request.number(useHash);
            if(useHash) request.text(*hash);
            try { s->requests.push_back(request.state); }
            catch(const std::bad_alloc&) { s->failed=true; return add(project,path,hash); }
            ++s->calls;
            s->inputs.number(request.state);
            auto verified=[&](Index index,bool valid) {
                if(valid) ++s->verified;
                else {
                    ++s->different;
                    s->failed=true;
                    enabled=false;
                }
                return index;
            };
            auto checkNew=[&](Index result) {
                if(result!=n || names.size!=n+1) return false;
                const auto name=reinterpret_cast<const char*>(names.data[n]&~Address(1));
                if(!name || path!=name) return false;
                if(!useHash) return true;
                auto it=table.find(*hash);
                return it!=table.end() && it->second==result;
            };
            // OAR counts hash collisions as duplicates even when the path differs.
            if(useHash) {
                const auto it=table.find(*hash);
                if(it!=table.end()) {
                    ++s->hashed;
                    const auto expected=it->second;
                    auto actual=add(project,path,hash);
                    return verified(actual,actual==expected && expected<n && names.size==n);
                }
            }
            std::optional<Index> existing;
            try {
                if(!s->names.extend(n,[&](auto i){
                    return reinterpret_cast<const char*>(names.data[i]&~Address(1));
                })) {
                    s->failed=true;
                } else existing=s->names.find(path);
            } catch(const std::bad_alloc&) { s->failed=true; }
            if(s->failed) return slow();
            if(!existing && n>=*reinterpret_cast<const Index*>(image+0x36202c)) return slow();
            if(!existing && unsigned(n)==(names.capacity&0x3fffffff)) {
                auto actual=slow();
                return verified(actual,checkNew(actual));
            }
            if(existing) ++s->found;
            else ++s->appends;
            if(audit || s->calls<=16 || s->calls%256==0) {
                const auto actual=add(project,path,hash);
                ++s->checks;
                return verified(actual,existing ? actual==*existing && names.size==n : checkNew(actual));
            }
            if(existing) {
                const auto name=reinterpret_cast<const char*>(names.data[*existing]&~Address(1));
                if(name && path==name) return verified(*existing,true);
                return verified(add(project,path,hash),false);
            }
            // Same append-only, spare-capacity path as OAR. Never call the
            // original a second time once the append has started.
            Address value{};
            reinterpret_cast<void*(*)(Address*,const char*)>(image+0x22e7b0)(&value,path.data());
            names.data[n]=value;
            ++names.size;
            if(useHash) {
                Insert inserted{};
                reinterpret_cast<Insert*(*)(void*,Insert*,const std::string&)>(image+0x1d0770)(
                    &field<HashTable>(project,0xb0),&inserted,*hash);
                field<Index>(inserted.node,0x30)=static_cast<Index>(n);
            }
            return verified(static_cast<Index>(n),checkNew(static_cast<Index>(n)));
        }

        void update(void* fn,void* list) {
            auto* s=current;
            if(!s || s->failed || !list || reinterpret_cast<Address>(_ReturnAddress())-image!=0x1dd189)
                return refresh(fn,list);
            ++s->updates;
            void** first{};
            void** last{};
            std::size_t count{};
            auto get=[&](std::size_t i){
                auto* anim=first[i];
                auto* sub=field<void*>(anim,0x108);
                return Entry{anim,field<std::int32_t>(sub,0xd8),field<bool>(sub,0x162),field<bool>(sub,0x170)};
            };
            auto flags=[&]{return unsigned(field<bool>(list,0x41))+2u*field<bool>(list,0x42);};
            Order* history{};
            try { history=&s->orders[list]; }
            catch(const std::bad_alloc&) { s->failed=true; }
            if(!history) return refresh(fn,list);
            bool repeat{},skip{};
            {
                Read guard(list);
                first=field<void**>(list,0x28);
                last=field<void**>(list,0x30);
                if(first && last>first && last-first<=UINT16_MAX) {
                    count=std::size_t(last-first);
                    repeat=history->same(count,flags(),get);
                    skip=repeat && history->ready();
                    if(skip) {
#ifdef STARTUP_COMBO_TRIAL
                        // Includes sampled repetitions that prove a later batch bypass.
                        history->repeated=true;
#endif
                        ++s->repeated;
                        if(!audit && s->repeated%512!=0) return;
                        ++s->compared;
                    }
                }
            }
            refresh(fn,list);
            if(!count) return;
            Read guard(list);
            if(first!=field<void**>(list,0x28) || last!=field<void**>(list,0x30) ||
               (skip && !history->same(count,flags(),get))) {
                ++s->changed;
                s->failed=true;
                enabled=false;
                return;
            }
            try { history->remember(count,flags(),get,repeat); }
            catch(const std::bad_alloc&) { s->failed=true; }
        }
    }

    static auto verifyAt(Address base) {
        return [base](std::size_t first,std::size_t end,std::string_view hash) {
            return modules::sha256(StartupShaders::View{reinterpret_cast<const StartupShaders::Byte*>(base+first),end-first})==hash;
        };
    }

    // InputLoaded and DataLoaded can see different modules or modified code.
    // Do not publish or reuse the result of the speculative check.
    Address supportedImage() {
        using namespace startup::modules;
        const auto base=confirmed(L"OpenAnimationReplacer.dll",
            "A433CF83AF7878DCAD14177FD6FF209FBE5DBA5059741F18B4DF82E24400AF4E",0x19f320,0x19f4bf-0x19f320,
            "1D06ED6153FF009B5AE8E078727E1F1FCFF3554B6D8404E317350C8A3F49409F");
        const auto same = verifyAt(base);
        if(!base ||
           !same(0x18d500,0x18ea3b,"E7996A57E46FA599F78476CBD951B4952E335AB02FA0A6740C8F96E867759FB3") ||
           !same(0x1dc260,0x1dc611,"26748CCC9916BC3AEFFC74681D57A8E61690FC07063EB7F4F7547F2A904C7A69") ||
           !same(0x1d3290,0x1d38e9,"0F9E7258F12C141FD95BADBB6BE01A3D030EF1113125F81E7C21C26BB20D0052") ||
           !same(0x22e7b0,0x22e887,"73995ECA5DA56D5E51BCBDBE5107FF499EDD086DF935C4449F1DD02C2748CE9A") ||
           !same(0x1d0770,0x1d0a6d,"235836A974658A85471F55DCFB02B65BC2C6E92AF77E061580420AB829752F84") ||
           !same(0x1a3670,0x1a3696,"CDC5EF7E35920770203EDA8DE266D0B2A0AA7F1611AF07B467D73A0FDE4DAA7F") ||
           !same(0x1cc070,0x1cc275,"139FD49C9EE1663A72984D0C924FB295247DB8A65E69FB8619BBD31BC86E6A40") ||
           !same(0x1dd130,0x1dd1cd,"EA2626BFD42FCFF6968A0279170849CB8C180129626BCBF4F5E953B2C6AE57CE") ||
           !same(0x1dcf30,0x1dcf3c,"7735485B2594EED27047C268924D71B81EA86588C664DB6DFB1E80D825FECC6D") ||
           !same(0x1cb140,0x1cb1ee,"2396E8A779AB0994EB66DA875438C48424BBB95C2737B78AA9525B0B53A2A782") ||
           !same(0x1cbaf0,0x1cbb00,"FA900E351F8B7B2601610E5B31F1B2D7485013452FE3FA978890110A9CA31291") ||
           !same(0x1cbbd0,0x1cbbe0,"C4F46594FB46DA36F3BFBA9A6DBDF8D57EE72757AAB618A8D41EB79F6D826CD8") ||
           !same(0x1cbbe0,0x1cbbf0,"210BF6F7D5811EFC263B96DDC831C889FBA57E440253F836357139CB97332FC5") ||
           !same(0x22b8a0,0x22b968,"467C4113D71D8A7ED12051EC4730DA9E4C1EA7ECED297B352D7617A6CAFEE9DA") ||
           !same(0x22bb10,0x22bbc5,"B983F0985B6025E203594F52823DE9E66899A2E5E3E50018D4547F977281714F") ||
           !same(0x1dc710,0x1dc880,"E3333562820FB48A4DCD5BE963EBFEC22F5E332FAD280FAA3FB101FC221B5B87") ||
           !same(0x1dbb80,0x1dbbeb,"11975CC66A12715B9B399F9BED36BA1CB9F50F94297C2616A904D1CDA0D85EA8") ||
           !same(0x1cff90,0x1d03ca,"D8402300FA67F4E24CBB1ADE7572DCD75E9CF38437C886C0484BF918ECABB31C") ||
           !same(0x1dbff0,0x1dc10b,"F4BA517D8AFFC55693DDF3A251EA30630BBD2A13F5F51C20FE7AF12BBA0E8E3E") ||
           !same(0x1dc110,0x1dc22b,"3FBB91C211296243C5DEFE5445E50A57A5831019F33876F64B58DC7E5E91A3AE")) return 0;
        return base;
    }

#ifdef STARTUP_OAR_NAME_SCAN
    // Called on the same SKSE delivery thread after armListeners. Do not
    // rehash code already changed by the legacy hooks.
    bool usesProjectHooks() noexcept { return installed || image!=0; }
#endif
    void start() {
#ifdef STARTUP_UNIVERSAL
        // The exit hooks do not depend on the plugin's build, unlike the rest.
        if (const auto plugin=GetModuleHandleW(L"OpenAnimationReplacer.dll"); plugin && REL::Module::IsSE())
            SKSE::log::info("OAR_EXIT installed={}",OarExit::install(plugin));
#endif
        image = supportedImage();
        if (!image) {
            SKSE::log::info("OAR_PROJECTS skipped=absent_or_unsupported");
            return;
        }
        auto hook=[](unsigned i,Address offset,auto callback,auto& orig){
            targets[i]=reinterpret_cast<void*>(image+offset);
            return MH_CreateHook(targets[i],reinterpret_cast<void*>(callback),
                reinterpret_cast<void**>(&orig))==MH_OK;
        };
        audit=settings().audit(Module::OarProjects);
        installed=SuiteMinHook::initialize()==MH_OK && hook(0,0x19f320,onLoad,load) &&
            hook(1,0x18d500,create,build) && hook(2,0x1dc260,append,add) &&
            hook(3,0x1cc070,update,refresh) && hook(4,0x1a3670,finalPass,finalize) &&
            SuiteMinHook::enableTargets(targets)==MH_OK;
#ifdef STARTUP_OAR_FCL_TRIAL
        if (installed && settings().allows(Module::OarBatch)) startBatch(verifyAt(image));
#endif
        enabled=installed;
        SKSE::log::info("OAR_PROJECTS installed={} audit={}",installed,audit);
    }
    void finish() {
        enabled=false;
        if(installed) {
#ifdef STARTUP_OAR_FCL_TRIAL
            if (batching) finishBatch();
#endif
            const auto status=SuiteMinHook::disableTargets(targets);
            SKSE::log::info("OAR_DONE disable={}",int(status));
        }
    }
}
