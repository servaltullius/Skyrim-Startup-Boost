#pragma once
#include <array>
#include <chrono>
#include <cstdint>
#include <cstring>
#include <functional>
#include <string_view>

namespace startup::suite::LoaderStudy {
    using Clock = std::chrono::steady_clock;
    using Duration = Clock::duration;
    enum class Match { other, repeat, changed };

    // A diagnostic lower bound for a bounded table. Never dereference or
    // return a previous result. A reused address does not prove lifetime.
    template<std::size_t Slots>
    struct History {
        static constexpr std::size_t limit = 128;
        struct Entry {
            std::uintptr_t address{};
            std::uint32_t bucket{};
            std::size_t length{};
            char bytes[limit]{};
        };
        std::array<Entry, Slots> entries{};
        Match observe(std::string_view key, std::uint32_t bucket, std::uintptr_t address) {
            if (key.empty() || key.size() > limit || !address) return Match::other;
            auto& e = entries[(std::hash<std::string_view>{}(key) ^ bucket) % Slots];
            if (e.length == key.size() && e.bucket == bucket &&
                std::memcmp(key.data(), e.bytes, e.length) == 0) {
                if (address == e.address) return Match::repeat;
                e.address = address;
                return Match::changed;
            }
            e.address = address;
            e.bucket = bucket;
            e.length = key.size();
            std::memcpy(e.bytes, key.data(), key.size());
            return Match::other;
        }
    };

    struct Timer {
        std::uint64_t calls{};
        Duration elapsed{};
        void add(Duration time) { ++calls; elapsed += time; }
    };
    struct Lookup {
        Timer all, repeat, changed;
        std::uint64_t excluded{};
    };
    struct Work {
        Clock::time_point start;
        Timer quest, clear, admission, prepareClear;
        Lookup ci, cs;
        Duration nested{}, probe{};
        bool inVm{}, inLookup{};
    };
    inline thread_local Work* current{};
    void install();
    void begin();
    void finish();

    // Charge string work within a VM call to both inclusive timers and
    // report the overlap separately. Do not count reentrant VM calls twice.
    struct VmScope {
        Work* w;
        Timer Work::*category;
        Clock::time_point start{};
        Duration strings{};
        explicit VmScope(Timer Work::*field) : w(current && !current->inVm ? current : nullptr), category(field) {
            if (w) {
                w->inVm = true;
                strings = w->ci.all.elapsed + w->cs.all.elapsed;
                start = Clock::now();
            }
        }
        void stop() {
            if (!w) return;
            (w->*category).add(Clock::now() - start);
            w->nested += w->ci.all.elapsed + w->cs.all.elapsed - strings;
            w->inVm = false;
            w = nullptr;
        }
        ~VmScope() { stop(); }
    };
}
