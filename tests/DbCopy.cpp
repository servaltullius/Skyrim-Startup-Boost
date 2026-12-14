// CPU-only comparison using the author's unmodified AE data reader.
// No game process, code addresses, private paths or DLL entry points are needed.
#include <algorithm>
#include <array>
#include <chrono>
#include <cstdint>
#include <cstdio>
#include <stdexcept>
#include <string>
#include <vector>
#define NOMINMAX
#include <versionlibdb.h>

using Key = unsigned long long;
using Clock = std::chrono::steady_clock;
using Keys = std::array<Key,8>;

static void require(bool ok) {
    if (!ok) throw std::runtime_error("data mismatch");
}

static Key check(const VersionDb& db, Key key) {
    Key value = 0;
    const bool ok = db.FindOffsetById(key, value);
    return ok ? value + 1 : 0;
}

// Keep the two call boundaries identical. Both perform a read-only query.
__declspec(noinline) static Key copied(VersionDb db, Key key) { return check(db,key); }
__declspec(noinline) static Key borrowed(const VersionDb& db, Key key) { return check(db,key); }

static double elapsed(Clock::time_point since) {
    return std::chrono::duration<double, std::milli>(Clock::now()-since).count();
}

static Keys sample(const VersionDb& db) {
    const auto& records = db.GetOffsetMap();
    require(records.size() >= 8);
    const auto step = records.size()/7;
    Keys result{};
    std::size_t idx=0,seen=0;
    for (const auto& [id, value] : records) {
        if (idx < result.size() && seen == idx * step) result[idx++] = id;
        require(borrowed(db,id)==value+1);
        ++seen;
    }
    result.back() = records.rbegin()->first;
    return result;
}

static void run(bool byValue, const Keys& keys, const Keys& gold, unsigned pair) {
    auto begin = Clock::now();
    double setup = 0, queries = 0;
    {
        VersionDb db;
        require(db.Load(1,6,1170,0));
        setup = elapsed(begin);
        auto loop = Clock::now();
        for (std::size_t i=0; i<keys.size(); ++i)
            require((byValue ? copied(db,keys[i]) : borrowed(db,keys[i])) == gold[i]);
        queries = elapsed(loop);
    }
    auto total = elapsed(begin);
    std::printf("%u,%s,%.7f,%.7f,%.7f\n",pair,byValue ? "value" : "const_ref",setup,queries,total);
}

int main() {
    try {
        Keys keys{}, gold{};
        {
            VersionDb db;
            require(db.Load(1,6,1170,0));
            keys = sample(db);
            for (std::size_t i=0; i<keys.size(); ++i) gold[i] = borrowed(db,keys[i]);
            require(borrowed(db,~Key{})==0 && copied(db,~Key{})==0);
            std::printf("verified=%zu\n",db.GetOffsetMap().size());
        }
        std::puts("pair,mode,load_ms,queries_ms,total_ms");
        for (unsigned i=1;i<=6;++i){
            run(i%2==1,keys,gold,i);
            run(i%2==0,keys,gold,i);
        }
    } catch(const std::exception&) {
        std::fputs("Could not verify the pinned table\n",stderr);
        return 2;
    }
}
