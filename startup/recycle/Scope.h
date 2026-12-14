// SPDX-License-Identifier: MIT
#pragma once
#include <cstddef>
#include <cstdint>
namespace startup::reuse {
// Used only inside a caller-owned, synchronous region in the module we build.
enum class Run: unsigned { off, measure, reuse };
struct Totals {
    std::uint64_t requests{}, eligible{}, offered{}, caught{}, possible{}, reused{},
                  checked{}, rejected{}, unsized{}, peak{}, drained{}, released{};
    bool active{};
};
inline constexpr std::size_t limit=512*1024, maximum=1024, perSize=32;
struct BinList;
class Scope {
    BinList* owned_{};
public:
    explicit Scope(Run run) noexcept;
    Scope(const Scope&)=delete;
    Scope& operator=(const Scope&)=delete;
    ~Scope() noexcept;
    Totals stop() noexcept;
};
} // namespace startup::reuse
