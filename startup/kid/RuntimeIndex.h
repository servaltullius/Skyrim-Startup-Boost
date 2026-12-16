#pragma once
#include "StartupPatterns.h"
#include <span>
#include <unordered_map>
#include <variant>
#include <string>

namespace startup::suite::KidIndex {
    using Keyword = RE::BGSKeyword;
    using Filter = std::variant<RE::TESForm*, const RE::TESFile*, std::string>;
    // Read-only prefix of Filter::Data in the supported MSVC x64 build.
    // KID owns all strings, vectors, traits and the per-item keyword set.
    struct Filters {
        std::vector<Filter> all, exclude, match;
        std::vector<std::string> any;
    };
    struct Rule {
        std::uint32_t count;
        std::uint32_t padding;
        Keyword* keyword;
        Filters filters;
        std::byte opaque[24];
    };
    static_assert(sizeof(Filter)==40 && sizeof(Filters)==96 && sizeof(Rule)==136);
    static_assert(offsetof(Rule,filters)==16 && sizeof(std::string)==32);
    using Mask = Startup::Candidates;
    using Ids = std::vector<std::size_t>;

#ifdef STARTUP_KID_TRIAL
    using Special = bool(*)(const std::string&);
#endif
    class Index {
        Mask base, indirect;
        Startup::Patterns patterns;
        std::unordered_map<const RE::TESForm*,Ids> exact;
        std::unordered_map<std::uint32_t,Ids> plugins;
        std::unordered_map<std::string,Ids> names;
        std::size_t remaining=16384;
        RE::FormType type;
        bool simple;
#ifdef STARTUP_KID_TRIAL
        Special special{};
        // A direct form/editor-ID producer may run after a substring consumer.
        // Preselect only the consumer. The native predicate still sees the
        // original keywords and runs exactly once in KID order.
        std::vector<Keyword*> directOutputs;
        template<class M,class K>
        void anticipate(const M& map,K key,Mask& result) const {
            if (auto it=map.find(key);it!=map.end())
                for(auto i:it->second) if (auto kw=directOutputs[i])
                    patterns.scan(kw->formEditorID.c_str(),result);
        }
        std::unordered_map<std::string,Ids> models;
#endif

