#include "../startup/traversal/Prefix.h"
#include <cassert>
#include <random>
#include <iostream>

int main() {
    using namespace StartupRoots;
    std::string result;
    assert(prefix(R"(G:\ModS\아이콘\t\z.nif)",true,result)==Kind::broad && result=="g:\\mods\\");
    assert(prefix(R"(G:\MODS\F\메시.nif)",true,result)==Kind::exact && result=="g:\\mods\\f\\");
    assert(prefix(R"(\\?\Z:/Mod/Shader/Lang)",false,result)==Kind::exact && result=="z:\\mod\\shader\\lang\\");
    assert(prefix(R"(\??\D:\icons\长\file)",true,result)==Kind::broad && result=="d:\\icons\\");
    assert(prefix(R"(d:\LONGMO~1\x)",false,result)==Kind::broad && result=="d:\\");
    for (auto path:{"a","..",R"(\mods)",R"(z:\one\.\a)",R"(z:\한글\..\b)",R"(g:\names. \c)",
                    R"(D:folder)",R"(\\machine\share\mods)",R"(\\?\UNC\x\y)",R"(D:\stream:ads)"})
        assert(prefix(path,false,result)==Kind::invalid);
    std::vector<std::string> fixed={"d:\\mods\\a\\","c:\\w\\","d:\\mods\\b\\","d:\\mods\\","n:\\mods\\a\\"};
    compact(fixed);
    assert(fixed.size()==3);
    assert(intersects(fixed,"d:\\mods\\a\\data\\"));
    assert(intersects(fixed,"d:\\mods\\"));
    assert(intersects(fixed,"n:\\mods\\"));
    assert(!intersects(fixed,"n:\\mods\\b\\"));
    assert(!intersects(fixed,"n:\\mods-x\\"));
    assert(!intersects(fixed,"c:\\work\\"));
    assert(!intersects(fixed,"g:\\logs\\"));
    std::mt19937 gen(1117);
    auto generate=[&]() {
        std::string k="a:\\";
        k[0]=char('a'+gen()%8);
        for (int j=0,end=1+int(gen()%5);j<end;++j) {
            k.push_back(char('a'+gen()%8));
            k+="\\";
        }
        return k;
    };
    for (int i=0;i<100;++i) {
        std::vector<std::string> raw;
        for (int n=0;n<351;++n) raw.push_back(generate());
        auto keys=raw;
        compact(keys);
        for (int j=0;j<1000;++j) {
            auto k=generate();
            bool slow=std::any_of(raw.begin(),raw.end(),[&](auto& p){return p.starts_with(k)||k.starts_with(p);});
            assert(slow==intersects(keys,k));
        }
    }
    std::cout<<"100000 directory overlap comparisons and fixed Unicode/alias cases passed\n";
}
