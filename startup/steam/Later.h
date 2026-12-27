#pragma once
#include "Caller.h"
#include <intrin.h>
#include <array>
#include <atomic>
#include <condition_variable>
#include <cstdint>
#include <deque>
#include <functional>
#include <mutex>
#include <string>
#include <thread>
#include <utility>

namespace startup::suite::SteamInput {
    // The version of ISteamInput that Skyrim 1.6.1130 and later ask Steam for.
    inline constexpr const char* version = "SteamInput006";

    // The game starts Steam Input, names its manifest and prints the number of
    // controllers, all in one function. Steam sleeps for about a second in these
    // calls until its client answers. This object takes the place of ISteamInput:
    // another thread makes the same calls in the same order while the game goes on,
    // and wait() returns once all of them are done. The game does not get their results,
    // so this happens only for the calls of that function. Any other code gets what Steam says.
    class Later {
        using Function = std::uintptr_t(*)(void*, std::uintptr_t, std::uintptr_t, std::uintptr_t, std::uintptr_t, std::uintptr_t, std::uintptr_t);
        enum Index : std::size_t { start = 0, manifest = 2, controllers = 6, functions = 48 };

        const Function* table{replacements.data()};  // Stays first: the game reads it as the table of virtual functions.
        void* real{};
        std::mutex lock, ending;
        std::condition_variable more;
        std::deque<std::function<void()>> calls;
        bool last{}, started{};
        std::thread worker;
        std::atomic_bool done{}, strange{};
        std::atomic_uintptr_t game{};  // Where the game goes on after it started Steam Input.
        std::atomic_uint64_t moved{}, direct{}, busy{}, blocked{};

        static std::uint64_t now() noexcept {
            LARGE_INTEGER ticks, second;
            QueryPerformanceCounter(&ticks);
            QueryPerformanceFrequency(&second);
            return ticks.QuadPart * 1000000 / second.QuadPart;
        }
        template<class Result, class... Arguments>
        Result ask(Index i, Arguments... arguments) const {
            return (*reinterpret_cast<Result(***)(void*, Arguments...)>(real))[i](real, arguments...);
        }
        template<class Result, class... Arguments>
        Result inPlace(Index i, Arguments... arguments) {
            wait();
            struct Time {
                Later& self;
                std::uint64_t begin{now()};
                ~Time() { ++self.direct; self.busy += now() - begin; }
            } time{*this};
            return ask<Result>(i, arguments...);
        }
        // False once wait() was called. The caller then does it in place.
        bool add(std::function<void()> call) noexcept {
            try {
                std::lock_guard guard(lock);
                if (last) return false;
                if (!worker.joinable()) worker = std::thread([this] { work(); });
                calls.push_back(std::move(call));
                more.notify_one();
                return true;
            } catch (...) { return false; }
        }
        void work() {
            for (std::unique_lock guard(lock);;) {
                more.wait(guard, [this] { return last || !calls.empty(); });
                if (calls.empty()) return;
                const auto call = std::move(calls.front());
                calls.pop_front();
                guard.unlock();
                const auto begin = now();
                call();
                ++moved;
                busy += now() - begin;
                guard.lock();
            }
        }

        static bool doStart(Later* self, bool explicitFrames) {
            const auto next = _ReturnAddress();
            if (!goesOn(next)) self->strange = true;
            else {
                self->game = reinterpret_cast<std::uintptr_t>(next);
                if (self->add([=] { self->started = self->ask<bool>(start, explicitFrames); })) return true;
            }
            return self->inPlace<bool>(start, explicitFrames);
        }
        bool isGame(const void* next, std::uintptr_t after) const noexcept { return reinterpret_cast<std::uintptr_t>(next) == game + after; }
        static bool doManifest(Later* self, const char* path) {
            if (self->isGame(_ReturnAddress(), afterManifest) &&
                self->add([=, name = std::string(path)] { if (self->started) self->ask<bool>(manifest, name.c_str()); })) return true;
            return self->inPlace<bool>(manifest, path);
        }
        // The game prints the number to an output that it does not have. It prints a zero now.
        static int doControllers(Later* self, std::uint64_t* found) {
            if (self->isGame(_ReturnAddress(), afterControllers) &&
                self->add([=] { std::uint64_t ignored[16]; if (self->started) self->ask<int>(controllers, ignored); })) return 0;
            return self->inPlace<int>(controllers, found);
        }
        // Every other function, with room for the most arguments that one of them has.
        template<std::size_t I>
        static std::uintptr_t forward(void* object, std::uintptr_t a, std::uintptr_t b, std::uintptr_t c, std::uintptr_t d, std::uintptr_t e, std::uintptr_t f) {
            return static_cast<Later*>(object)->inPlace<std::uintptr_t>(static_cast<Index>(I), a, b, c, d, e, f);
        }
        static const std::array<Function, functions> replacements;

    public:
        ~Later() { wait(); }
        // The object for the game to use in place of Steam's own.
        void* over(void* object) noexcept {
            if (real && real != object) return object;
            real = object;
            return this;
        }
        // Everything that could notice Steam Input calls this first.
        void wait() noexcept {
            if (done.load(std::memory_order_acquire)) return;
            const auto begin = now();
            std::lock_guard guard(ending);
            {
                std::lock_guard queue(lock);
                last = true;
            }
            more.notify_one();
            if (worker.joinable()) {
                worker.join();
                blocked = now() - begin;
            }
            done.store(true, std::memory_order_release);
        }
        // Calls on the other thread and in place, the microseconds in them, and those that wait() took.
        // strange: other code than expected started Steam Input.
        struct Stats { std::uint64_t moved, direct, busy, blocked; bool strange; };
        Stats stats() const noexcept { return {moved, direct, busy, blocked, strange}; }
    };

    inline const std::array<Later::Function, Later::functions> Later::replacements = []<std::size_t... I>(std::index_sequence<I...>) {
        std::array<Function, functions> all{&forward<I>...};
        all[start] = reinterpret_cast<Function>(&doStart);
        all[manifest] = reinterpret_cast<Function>(&doManifest);
        all[controllers] = reinterpret_cast<Function>(&doControllers);
        return all;
    }(std::make_index_sequence<functions>{});
}
