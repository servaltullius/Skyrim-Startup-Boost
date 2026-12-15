#include "PCH.h"
#include "../suite/SuiteModules.h"
#include "../suite/SuiteMinHook.h"
#include "../combo/MatchModule.h"
#include "RuntimeIndex.h"
#include <intrin.h>

namespace startup::suite::KidIndex {
    namespace {
        using Distribute=void(*)(RE::TESForm*,void*);
        // KID 3.4.0.1 folds its item templates by keyword-base offset.
        // The distribution workers share the original item constructor,
        // predicate, destructor and bulk AddKeywords. No plugin data is saved.
        constexpr std::uint32_t entries[]={0x10070,0x10210,0x10750,0x10c90,0x11910,0x12590,0x135b0,0x14230};
        constexpr std::size_t offsets[]={0x40,0x1d8,0x140,0xf8,0x30,0xe8,0x90,0x70};
        constexpr auto count=std::size(entries);
        static_assert(count==std::size(offsets));
        std::array<Distribute,count> original{};
        std::array<void*,count> targets{};
        std::uintptr_t image{};
        std::atomic<bool> active{};
        bool audit{},installed{};
        std::atomic_uint64_t items{},attempts{},candidates{},misses{},fallbacks{},accepted{};
        struct Group {
            const Rule* first;
            std::size_t size;
            RE::FormType kind;
            bool simple;
            std::shared_ptr<const Index> index;
        };
        std::mutex mutex;
        std::vector<Group> groups;
        std::shared_ptr<const Index> lookup(std::span<const Rule> rules,RE::FormType type) {
            // KID links its own CRT. The suite's LC_CTYPE cannot describe
            // KID's byte comparisons. Test its actual mapping per worker.
            thread_local const bool ascii=Index::compatible(
                reinterpret_cast<int(*)(int)>(image+0xcd53c));
            std::lock_guard guard(mutex);
            if (!active.load()) return {};
            for (auto& group:groups)
                if (group.first==rules.data() && group.size==rules.size() &&
                    group.kind==type && group.simple==ascii) return group.index;
            auto index=std::make_shared<Index>(rules,type,ascii);
            groups.push_back({rules.data(),rules.size(),type,ascii,index});
            return index;
        }
        struct Item {
            alignas(16) std::byte data[256];
            explicit Item(RE::TESForm* form) {
                reinterpret_cast<void*(*)(void*,RE::TESForm*)>(image+0x47450)(data,form);
            }
            Item(const Item&)=delete;
            ~Item() { reinterpret_cast<void(*)(void*)>(image+0x155c0)(data); }
            const std::string& text(std::size_t index) const {
                return *reinterpret_cast<const std::string*>(data+8+index*sizeof(std::string));
            }
            bool passes(Rule& rule) {
                return reinterpret_cast<bool(*)(void*,Keyword*,const void*)>(image+0x47c30)(
                    data,rule.keyword,&rule.filters);
            }
        };

