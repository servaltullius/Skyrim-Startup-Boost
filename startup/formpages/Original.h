// SPDX-License-Identifier: MIT
#pragma once
#include <tbb/concurrent_hash_map.h>
#include <cstdint>

namespace startup::formpages {
// Same key partition and value semantics as Engine Fixes 7.0.20.
// All mutations are kept here for both the reference run and sparse fallback.
template<class T>
class Original {
    using Key = std::uint32_t;
    using Map = tbb::concurrent_hash_map<Key,T*>;
    Map tables_[256];
    static constexpr Key low(Key k) noexcept { return k & 0x00ffffffu; }
public:
    T* find(Key k) {
        typename Map::const_accessor item;
        return tables_[k >> 24].find(item, low(k)) ? item->second : nullptr;
    }
    void prime(Key k, T* value) {
        tables_[k >> 24].emplace(low(k), value);
    }
    template<class F>
    void publish(Key k, T* value, F&& f) {
        typename Map::accessor item;
        auto replaced = !tables_[k >> 24].emplace(item, low(k), value);
        if (replaced) item->second = value;
        f(replaced);
    }
    bool erase(Key k) { return tables_[k >> 24].erase(low(k)); }
    void clear() { for (auto& table : tables_) table.clear(); }
};
} // namespace startup::formpages
