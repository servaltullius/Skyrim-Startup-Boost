#include "KidIndexFixture.h"
#include "../startup/kid/KidTrial.h"
#include "../startup/kid/QueryCandidates.h"
#include <cstdio>
#include <stdexcept>
#include <thread>

#define CHECK(x) do { if (!(x)) throw std::runtime_error(#x); } while (false)

int main() {
    using namespace startup::suite;
    using namespace kidtrial;
    using namespace KidIndex;
    using F=RE::FormType;
    CHECK(checkKidIndex());
    auto lower=[](int c){ return c>='A' && c<='Z' ? c+32 : c; };
    std::string out;
    CHECK(sanitize(R"(///Data\\MesHES//Foo\\Bar.nif)",out,lower) && out==R"(foo\bar.nif)");
    CHECK(sanitize(R"(/Meshes/A/\B)",out,lower) && out==R"(a\\b)");
    CHECK(!sanitize(" meshes/a",out,lower) && !sanitize("meshes/meshes/b",out,lower));
    CHECK(!sanitize("a\nb",out,lower) && !sanitize("한글",out,lower));
    CHECK(!sanitize("I",out,[](int){ return 1; }));
    Validation validation;
    validation.compare(1,1);
    CHECK(!validation.failed);
    validation.compare(2,1);
    CHECK(validation.failed && validation.different==1);
    RE::TESForm item{F::Weapon,1}, enchant{F::Enchantment,2}, other{F::Enchantment,3};
    RE::BGSKeywordForm empty;
    RE::BGSKeyword kw{{F::Keyword,4},"New"};
    std::vector<Rule> rules(7);
    rules[0].filters.match={std::string("AV")};
    rules[1].filters.match={std::string("ARCHETYPE")};
    rules[2].filters.match={std::string("name")};
    rules[3].filters.match={&enchant};
    rules[4].filters.match={&other};
    rules[5].filters.match={&kw};
    rules[6].filters.match={std::string("a.nif")};
    auto special=[](const std::string& s){return s=="AV" || s=="ARCHETYPE";};
    // Both consumer slots must be preselected even if KID puts their
    // producer last. Preselection must not inject the keyword itself.
    for (bool reverse : {false,true}) {
        RE::BGSKeyword derived{{F::Keyword,5},"DerivedToken"};
        std::vector<Rule> chain(4);
        chain[0].filters.any={"Token"};
        chain[1].filters.any={"Token"};
        chain[2].filters.match={std::string("ItemID")};
        chain[2].keyword=&derived;
        chain[3].filters.match={&derived};
        if (reverse) std::swap(chain[0],chain[2]);
        const Index anticipate(chain,F::Weapon,true,special);
        auto selected=anticipate.start(&item,"ItemID","","",&empty,false);
        CHECK(selected.contains(0) && selected.contains(1) && selected.contains(2));
        CHECK(!selected.contains(3));
        CHECK(!anticipate.start(&item,"Other","","",&empty,false).contains(1));
        auto& producer=chain[reverse ? 0 : 2];
        producer.filters.match={&item};
        CHECK(Index(chain,F::Weapon,true,special).start(&item,"","","",&empty,false).contains(1));
        producer.filters.exclude={&other};
        CHECK(!Index(chain,F::Weapon,true,special).start(&item,"","","",&empty,false).contains(1));
    }
    const Index index(rules,F::Weapon,true,special);
    CHECK(Index(rules,F::Weapon,false,special).start(&item,"","","",&empty,false).contains(2));
    auto run=[&]{
        const Row rows[]={{"firstabc",nullptr},{"abc", &kw},{"abcX",&item}};
        Search search;
        std::uint64_t probes{};
        CHECK(search.select(rows,rows+3,"abc",probes)==rows);
        CHECK(search.select(rows,rows+3,"abcX",probes)==rows+2);
        CHECK(search.select(rows,rows+3,"ABC",probes)==rows+3);
        CHECK(search.select(rows,rows+3,"X",probes)==rows);
        auto mask=index.start(&item,"","","a.nif",&empty,false,&enchant);
        CHECK(mask.contains(0) && mask.contains(1) && !mask.contains(2) && mask.contains(3));
        CHECK(!mask.contains(4) && !mask.contains(5) && mask.contains(6));
        index.keyword(&kw,mask);
        CHECK(mask.contains(5));
        auto all=index.start(&item,"NAME","","",&empty,true);
        CHECK(all.contains(2) && all.contains(5) && !all.contains(6));
    };
    std::jthread t(run);
    run();
    t.join();
    std::puts("PASS KidTrial path/substring, locale, native fallback, AV/archetype, linked forms and parallel readers");
}
