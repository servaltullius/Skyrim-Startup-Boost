#include "Group.h"
#include <cassert>
#include <iostream>
#include <string>
#include <set>
using namespace startup::census;
int main() {
    assert(describe(L"").identity==0);
    assert(describe(L"DATA/foo.esm").root==Root::data);
    assert(describe(L"g:/Stock/Data/").root==Root::data);
    assert(describe(L"Data/textures",true).root==Root::texture);
    assert(describe(L"Data/skse/plugins/a.b.toml").kind==Ext::toml);
    assert(describe(L"Data/meshes/가나다/Test.NIF").kind==Ext::nif);
    assert(describe(L"c:/game/Data",true,L"*.ESl").kind==Ext::plugin);
    assert(describe(L"DataX/Plugins").root==Root::other);
    assert(describe(L"MyData/meshes").root==Root::other);
    assert(describe(L"Data\\interface\\Menu.swf").root==Root::interfaceRoot);
    assert(describe(L"Data\\Music\\",true,L"*").kind==Ext::pattern);
    assert(describe(L"Data",true,L"*.esp").identity!=describe(L"Data",true,L"*.esl").identity);
    assert(describe(L"Data/",true,L"*").root==Root::data);
    std::set<U> s;
    for(int i=0;i<100000;++i) {
        auto text=L"C:\\Data\\Movies\\movie_"+std::to_wstring(i)+L".BSA";
        auto a=describe(text);
        assert(a.root==Root::unknown&&a.kind==Ext::archive);
        assert(a.identity==describe(text).identity&&s.insert(a.identity).second);
    }
    std::cout<<"OK "<<s.size()<<" distinct grouped signatures\n";
}
