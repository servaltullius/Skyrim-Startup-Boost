#include "../startup/vmsync/LoaderStudy.h"
#include <cassert>
#include <cstdio>
#include <string>
#include <thread>

int main() {
    using namespace startup::suite::LoaderStudy;
    History<1> table;
    std::string name = "iron";
    assert(table.observe(name, 0, 17) == Match::other);
    name[0] = 'I';
    assert(table.observe("iron", 0, 17) == Match::repeat);
    assert(table.observe("iron", 0, 18) == Match::changed);
    assert(table.observe("iron", 0, 18) == Match::repeat);
    assert(table.observe("iron", 1, 18) == Match::other);
    assert(table.observe(name, 1, 18) == Match::other);
    assert(table.observe("iron", 1, 18) == Match::other);
    assert(table.observe("", 0, 1) == Match::other);
    assert(table.observe("iron", 1, 0) == Match::other);
    assert(table.observe("한글", 1, 19) == Match::other);
    assert(table.observe("한글", 1, 19) == Match::repeat);
    std::string longName(128, 'a');
    assert(table.observe(longName, 0, 17) == Match::other);
    assert(table.observe(longName, 0, 17) == Match::repeat);
    longName += 'x';
    assert(table.observe(longName, 0, 17) == Match::other);
    assert(table.observe(longName, 0, 17) == Match::other);

    Work w;
    { VmScope unused(&Work::quest); }
    current = &w;
    std::thread([] { assert(!current); }).join();
    w.ci.all.add(Duration{5});
    {
        VmScope outer(&Work::quest);
        { VmScope inner(&Work::clear); w.cs.all.add(Duration{3}); }
        assert(w.inVm);
        w.ci.all.add(Duration{2});
        outer.stop();
        assert(!w.inVm);
        outer.stop();
    }
    current = nullptr;
    assert(w.quest.calls == 1 && !w.clear.calls && w.nested == Duration{5});
    std::puts("PASS copied keys, collisions, changed results, input boundaries, thread and overlap");
}