        bool distribute(RE::TESForm* form,void* list,std::size_t offset) {
            struct Range { Rule *first,*last,*end; };
            Range range{};
            std::memcpy(&range,list,sizeof(range));
            const auto n=reinterpret_cast<uintptr_t>(range.last)-reinterpret_cast<uintptr_t>(range.first);
            if (!range.first || n%sizeof(Rule) || n/sizeof(Rule)<2 || n/sizeof(Rule)>1000000 ||
                range.last>range.end) return false;
            std::span<Rule> rules(range.first,n/sizeof(Rule));
            auto keywords=form->As<RE::BGSKeywordForm>();
            if (!keywords || reinterpret_cast<uintptr_t>(keywords)!=reinterpret_cast<uintptr_t>(form)+offset)
                return false;
            auto index=lookup(rules,form->GetFormType());
            if (!index) return false;
            Item item(form);
            // Effects on magic items, taught spells and enchantments can
            // satisfy keyword filters without a keyword on the base form.
            const auto armor=form->As<RE::TESObjectARMO>();
            const auto weapon=form->As<RE::TESObjectWEAP>();
            const bool inherit=form->As<RE::MagicItem>() || form->As<RE::TESObjectBOOK>() ||
                (armor && armor->formEnchanting) || (weapon && weapon->formEnchanting);
            auto mask=index->start(form,item.text(0),item.text(1),item.text(2),keywords,inherit);
            std::vector<Keyword*> added;
            Ids matched;
            std::size_t tested{};
            auto visit=[&](std::size_t i) {
                const bool selected=mask.contains(i);
                tested+=selected;
                auto& rule=rules[i];
                if (!item.passes(rule)) return;
                if (!selected) ++misses;
                matched.push_back(i);
                added.push_back(rule.keyword);
                index->keyword(rule.keyword,mask);
            };
            // Audit runs the native predicate exactly once for every rule.
            // Its result wins even if the candidate mask would have skipped it.
            if (audit) for(std::size_t i=0;i<rules.size();++i) visit(i);
            else mask.ordered(visit);
            if (!added.empty()) {
                reinterpret_cast<bool(*)(RE::BGSKeywordForm*,const std::vector<Keyword*>&)>(
                    image+0x9df80)(keywords,added);
                for (auto i:matched) ++rules[i].count;
            }
            ++items;
            accepted+=added.size();
            candidates+=tested;
            attempts+=rules.size();
            return true;
        }
        template<std::size_t I>
        void dispatch(RE::TESForm* form,void* list) {
            const auto ret=reinterpret_cast<uintptr_t>(_ReturnAddress())-image;
            // Ignore book updates and any other calls outside the startup workers.
            const bool worker=ret>=0x173d6 && ret<=0x17e76 && (ret-0x173d6)%0xa0==0;
            const bool magicEffect=I==0 && ret==0x7f5c;
            if (active.load() && form && list && (worker || magicEffect)) {
                try { if (distribute(form,list,offsets[I])) return; }
                catch (const std::bad_alloc&) { active=false; }
                ++fallbacks;
            }
            original[I](form,list);
        }
        template<std::size_t... I>
        bool bind(std::index_sequence<I...>) {
            const Distribute callbacks[]={dispatch<I>...};
            for(std::size_t i=0;i<count;++i) {
                targets[i]=reinterpret_cast<void*>(image+entries[i]);
                if(MH_CreateHook(targets[i],reinterpret_cast<void*>(callbacks[i]),
                    reinterpret_cast<void**>(&original[i]))!=MH_OK) return false;
            }
            return SuiteMinHook::enableTargets(targets)==MH_OK;
        }
    }
    void start() {
        using namespace startup::modules;
        image=confirmed(L"po3_KeywordItemDistributor.dll",
            "E7526B84193E04CAB0B73735698311A36C0851C3726C7EF6CF57E2C6AA2065CE",0x10070,0x4356,
            "8F877AA1DBD4B86D083660F52CB7E3EC9803681DEF6B76AFCD6F494C98D59CFA");
        auto same=[](std::size_t first,std::size_t last,std::string_view digest){
            return modules::sha256(StartupShaders::View{reinterpret_cast<const StartupShaders::Byte*>(image+first),last-first})==digest;
        };
        if(!image || !same(0x7ed0,0x7f65,"003DE8B6CADDB52ED875BE608F3E846B0B4D10E5266B8A5953488F2682ED493A") ||
           !same(0x17340,0x17e90,"2260C82AA5E0A572E2625E3654D1E5C7A770ED979A8DBCA3C1D7DC9D9ABC7BFD") ||
           !same(0x47450,0x4807e,"64F8551B433048FB7D923557A5BC3FDF034C409D2FCFC94A6AE699633A730245") ||
           !same(0xcd53c,0xcd566,"8AEE708FF7E3A23186DEF655C9D9AD59F043676F33E171EF0304216F8AA3B86E") ||
           !same(0x155c0,0x15744,"AFF83C6585E8681D6266D693649E921F8253D8FA5F962D536CBCF84A11826E39") ||
           !same(0x9df80,0x9e13f,"E328EF83A5D0E2CCF0375EEBA3CF3F895B72987C43DFE6EAA71BD6B9E6F31664")) {
            SKSE::log::info("KID_INDEX skipped=absent_or_unsupported");
            return;
        }
        audit=settings().audit(Module::KidIndex);
        installed=SuiteMinHook::initialize()==MH_OK && bind(std::make_index_sequence<count>{});
        active=installed;
        SKSE::log::info("KID_INDEX installed={} audit={}",installed,audit);
    }
    void finish() {
        if(!installed) return;
        active=false;
        const auto status=SuiteMinHook::disableTargets(targets);
        std::lock_guard guard(mutex);
        SKSE::log::info("KID_GROUPS count={} byte_compatible={}",groups.size(),
            std::count_if(groups.begin(),groups.end(),[](const Group& g){return g.simple;}));
        groups.clear();
        SKSE::log::info("KID_DONE items={} candidates={} total={} accepted={} missed={} fallback={} disable={}",
            items.load(),candidates.load(),attempts.load(),accepted.load(),misses.load(),fallbacks.load(),int(status));
    }
}
