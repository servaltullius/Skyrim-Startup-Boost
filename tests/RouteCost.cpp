// SPDX-License-Identifier: GPL-3.0-or-later
#include <cassert>
#include <thread>
#include "RouteCost.h"
using namespace startup::route_cost;
constexpr Text game=LR"(G:\Games\Example)";
static_assert(shape(game,LR"(\??\G:\Games\Example\data\test.esp)")==Shape::data);
static_assert(shape(game,LR"(G:\Games\Example\f.ini)")==Shape::root);
static_assert(shape(game,LR"(G:\Games\Example\Data\SKSE\Plugins\a.dll)")==Shape::plugins);
static_assert(shape(game,LR"(G:\Games\Example\Data\Strings\f.ilstrings)")==Shape::strings);
static_assert(shape(game,LR"(G:\Games\Example\Data\Data\тест.esl)")==Shape::duplicateData);
static_assert(shape(game,LR"(G:\Games\Example\Some\game.json)")==Shape::gameBranch);
static_assert(shape(game,LR"(G:\Games\MODS\local\f.esm)")==Shape::mods);
static_assert(shape(game,LR"(G:\Games\Example2\Data\a.esp)")==Shape::other);
static_assert(fromCode(0xc000003au)==fromWin(false,ERROR_PATH_NOT_FOUND));
static_assert(fromCode(0xc0000022u)==Status::other);
static_assert(pack(1,2,Api::attribute,true,true,Shape::other,fc::Topic::None,Status::other)!=
              pack(1,2,Api::attribute,true,false,Shape::other,fc::Topic::None,Status::other));

struct NullReport{
    template<class... Args> void info(const char*,Args...){}
};
int main(){
    constexpr auto path=LR"(\??\G:\Games\Example\Data\plugin.esl)";
    { Probe before;assert(!before.active); }
    audit.begin(game);
    audit.stage(1);
    auto one=[]{
        for(int i=0;i<10000;++i) {
            SetLastError(901);
            Probe p;
            assert(p.active);
            { Probe q; assert(!q.active); }
            p.mark();
            p.result(path,Api::slow,false,true,Status::missing);
            assert(GetLastError()==901);
        }
    };
    std::thread a(one),b(one),c(one);
    one();a.join();b.join();c.join();
    audit.stage(2);
    audit.stage(3);
    NullReport report;
    audit.finish(report,1);
    U count=0;
    for(std::size_t i=0;i<audit.capacity;++i){
        auto& row=audit.rows[i];
        count+=row.calls;
        assert(row.physical>=row.peak);
    }
    assert(count==40000 && !audit.pending && !audit.lost);
    Probe after;assert(!after.active);
}
