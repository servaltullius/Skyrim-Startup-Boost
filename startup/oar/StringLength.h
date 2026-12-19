#pragma once
#include <atomic>
#include <cstddef>
#include <cstdint>

namespace startup::suite::OarStringLength {
    using Search = const char* (__cdecl*)(const char*, int);
    using Length = std::size_t (__cdecl*)(const char*);

    // A caller can already have fetched the function address at menu time.
    // Publish once and keep both CRT targets valid for the process lifetime.
    inline constinit std::atomic<Search> search{};
    inline constinit std::atomic<Length> original{};
    inline constinit std::atomic_bool seen{};
    inline constinit std::atomic_uint64_t checked{}, different{};
    inline constexpr std::uint64_t closedBit = std::uint64_t{1} << 63;
    inline constinit std::atomic_uint64_t auditing{};

    // Close admission and sample outstanding comparisons in one operation.
    // Never wait for a worker on the menu thread.
    inline std::uint64_t closeAudit() noexcept {
        return auditing.fetch_or(closedBit) & ~closedBit;
    }

    inline std::size_t __cdecl length(const char* text) noexcept {
        if (!seen.load(std::memory_order_relaxed)) seen.store(true, std::memory_order_relaxed);
        return static_cast<std::size_t>(search.load(std::memory_order_acquire)(text, 0) - text);
    }

    inline std::size_t __cdecl auditLength(const char* text) noexcept {
        const auto state = auditing.fetch_add(1);
        if (state & closedBit) {
            auditing.fetch_sub(1);
            return original.load(std::memory_order_acquire)(text);
        }
        const auto native = original.load(std::memory_order_acquire)(text);
        if (native != length(text)) different.fetch_add(1, std::memory_order_relaxed);
        checked.fetch_add(1, std::memory_order_relaxed);
        auditing.fetch_sub(1);
        return native;
    }
}
