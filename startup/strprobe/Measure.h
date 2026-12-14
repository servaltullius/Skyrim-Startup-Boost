// SPDX-License-Identifier: MIT
// Diagnostic build only. No input strings, addresses or hashes leave the lookup.
#pragma once
#include <array>
#include <atomic>
#include <cstdint>
#include <Windows.h>

namespace startup::strprobe {
enum Route : unsigned {
    ciOther,ciHigh,ciLength,ciHit,ciMiss,csOther,csEarly,csNull,
    csAsciiSame,csHighSame,csHighMixed,csFirst,csSecond,csMiss,count
};
constexpr Route bypass(bool ascii,bool same) noexcept {
    if(ascii)return same?csAsciiSame:csOther;
    return same?csHighSame:csHighMixed;
}
struct alignas(64) Metric {
    std::atomic<std::uint64_t> calls{},inserted{},samples{},ticks{},longest{};
    unsigned char padding[24]{};

};
static_assert(sizeof(Metric)==64);
inline std::array<Metric,count> metrics{};
inline thread_local std::uint32_t seed=0x82aa1365U;
inline thread_local std::uint64_t inserts{};
inline bool sample() noexcept {
    seed^=seed<<13;
    seed^=seed>>17;
    seed^=seed<<5;
    return !(seed&63u);
}
inline std::int64_t stamp() noexcept {
    LARGE_INTEGER v{};
    return QueryPerformanceCounter(&v)?v.QuadPart:0;
}
struct Scope {
    Route kind;
    const std::uint64_t before=inserts;
    const std::int64_t start=sample()?stamp():0;
    explicit Scope(Route route) noexcept:kind(route){}
    Scope(const Scope&)=delete;
    ~Scope() noexcept {
        const auto delta=start?stamp()-start:0;
        auto& a=metrics[kind];
        constexpr auto order=std::memory_order_relaxed;
        a.calls.fetch_add(1,order);
        if(before!=inserts)a.inserted.fetch_add(1,order);
        if(start && delta>=0){
            const auto span=static_cast<std::uint64_t>(delta);
            a.ticks.fetch_add(span,order);
            a.samples.fetch_add(1,order);
            auto prev=a.longest.load(order);
            while(prev<span && !a.longest.compare_exchange_weak(prev,span,order)){}
        }
    }
};
} // namespace startup::strprobe
