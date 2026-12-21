#include "PCH.h"
#include "../suite/SuiteModules.h"
#include "../suite/SuiteMinHook.h"
#include "KidLayout.h"
#include "RuntimeIndex.h"
#include <intrin.h>
#ifdef STARTUP_RUNTIME_170104
#include "PluginFilterRuntime.h"
#endif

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
        // Only the exhaustive native-predicate audit collects per-rule data.
        struct Evidence {
            std::string label;
            std::uint32_t initial{}, tested{}, finalMask{}, passed{};
            std::uint64_t acceptedIds{}, testedIds{};
        };
        std::unordered_map<const Rule*,std::vector<Evidence>> evidence;
        std::mutex evidenceMutex;
        struct Group {
            const Rule* first;
            std::size_t size;
            RE::FormType kind;
            bool simple;
            std::shared_ptr<const Index> index;
        };
        std::mutex mutex;
        std::vector<Group> groups;
#ifdef STARTUP_KID_TRIAL
        using Clock=std::chrono::steady_clock;
        bool trial{};
        std::atomic_uint64_t fastHits{}, lookupNs{}, controlNs{}, lockNs{}, buildNs{};
        std::vector<Group> extended;
        struct Counts {
            std::atomic_uint64_t forms{}, before{}, after{};
        };
        std::array<Counts,256> byKind{};

        // HasStringFilter calls two dense-map find routines returning an
        // iterator in caller storage. Compare with the very same end slots.
        bool special(const std::string& value) {
            auto contains=[&](std::size_t rva,std::size_t end) {
                using Find=const void**(*)(void*,const void**,const std::string*);
                const void* it{};
                reinterpret_cast<Find>(image+rva)(nullptr,&it,&value);
                return it!=*reinterpret_cast<const void* const*>(image+end);
            };
            return contains(0x52640,kid34::layout().firstEnd) || contains(0x52830,kid34::layout().secondEnd);
        }

        auto nanos(Clock::time_point from) {
            return std::chrono::duration_cast<std::chrono::nanoseconds>(Clock::now()-from).count();
        }
        std::shared_ptr<const Index> quick(std::span<const Rule> rules,RE::FormType kind) {
            thread_local const bool ascii=Index::compatible(reinterpret_cast<int(*)(int)>(image+kid34::layout().lower.offset));
            // Groups own immutable indices until finish. A weak TLS entry
            // cannot keep game pointers alive after this startup window.
            struct Last {
                const Rule* first{};
                std::size_t size{};
                RE::FormType kind{};
                std::weak_ptr<const Index> index;
            };
            thread_local Last last;
            if (last.first==rules.data() && last.size==rules.size() && last.kind==kind) {
                if (auto index=last.index.lock()) {
                    if (audit) ++fastHits;
                    return index;
                }
            }
            std::lock_guard guard(mutex);
            if (!active.load()) return {};
            for (const auto& group:extended)
                if (group.first==rules.data() && group.size==rules.size() &&
                    group.kind==kind && group.simple==ascii) {
                    last={rules.data(),rules.size(),kind,group.index};
                    return group.index;
                }
            auto index=std::make_shared<Index>(rules,kind,ascii,special);
            extended.push_back({rules.data(),rules.size(),kind,ascii,index});
            last={rules.data(),rules.size(),kind,index};
            return index;
        }
