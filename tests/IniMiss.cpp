#include "../startup/trace/IniMiss.h"
#include "../startup/trace/IniTraining.h"
#include <cassert>

int main()
{
    using namespace IniMiss;
    static_assert(eligible("DATA\\A test.ini"));
    static_assert(eligible("Data/Mod.INI"));
    static_assert(!eligible("Skyrim.ini"));
    static_assert(!eligible("Data/../bad.ini"));
    static_assert(!eligible("Data/Plugins/a.ini"));
    static_assert(!eligible("Data/x.ini:alt"));
    static_assert(!eligible("Data/anything.esp"));
    static_assert(!ascii(std::string_view("a\0b",3)));
    static_assert(!ascii("\xFE\xFF"));
    static_assert(absent("[general]\nx=1","bOne:General"));
    static_assert(!absent("[other]\nbone=1","bOne:General"));
    static_assert(!absent(";bone=1","bOne:General"));
    static_assert(!absent("","fUnknown"));
    static_assert(!absent("","bBad Name:General"));
    static_assert(!absent("","sPath:General"));
    static_assert(!absent("","uFoo:"));
    static_assert(trainingFile(R"(C:\games\skyrim.ini)"));
    static_assert(trainingFile(R"(G:\a\b\SkyrimCustom.INI)"));
    static_assert(!trainingFile(R"(X:\..\Skyrimcustom.ini)"));
    static_assert(!trainingFile("Data/Skyrim.ini"));
    static_assert(!trainingFile(R"(G:\a\SkyrimPrefs.ini)"));
    static_assert(!trainingFile(R"(G:\a\Skyrim.ini:stream)"));
    static_assert(simpleNames("\t;\xEB\xBB\xBF\n[General]\nmyKey=\xED\x95\x9C"));
    static_assert(!simpleNames("\xEF\xBB\xBF[general]\nKey=a"));
    static_assert(!simpleNames("a=Value\r\t\x80=key"));
    static_assert(!simpleNames("hex\xff=a"));
    static_assert(!simpleNames("[hdr=\xcc]\na=1"));
    static_assert(!simpleNames(" \t=\xee\nb=2"));
    static_assert(!simpleNames(std::string_view("a=x\0b=y",7)));
    static_assert(!simpleNames(";Hi\x1a\r\nx=2"));
    int x=0,y=0;
    Observation item;
    item.learn(&x,"iX:G",1,1,false,1);
    item.learn(&x,"iX:G",1,1,false,1);
    assert(!item.reuse(&x,"iX:G",1));
    item.learn(&x,"iX:G",1,1,false,2);
    assert(item.reuse(&x,"iX:G",1) && !item.answer);
    assert(!item.reuse(&y,"iX:G",1));
    assert(!item.reuse(&x,"iX:G",2));
    assert(!item.reuse(&x,"iY:G",1));
    item.learn(&x,"iX:G",1,1,true,3);
    assert(!item.reuse(&x,"iX:G",1) && item.blocked);
    Observation other;
    other.learn(&x,"bX:G",0,1,true,1);
    assert(other.blocked);
}

