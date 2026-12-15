#pragma once

// Standalone harness: no game or SKSE headers, just the read-only view used
// by the candidate generator. Integration tests must still check the real ABI.
#include <cstdint>
#include <span>
#include <string>
#include <vector>
namespace RE {
    enum class FormType { Armor, Weapon, Ammo, Scroll, Book, KeyMaster, SoulGem, Flora,
                          Activator, Furniture, Race, TalkingActivator, Location, Keyword,
                          Spell, MagicEffect, Misc, AlchemyItem, Ingredient, Enchantment, Projectile };
    struct TESForm {
        FormType type;
        std::uint32_t id;
        FormType GetFormType() const { return type; }
        std::uint32_t GetFormID() const { return id; }
    };
    struct TESFile {
        std::uint32_t partial;
        std::uint32_t GetPartialIndex() const { return partial; }
    };
    struct BGSKeyword : TESForm { std::string formEditorID; };
    struct BGSKeywordForm {
        std::vector<BGSKeyword*> keywords;
        std::span<BGSKeyword*> GetKeywords() { return keywords; }
    };
}

#include "../startup/kid/RuntimeIndex.h"

inline bool checkKidIndex() {
    using namespace startup::suite::KidIndex;
    if (!Index::compatible([](int c){return c>='a' && c<='z' ? c-32 : c;})) return false;
    if (Index::compatible([](int c){return c==255 ? 0 : int(Startup::fold(static_cast<unsigned char>(c)));}))
        return false;
    using F=RE::FormType;
    RE::TESForm a{F::Armor,0xfe009ace}, b{F::Armor,0x2000c80};
    RE::TESFile master{2},light{0xfe009},otherFile{0xfe008};
    RE::BGSKeyword k{{F::Keyword,0x1},"Required"},next{{F::Keyword,0x2},"NewKey"};
    RE::BGSKeywordForm list{{&k}};
    std::vector<Rule> rules(15);
    rules[0].filters.all={&a};
    rules[1].filters.match={&master,&otherFile};
    rules[2].filters.match={&light};
    rules[3].filters.any={"arm","frost"};
    rules[4].filters.match={&b,std::string("named")};
    rules[5].filters.any={"required"};
    rules[6].filters.match={&k};
    rules[7].filters.any={"newkey"};
    rules[8].filters.any={"absent"};
    rules[9].filters.match={std::string("model.nif")};
    rules[10].filters.exclude={&a};
    rules[11].filters.any={""};
    rules[12].filters.match={&b,&k};
    rules[13].filters.any={std::string(17000,'x')};
    rules[14].filters.any={std::string("a\0b",3)};
    Index index(rules,F::Armor,true);
    auto mask=index.start(&a,"armor","Named","",&list);
    for(std::size_t i=0;i<rules.size();++i)
        if(mask.contains(i)!=(i!=1 && i!=7 && i!=8)) return false;
    index.keyword(&next,mask);
    if(!mask.contains(7)) return false;
    RE::BGSKeywordForm empty;
    for(auto kind:{F::Spell,F::MagicEffect,F::Misc,F::AlchemyItem,F::Ingredient,F::Location,F::Enchantment}) {
        RE::TESForm first{kind,1}, secondForm{kind,2};
        Rule one{};
        one.filters.match={&first};
        Index same({&one,1},kind,true);
        if (!same.start(&first,"","","",&empty,false).contains(0)) return false;
        if (same.start(&secondForm,"","","",&empty,false).contains(0) !=
            (kind==F::Location || kind==F::Enchantment)) return false;
        // A book, plant or spell can match a different kind by association.
        for(auto other:{F::Book,F::Flora,F::Spell}) {
            if (other!=kind && !Index({&one,1},other,true).start(&b,"","","",&empty,false).contains(0))
                return false;
        }
    }
    auto direct=index.start(&a,"","","",&empty,false);
    if (direct.contains(6) || direct.contains(12)) return false;
    index.keyword(&k,direct);
    if (!direct.contains(6) || !direct.contains(12)) return false;
    if (!index.start(&a,"","","",&empty,true).contains(6)) return false;
    auto second=index.start(&b,"","none","",&list);
    if (second.contains(0) || !second.contains(1) || second.contains(2) ||
        second.contains(3) || !second.contains(4) || second.contains(7)) return false;
    auto uncertain=Index(rules,F::Armor,false).start(&a,"","none","",&list);
    if (!uncertain.contains(4) || !uncertain.contains(8)) return false;
    auto weapon=Index(rules,F::Weapon,true).start(&b,"","none","",&list);
    return weapon.contains(4) && weapon.contains(6);
}