#endif
        std::shared_ptr<const Index> lookup(std::span<const Rule> rules,RE::FormType type) {
            // KID links its own CRT. The suite's LC_CTYPE cannot describe
            // KID's byte comparisons. Test its actual mapping per worker.
            thread_local const bool ascii=Index::compatible(
                reinterpret_cast<int(*)(int)>(image+kid34::layout().lower.offset));
#ifdef STARTUP_KID_TRIAL
            const auto before=trial ? Clock::now() : Clock::time_point{};
#endif
            std::lock_guard guard(mutex);
#ifdef STARTUP_KID_TRIAL
            if (trial) lockNs+=nanos(before);
#endif
            if (!active.load()) return {};
            for (auto& group:groups)
                if (group.first==rules.data() && group.size==rules.size() &&
                    group.kind==type && group.simple==ascii) return group.index;
#ifdef STARTUP_KID_TRIAL
            const auto begin=trial ? Clock::now() : Clock::time_point{};
#endif
            auto index=std::make_shared<Index>(rules,type,ascii);
#ifdef STARTUP_KID_TRIAL
            if (trial) buildNs+=nanos(begin);
#endif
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
#ifdef STARTUP_KID_TRIAL
            std::shared_ptr<const Index> index, control;
            const auto kind=form->GetFormType();
            if (trial && audit) {
                const auto before=Clock::now();
                control=lookup(rules,kind);
                controlNs+=nanos(before);
                const auto start=Clock::now();
                index=quick(rules,kind);
                lookupNs+=nanos(start);
                if (!control) return false;
            } else index=trial ? quick(rules,kind) : lookup(rules,kind);
#else
            auto index=lookup(rules,form->GetFormType());
#endif
            if (!index) return false;
            Item item(form);
            // Effects on magic items, taught spells and enchantments can
            // satisfy keyword filters without a keyword on the base form.
            const auto armor=form->As<RE::TESObjectARMO>();
            const auto weapon=form->As<RE::TESObjectWEAP>();
            const bool inherit=form->As<RE::MagicItem>() || form->As<RE::TESObjectBOOK>() ||
                (armor && armor->formEnchanting) || (weapon && weapon->formEnchanting);
#ifdef STARTUP_KID_TRIAL
            const RE::TESForm* linked{};
            if (trial) {
                using F=RE::FormType;
                switch (kind) {
                case F::Weapon: linked=weapon->formEnchanting; break;
                case F::Armor: linked=armor->formEnchanting; break;
                case F::Ammo: linked=form->As<RE::TESAmmo>()->data.projectile; break;
                case F::MagicEffect: linked=form->As<RE::EffectSetting>()->data.projectileBase; break;
                case F::Race: linked=form->As<RE::TESRace>()->skin; break;
                case F::Book: linked=form->As<RE::TESObjectBOOK>()->GetSpell(); break;
                default: break;
                }
            }
            auto mask=index->start(form,item.text(0),item.text(1),item.text(2),keywords,inherit,linked);
#else
            auto mask=index->start(form,item.text(0),item.text(1),item.text(2),keywords,inherit);
#endif
#ifdef STARTUP_KID_TRIAL
            std::optional<Mask> previous;
            std::size_t baseline{};
            if (control) previous=control->start(form,item.text(0),item.text(1),item.text(2),keywords,inherit);
#endif
            std::vector<Keyword*> added;
            Ids matched;
            std::size_t tested{};
            std::optional<Mask> initial;
            std::optional<Mask> visited;
            if (audit) {
                initial=mask;
                visited.emplace(rules.size());
            }
            auto visit=[&](std::size_t i) {
                const bool selected=mask.contains(i);
                tested+=selected;
                if (visited && selected) visited->mark(i);
#ifdef STARTUP_KID_TRIAL
                if (previous) baseline+=previous->contains(i);
#endif
                auto& rule=rules[i];
                if (!item.passes(rule)) return;
                if (!selected) ++misses;
                matched.push_back(i);
                added.push_back(rule.keyword);
                index->keyword(rule.keyword,mask);
#ifdef STARTUP_KID_TRIAL
                if (previous) control->keyword(rule.keyword,*previous);
#endif
            };
            // Audit runs the native predicate exactly once for every rule.
            // Its result wins even if the candidate mask would have skipped it.
            if (audit) for(std::size_t i=0;i<rules.size();++i) visit(i);
            else mask.ordered(visit);
            if (audit) {
                const std::lock_guard guard(evidenceMutex);
                auto [it,inserted]=evidence.try_emplace(rules.data(),rules.size());
                auto& rows=it->second;
                if (inserted) for (std::size_t i=0;i<rules.size();++i) {
                    if (auto kw=rules[i].keyword) rows[i].label=kw->formEditorID.c_str();
                }
                auto id=std::uint64_t(form->GetFormID())+1;
                id=(id^(id>>30))*0xbf58476d1ce4e5b9ULL;
                id=(id^(id>>27))*0x94d049bb133111ebULL;
                id^=id>>31;
                mask.ordered([&](std::size_t i) {
                    auto& row=rows[i];
                    ++row.finalMask;
                    row.initial+=initial->contains(i);
                    if (visited->contains(i)) { ++row.tested; row.testedIds+=id; }
                });
                for (auto i:matched) { ++rows[i].passed; rows[i].acceptedIds+=id; }
            }
            if (!added.empty()) {
                reinterpret_cast<bool(*)(RE::BGSKeywordForm*,const std::vector<Keyword*>&)>(
                    image+kid34::layout().addKeywords.offset)(keywords,added);
                for (auto i:matched) ++rules[i].count;
            }
#ifdef STARTUP_KID_TRIAL
            if (previous) {
                auto& row=byKind[static_cast<unsigned>(kind)];
                ++row.forms;
                row.before+=baseline;
                row.after+=tested;
            }
#endif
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
#ifdef STARTUP_RUNTIME_170104
    void probeText() {
        if (!GetModuleHandleW(L"po3_KeywordItemDistributor.dll")) return;
        const auto& build=kid34::layout();
        if (!build.confirm(build.distribute)) text::start(Module::KidIndex);
    }
#endif
    void start() {
        using namespace startup::modules;
        const auto& build = kid34::layout();
        image = build.confirm(build.distribute);
        if (!image || !build.magic.matches(image) || !build.workers.matches(image) ||
            !build.item.matches(image) || !build.lower.matches(image) ||
            !build.destroy.matches(image) || !build.addKeywords.matches(image)) {
#ifdef STARTUP_RUNTIME_170104
            if (KidFilter::start(settings().audit(Module::KidIndex) ||
                settings().audit(Module::KidQueries))) return;
            text::start(Module::KidIndex);
#endif
            SKSE::log::info("KID_INDEX skipped=absent_or_unsupported");
            return;
        }
        audit=settings().audit(Module::KidIndex);
#ifdef STARTUP_KID_TRIAL
        if (settings().allows(Module::KidQueries)) {
            trial = build.filter.matches(image) && build.special.matches(image) && build.search.matches(image);
            audit=audit || settings().audit(Module::KidQueries);
            SKSE::log::info("KID_TRIAL active={} audit={}",int(trial),int(audit));
        }
#endif
        installed=SuiteMinHook::initialize()==MH_OK && bind(std::make_index_sequence<count>{});
        active=installed;
        SKSE::log::info("KID_INDEX installed={} audit={}",installed,audit);
    }
    void finish() {
#ifdef STARTUP_RUNTIME_170104
        KidFilter::finish();
#endif
        if(!installed) return;
        active=false;
        const auto status=SuiteMinHook::disableTargets(targets);
        std::lock_guard guard(mutex);
#ifdef STARTUP_KID_TRIAL
        if (trial) {
            if (audit) {
                SKSE::log::info("KID_LOCK control_ns={} lock_ns={} build_ns={} quick_ns={} hits={}",
                    controlNs.load(),lockNs.load(),buildNs.load(),lookupNs.load(),fastHits.load());
                for (unsigned k=0;k<byKind.size();++k) {
                    auto& row=byKind[k];
                    if (row.forms.load()) SKSE::log::info("KID_KIND kind={} forms={} before={} after={}",
                        k,row.forms.load(),row.before.load(),row.after.load());
                }
            }
            groups.swap(extended);
            extended.clear();
        }
#endif
        SKSE::log::info("KID_GROUPS count={} byte_compatible={}",groups.size(),
            std::count_if(groups.begin(),groups.end(),[](const Group& g){return g.simple;}));
        if (audit) {
            const std::lock_guard rowsGuard(evidenceMutex);
            for (const auto& group:groups) {
                const auto found=evidence.find(group.first);
                if (found==evidence.end()) continue;
                for (std::size_t i=0;i<found->second.size();++i) {
                    const auto& e=found->second[i];
                    SKSE::log::info("KID_RULE kind={} at={} initial={} tested={} final={} passed={} selectedIds={} acceptedIds={} keyword={}",
                        static_cast<unsigned>(group.kind),i,e.initial,e.tested,e.finalMask,e.passed,
                        e.testedIds,e.acceptedIds,e.label);
                }
            }
            evidence.clear();
        }
        groups.clear();
        SKSE::log::info("KID_DONE items={} candidates={} total={} accepted={} missed={} fallback={} disable={}",
            items.load(),candidates.load(),attempts.load(),accepted.load(),misses.load(),fallbacks.load(),int(status));
    }
}
