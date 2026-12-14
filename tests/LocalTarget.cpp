#include "../startup/paths/LocalTarget.h"
#include <array>
#include <cassert>
#include <string>
#include <iostream>
#include <span>

namespace {
using namespace startup::paths;
void check(const std::string& path, std::wstring_view wanted) {
    std::array<wchar_t,1050> output;
    for(std::size_t size: {0u,4u,8u,10u,42u,260u,1024u}) {
        output.fill(0x7777);
        std::size_t written=0;
        const bool ok=target(path,output.data(),size,written);
        assert(ok==(!wanted.empty() && size>wanted.size()));
        if(ok){
            assert(written==wanted.size());
            assert(std::wstring_view(output.data(),written)==wanted);
            assert(output[written]==0);
        }
        for(std::size_t i=size;i<output.size();++i)assert(output[i]==0x7777);
    }
}
}
int main() {
    check(R"(C:\mods\테스트용\MESHES\新しい🎮\a.hkx)",LR"(\??\C:\mods\테스트용\MESHES\新しい🎮\a.hkx)");
    check(R"(r:\Ünicôde\a.ESL)",LR"(\??\r:\Ünicôde\a.ESL)");
    check(R"(r:\スペース а\b.txt)",LR"(\??\r:\スペース а\b.txt)");
    for(auto p:{R"(C:\mods\a.esp)",R"(\\server\한글\one)",R"(\\?\C:\경로\x)",R"(v:\한\~123)",
                R"(Z:\한\a. )",R"(A:\한\.\ab)",R"(B:\한\..\폴더)",R"(Q:\한\x:ads)",R"(Z:\가\\a)",
                R"(a:\아\bad?)",R"(a:\아\bad/)",R"(a:\아\bad\)",R"(a:\아\bad.)",R"(C:\폴더\a*b)"})
        check(p,L"");
    check("x:\\a"+std::string("\xF0\x80\x80\x80"),L"");
    check("x:\\a"+std::string("\xed\xa0\x80"),L"");
    check("G:\\내용"+std::string("\0invalid",8),L"");
    check("G:\\내용"+std::string(300,'x'),L"");
    assert(!safe(L"X:\\f\\a.b\\"));
    assert(safe(L"X:\\f\\a.b\\",true));
    assert(!safe(L"X:\\.\\"));
    assert(!safe(L"X:\\.."));
    assert(!safe(L"X:\\a\\..\\file"));
    assert(!safe(L"D:\\p.\\file"));
    assert(!safe(L"D:\\p \\file"));
    for(unsigned i=1;i<258;++i) {
        auto w=std::wstring(L"U:\\")+std::wstring(i,L'밤');
        std::string x="U:\\";
        for(unsigned j=0;j<i;++j)x+="밤";
        check(x,w.size()<MAX_PATH?std::wstring(L"\\??\\")+w:std::wstring());
    }
    std::cout<<"UTF-8 native target tests passed\n";
}
