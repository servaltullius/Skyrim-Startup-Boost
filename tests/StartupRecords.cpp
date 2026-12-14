#include "CellIndex.h"
#include <cstdio>
#include <stdexcept>
using namespace startup::records;
using Buf = std::vector<unsigned char>;
void check(bool b) { if (!b) throw std::runtime_error("Record reader check failed"); }
void put(Buf& v, U32 val, int count = 4) {
    for (int i = 0; i < count; ++i) { v.push_back(static_cast<unsigned char>(val)); val >>= 8; }
}
void add(Buf& a, const Buf& b) { a.insert(a.end(), b.begin(), b.end()); }
Buf field(U32 id, const Buf& data) {
    Buf v;
    put(v,id);
    put(v,static_cast<U32>(data.size()),2);
    add(v,data);
    return v;
}
Buf rec(U32 type, const Buf& data, U32 flags = 0, U32 id = 0x1031234) {
    Buf v;
    put(v,type);
    put(v,static_cast<U32>(data.size()) + (type == tag("GRUP") ? 24 : 0));
    put(v,flags);
    put(v,id);
    put(v,0);
    put(v,44);
    add(v,data);
    return v;
}
Buf group(const Buf& bytes) { return rec(tag("GRUP"),bytes,tag("CELL"),0); }
Buf plugin(const Buf& bytes) {
    auto raw = rec(tag("TES4"),field(tag("HEDR"),Buf(12)),1,0);
    add(raw,group(bytes));
    return raw;
}
int main() {
    CellIndex t;
    Buf packed{11,0,0,0,120,156,115,117,241,116,97,101,8,73,45,46,97,0,0,15,247,2,188};
    auto name = field(tag("EDID"),{'T','e','s','t',0});
    auto cell = rec(tag("CELL"),name);
    auto data = rec(tag("CELL"),field(tag("DATA"),{1,0}));
    auto empty = rec(tag("CELL"),field(tag("EDID"),{0}),0x20,0x203);
    auto zip = rec(tag("CELL"),packed,0x40000,0x204);
    auto contents = cell;
    add(contents, group(rec(tag("REFR"),{10,2,1,5,4,3},0x40000))); // not inflated
    add(contents, group(group(zip)));
    add(contents, data);
    add(contents, empty);
    auto full = plugin(contents);
    check(t.read(full) && t.stats.expanded == 1 && t.stats.objects == 5 && t.stats.groups == 4);
    check(t.list == std::vector<Cell>{{0x1031234,true,"Test"},{0x204,true,"Test"},{0x1031234,false,""},{0x203,true,""}});
    unsigned shortInputs{};
    for (std::size_t i = 0; i < full.size(); ++i) {
        if (i == 42) continue;  // TES4 alone is a valid empty plugin
        check(!t.read(Bytes(full.data(),i)) && t.list.empty());
        ++shortInputs;
    }
    auto bad = [&](const Buf& b) {
        Buf both = cell;
        add(both,b);
        check(!t.read(plugin(both)) && t.list.empty());
    };
    auto broken = packed;
    broken.back() ^= 1;
    bad(rec(tag("CELL"),broken,0x40000));
    broken = packed;
    broken.push_back(0);
    bad(rec(tag("CELL"),broken,0x40000));
    broken[0] = 90;
    bad(rec(tag("CELL"),broken,0x40000));
    bad(rec(tag("CELL"),{255,255,255,255,55},0x40000));
    bad(rec(tag("CELL"),name,0x1000));
    bad(rec(tag("CELL"),name,0,0));
    bad(rec(tag("CELL"),field(tag("EDID"),{'x'})));
    bad(rec(tag("CELL"),field(tag("EDID"),{'x',0,0})));
    bad(rec(tag("CELL"),field(tag("EDID"),Buf(513))));
    auto dup = name;
    add(dup,name);
    bad(rec(tag("CELL"),dup));
    auto strange = field(tag("XXXX"),{5,0,0,0});
    auto extended = name;
    extended[4] = 0;
    add(strange,extended);
    check(t.read(plugin(rec(tag("CELL"),strange))) && t.list[0].edid == "Test");
    strange[6] = 200;
    bad(rec(tag("CELL"),strange));
    for (unsigned char b : {0,1,23,255}) {
        auto g = group(cell);
        g[4] = b;
        bad(g);
    }
    Buf deep = cell;
    for (int i = 0; i < 33; ++i) deep = group(deep);
    bad(deep);
    check(t.read(plugin({})) && t.list.empty());
    size_t valid{};
    for (size_t i=0; i<full.size(); ++i) {
        for (int bit=0;bit<8;++bit) {
            Buf change = full;
            change[i] ^= static_cast<unsigned char>(1u<<bit);
            if (t.read(change)) ++valid;
            else check(t.list.empty());
        }
    }
    std::printf("OK: %zu single-bit variants (%zu accepted), %u truncated inputs, 4 ordered CELLs\n",
        full.size()*8, valid, shortInputs);
}
