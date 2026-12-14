#pragma once
#include "StartupPatterns.h"
#include <clocale>
#include <cstring>

namespace Startup
{
    using Ids = std::vector<std::size_t>;
    inline std::string folded(std::string_view s)
    {
        std::string key(s);
        for (char& c : key) c = static_cast<char>(fold(static_cast<unsigned char>(c)));
        return key;
    }

    class Index
    {
        Candidates base, indirect;
        Patterns patterns;
        Map<RE::TESForm*, Ids> forms;
        Map<std::uint32_t, Ids> files;
        Map<std::string, Ids> names;
        std::size_t budget = 16384;
        bool simpleCase = false;
        RE::FormType type;

        bool index(const FormOrString& f, std::size_t id)
        {
            if (const auto file = std::get_if<const RE::TESFile*>(&f)) {
                files[(*file)->GetPartialIndex()].push_back(id);
                return true;
            }
            if (const auto s = std::get_if<std::string>(&f)) {
                if (!simpleCase || AV::map.contains(*s) || ARCHETYPE::map.contains(*s) ||
                    s->contains(".nif") || s->contains('\0')) return false;
                names[folded(*s)].push_back(id);
                return true;
            }
            auto form = std::get<RE::TESForm*>(f);
            if (!form) return false;
            const auto kind = form->GetFormType();
            if (kind == RE::FormType::Keyword) {
                indirect.mark(id);
            } else if (kind != type || kind == RE::FormType::Location ||
                       kind == RE::FormType::Enchantment) {
                // Race skin, spell taught by a book, form lists etc. have
                // relationships beyond equality. Leave them to KID.
                return false;
            }
            forms[form].push_back(id);
            return true;
        }
        void add(const ProcessedFilters& filters, std::size_t id)
        {
            if (simpleCase && !filters.ANY.empty()) {
                auto left = budget;
                for (auto& s : filters.ANY) {
                    if (s.size() > left || s.empty() || s.contains('\0')) {
                        base.mark(id);
                        return;
                    }
                    left -= s.size();
                }
                budget = left;
                for (auto& s : filters.ANY) patterns.add(s, id);
                return;
            }
            // One mandatory test is sufficient for ALL. For an OR condition
            // every alternative must be indexed, otherwise keep the rule live.
            for (auto& f : filters.ALL) if (index(f, id)) return;
            if (!filters.MATCH.empty()) {
                for (auto& f : filters.MATCH) {
                    if (!index(f, id)) {
                        base.mark(id);
                        break;
                    }
                }
                return;
            }
            base.mark(id);
        }
        template<class M, class K>
        static void include(const M& m, const K& key, Candidates& mask)
        {
            if (auto found = m.find(key); found != m.end())
                for (auto i : found->second) mask.mark(i);
        }
    public:
        Index(const KeywordDataVec& rules, RE::FormType kind) :
            base(rules.size()), indirect(rules.size()), type(kind)
        {
            const char* locale = std::setlocale(LC_CTYPE, nullptr);
            simpleCase = locale && std::strcmp(locale, "C") == 0;
            for (std::size_t i = 0; i < rules.size(); ++i)
                add(rules[i].filters.processedFilters, i);
            patterns.build();
        }
        void keyword(RE::BGSKeyword* kw, Candidates& mask) const
        {
            if (kw) {
                include(forms, static_cast<RE::TESForm*>(kw), mask);
                patterns.scan(kw->formEditorID.c_str(), mask);
            }
        }
        Candidates start(const Item::Data& data) const
        {
            const auto form = data.item;
            auto mask = base;
            const auto id = form->GetFormID();
            include(files, id >> 24, mask);
            if (id >> 24 == 0xFE) include(files, id >> 12, mask);
            include(forms, form, mask);
            if (!names.empty()) {
                include(names, folded(data.edid), mask);
                include(names, folded(data.name), mask);
            }
            patterns.scan(data.edid, mask);
            patterns.scan(data.name, mask);
            patterns.scan(data.model, mask);
            for (auto kw : data.keywords) keyword(kw, mask);

            // KID also checks the costliest effect of an associated magic item.
            // Keep every keyword-dependent rule in play if that channel exists.
            auto armor = form->As<RE::TESObjectARMO>();
            auto weapon = form->As<RE::TESObjectWEAP>();
            if (form->As<RE::MagicItem>() || form->As<RE::TESObjectBOOK>() ||
                (armor && armor->formEnchanting) || (weapon && weapon->formEnchanting))
                mask.merge(indirect);
            return mask;
        }
    };

    inline bool audit = false;

    template<class T>
    void run(Keyword::Distributable<T>& group)
    {
        if (!group) return;
        const auto begin = std::chrono::steady_clock::now();
        auto& rules = group.GetKeywords();
        auto& items = RE::TESDataHandler::GetSingleton()->GetFormArray<T>();
        Index idx(rules, T::FORMTYPE);
        std::uint64_t tested = 0, total = 0, mismatches = 0, records = 0;
        Ids matched, reference;
        std::vector<RE::BGSKeyword*> added;
        for (auto* form : items) {
            if (!form) continue;
            Item::Data data(form);
            matched.clear();
            added.clear();
            ++records;
            total += rules.size();
            if (audit) {
                // Same snapshot, no writes to forms or counts in either pass.
                auto original = data;
                reference.clear();
                for (std::size_t i = 0; i < rules.size(); ++i)
                    if (original.PassedFilters(rules[i].keyword, rules[i].filters))
                        reference.push_back(i);
            }
            auto candidates = idx.start(data);
            candidates.ordered([&](std::size_t i) {
                auto& rule = rules[i];
                ++tested;
                if (data.PassedFilters(rule.keyword, rule.filters)) {
                    matched.push_back(i);
                    idx.keyword(rule.keyword, candidates);
                }
            });
            if (audit && reference != matched) {
                if (++mismatches <= 5)
                    logger::error("Startup mismatch {} {:08X}", group.GetTypeString(), form->GetFormID());
                matched = reference;
            }
            for (auto i : matched) {
                ++rules[i].count;
                added.push_back(rules[i].keyword);
            }
            if (!added.empty()) form->AddKeywords(added);
        }
        auto ms = std::chrono::duration_cast<std::chrono::milliseconds>(
            std::chrono::steady_clock::now() - begin).count();
        logger::info("Startup {} records={} candidates={}/{} ms={} audit={} mismatches={}",
            group.GetTypeString(), records, tested, total, ms, audit, mismatches);
    }
}