        static std::string folded(std::string_view value) {
            std::string out(value);
            for (auto& c:out) c=static_cast<char>(Startup::fold(static_cast<unsigned char>(c)));
            return out;
        }
        bool key(const Filter& filter, std::size_t i) {
#ifdef STARTUP_KID_TRIAL
            if (special && simple) {
                if (auto s=std::get_if<std::string>(&filter); s && !s->contains('\0')) {
                    // AV and archetype tokens may also match the name. Never
                    // discard one based on name or editor ID alone.
                    if (special(*s)) return false;
                    names[folded(*s)].push_back(i);
                    if (s->contains(".nif")) models[*s].push_back(i);
                    return true;
                }
            }
#endif
            // Keep actor-value and archetype checks on the native path.
            if (auto s=std::get_if<std::string>(&filter); s && simple &&
                (type==RE::FormType::Armor || type==RE::FormType::Ammo ||
                 type==RE::FormType::Misc || type==RE::FormType::Activator ||
                 type==RE::FormType::Furniture || type==RE::FormType::Flora) &&
                !s->contains(".nif") && !s->contains('\0')) {
                names[folded(*s)].push_back(i);
                return true;
            }
            if (auto file=std::get_if<const RE::TESFile*>(&filter); file && *file) {
                plugins[(*file)->GetPartialIndex()].push_back(i);
                return true;
            }
            auto form=std::get_if<RE::TESForm*>(&filter);
            if (!form || !*form) return false;
            if ((*form)->GetFormType()==RE::FormType::Keyword) {
                indirect.mark(i);
                exact[*form].push_back(i);
                return true;
            }
#ifdef STARTUP_KID_TRIAL
            if (special) {
                using F=RE::FormType;
                const auto kind=(*form)->GetFormType();
                if ((kind==F::Enchantment && (type==F::Weapon || type==F::Armor)) ||
                    (kind==F::Projectile && (type==F::Ammo || type==F::MagicEffect)) ||
                    (kind==F::Armor && type==F::Race) || (kind==F::Spell && type==F::Book)) {
                    exact[*form].push_back(i);
                    return true;
                }
            }
#endif
            if ((*form)->GetFormType()!=type) return false;
            // A same-type match can involve inheritance or other relationships.
            // Only use equality where KID has an explicit identity comparison.
            using F=RE::FormType;
            switch(type) {
            case F::Weapon: case F::Armor: case F::Ammo: case F::Scroll:
            case F::Book: case F::KeyMaster: case F::SoulGem: case F::Flora:
            case F::Activator: case F::Furniture: case F::Race: case F::TalkingActivator:
            // Effect membership, taught spells and produce are cross-type
            // relationships, handled by the kind check above.
            case F::MagicEffect: case F::Spell: case F::Misc:
            case F::AlchemyItem: case F::Ingredient:
                exact[*form].push_back(i);
                return true;
            default: return false;
            }
        }
        void rule(const Filters& filters,std::size_t i) {
            if (simple && !filters.any.empty()) {
                auto left=remaining;
                for (auto& s:filters.any) {
                    if (s.empty() || s.size()>left || s.contains('\0')) {
                        base.mark(i);
                        return;
                    }
                    left-=s.size();
                }
                for (auto& s:filters.any) patterns.add(s,i);
                remaining=left;
                return;
            }
            for (auto& f:filters.all) if (key(f,i)) return;
            if (!filters.match.empty()) {
                for (auto& f:filters.match) if (!key(f,i)) {
                    base.mark(i);
                    return;
                }
                return;
            }
            base.mark(i);
        }
        template<class M,class K>
        static void include(const M& map,K k,Mask& result) {
            if (auto it=map.find(k);it!=map.end())
                for(auto i:it->second) result.mark(i);
        }
    public:
        template<class Upper>
        static bool compatible(Upper upper) {
            for (int c=0;c<=255;++c)
                if (upper(c)!=Startup::fold(static_cast<unsigned char>(c))) return false;
            return true;
        }
        Index(std::span<const Rule> rules,RE::FormType kind,bool ascii
#ifdef STARTUP_KID_TRIAL
              ,Special check=nullptr
#endif
              ) :
            base(rules.size()),indirect(rules.size()),type(kind),simple(ascii) {
#ifdef STARTUP_KID_TRIAL
            special=check;
            if (special) {
                directOutputs.resize(rules.size());
                for (std::size_t i=0;i<rules.size();++i) {
                    const auto& f=rules[i].filters;
                    if (!f.any.empty() || !f.exclude.empty() || f.match.size()+f.all.size()!=1) continue;
                    directOutputs[i]=rules[i].keyword;
                }
            }
#endif
            for(std::size_t i=0;i<rules.size();++i) rule(rules[i].filters,i);
            patterns.build();
        }
        void keyword(Keyword* kw,Mask& result) const {
            if (kw) {
                include(exact,static_cast<RE::TESForm*>(kw),result);
                patterns.scan(kw->formEditorID.c_str(),result);
            }
        }
        Mask start(RE::TESForm* form,const std::string& edid,const std::string& name,
                   const std::string& model,RE::BGSKeywordForm* keywords,bool mayInherit=true
#ifdef STARTUP_KID_TRIAL
                   ,const RE::TESForm* linked=nullptr
#endif
                   ) const {
            auto result=base;
            auto id=form->GetFormID();
            include(plugins,id>>24,result);
            if ((id>>24)==0xfe) include(plugins,id>>12,result);
            include(exact,form,result);
#ifdef STARTUP_KID_TRIAL
            if (special) {
                if (!models.empty()) include(models,model,result);
                if (linked) include(exact,linked,result);
            }
#endif
#ifdef STARTUP_KID_TRIAL
            if (special) anticipate(exact,form,result);
#endif
            if (!names.empty()) {
                const auto editor=folded(edid);
                include(names,editor,result);
#ifdef STARTUP_KID_TRIAL
                if (special) anticipate(names,editor,result);
#endif
                include(names,folded(name),result);
            }
            patterns.scan(edid,result);
            patterns.scan(name,result);
            patterns.scan(model,result);
            for(auto kw:keywords->GetKeywords()) keyword(kw,result);
            if (mayInherit) result.merge(indirect);
            return result;
        }
    };
}
