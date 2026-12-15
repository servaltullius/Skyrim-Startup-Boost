#include "../startup/sources/MissFilter.h"

#include <cstdio>
#include <stdexcept>
#include <vector>

using startup::suite::SourceLists::MissFilter;
using List = std::vector<const int*>;
#define CHECK(expr) do { if (!(expr)) throw std::runtime_error(#expr); } while (false)

int main() {
    int files[256]{};
    List prefix{files}, pair{files, files + 1}, reversed{files + 1, files};
    std::vector<List*> table{&prefix};
    MissFilter<List> index;
    CHECK(index.sync(table));
    CHECK(index.absent(prefix, files + 1));
    CHECK(!index.absent(prefix, files));
    CHECK(!index.absent(prefix, nullptr));
    CHECK(!index.absent({}, files));
    CHECK(index.matches(&pair, prefix, files + 1));
    CHECK(!index.matches(&reversed, prefix, files + 1));
    CHECK(!index.matches(nullptr, prefix, files + 1));
    table.push_back(&pair);
    CHECK(index.sync(table));
    CHECK(!index.absent(prefix, files + 1));
    table.pop_back();
    CHECK(!index.sync(table));
    table.push_back(nullptr);
    MissFilter<List> invalid;
    CHECK(!invalid.sync(table));

    // Force collisions, repeated array growth and interleaved external appends.
    MissFilter<List, 7> tiny;
    std::vector<List> rows(255);
    table.clear();
    unsigned collisions{};
    for (unsigned i = 0; i < rows.size(); ++i) {
        auto& row = rows[i];
        row = prefix;
        auto* next = files + i + 1;
        if (!tiny.absent(row, next)) ++collisions;
        row.push_back(next);
        table.push_back(&row);
        CHECK(tiny.sync(table));
        CHECK(!tiny.absent(prefix, next));
        CHECK(tiny.matches(&row, prefix, next));
        prefix = row;
    }
    CHECK(collisions > 0);
    prefix = {files};
    for (const auto& row : rows) {
        CHECK(!tiny.absent(prefix, row.back()));
        prefix = row;
    }
    std::puts("Source list filter tests passed");
}
