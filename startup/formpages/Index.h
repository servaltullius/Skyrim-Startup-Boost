// SPDX-License-Identifier: MIT
#pragma once

#include <array>
#include <atomic>
#include <cstdint>
#include <limits>
#include <memory>
#include <mutex>
#include <new>
#include <shared_mutex>

namespace startup::formpages {
enum class Mode : unsigned { reference, audit, accelerated };

struct Snapshot {
    std::uint64_t reads{}, hits{}, primes{}, updates{}, replacements{}, erases{}, removed{};
    std::uint64_t compared{}, different{}, spilled{}, resets{};
    std::size_t pages{}, branches{}, allocated{}, cap{};
};

// The store owns only its index. References have the same external lifetime
// as in the caller's cache. A failed allocation sends the whole unassigned
// range permanently to the old table, until the next complete reset.
template<class T, class Backing, std::size_t Stripes = 1024>
class Index {
    static_assert(Stripes && !(Stripes & (Stripes - 1)) && Stripes <= 65536);
    using Key = std::uint32_t;
    struct Page { std::array<T*, 256> data{}; };
    struct Branch { std::array<Page*, 256> pages{}; };
    struct Location { T** slot{}; bool spill{}; };

    struct alignas(64) Stripe {
        std::shared_mutex lock;
        // A read may run alongside another reader of this stripe.
        std::atomic<std::uint64_t> reads{}, hits{}, compared{}, different{}, spilled{};
        std::uint64_t primes{}, updates{}, replacements{}, erases{}, removed{};
        std::size_t pages{}, branches{};
    };
    Mode mode_{Mode::reference};
    Backing& old_;
    std::size_t cap_;
    std::atomic<std::size_t> allocated_{};
    std::uint64_t resets_{};
    Page pageSpill_{};
    Branch groupSpill_{};
    std::array<Branch*, 65536> directory_{};
    std::array<Stripe, Stripes> stripes_{};
    static constexpr auto relaxed = std::memory_order_relaxed;

    Stripe& stripe(Key id) noexcept {
        return stripes_[((id >> 16) ^ (id >> 24)) & (Stripes - 1)];
    }

    template<class Block>
    Block* make(Block& fallback, std::size_t& count) noexcept {
        auto used = allocated_.load(relaxed);
        do {
            if (used > cap_ || sizeof(Block) > cap_ - used)
                return &fallback;
        } while (!allocated_.compare_exchange_weak(used, used + sizeof(Block), relaxed));
        auto* block = new (std::nothrow) Block{};
        if (!block) {
            allocated_.fetch_sub(sizeof(Block), relaxed);
            return &fallback;
        }
        ++count;
        return block;
    }

    // All 65,536 IDs in a branch share a stripe. Looking up an unseen
    // ID never allocates, even when it is far from every populated page.
    Location locate(Key id, Stripe& s, bool create) noexcept {
        auto*& branch = directory_[id >> 16];
        if (!branch && create) branch = make(groupSpill_, s.branches);
        if (!branch) return {};
        if (branch == &groupSpill_) return {nullptr, true};
        auto*& page = branch->pages[(id >> 8) & 255];
        if (!page && create) page = make(pageSpill_, s.pages);
        if (!page) return {};
        if (page == &pageSpill_) return {nullptr, true};
        return {&page->data[id & 255], false};
    }

    static void compare(Stripe& s, bool same) noexcept {
        s.compared.fetch_add(1, relaxed);
        if (!same) s.different.fetch_add(1, relaxed);
    }

    void release() noexcept {
        if (allocated_.load(relaxed) != 0) {
            for (auto* branch : directory_) {
                if (!branch || branch == &groupSpill_) continue;
                for (auto* page : branch->pages) if (page != &pageSpill_) delete page;
                delete branch;
            }
        }
        directory_.fill(nullptr); // Also forget ranges that only ever spilled.
        for (auto& s : stripes_) s.pages = s.branches = 0;
        allocated_.store(0, relaxed);
    }

    using Guard = std::unique_lock<std::shared_mutex>;
    using AllLocks = std::array<Guard, Stripes>;
    void exclusive(AllLocks& locked) {
        for (std::size_t i = 0; i < Stripes; ++i) locked[i] = Guard(stripes_[i].lock);
    }

public:
    static constexpr std::size_t defaultCap = 192u * 1024u * 1024u;
    explicit Index(Backing& original, Mode mode, std::size_t cap = defaultCap) noexcept :
        mode_(mode), old_(original), cap_(cap) {}
    Index(const Index&) = delete;
    Index& operator=(const Index&) = delete;
    ~Index() { release(); }
    Mode mode() const noexcept { return mode_; }

    T* find(Key id) {
        if (mode_ == Mode::reference) return old_.find(id);
        auto& s = stripe(id);
        std::shared_lock guard(s.lock);
        auto pos = locate(id, s, false);
        s.reads.fetch_add(1, relaxed);
        T* result = pos.slot ? *pos.slot : nullptr;
        if (pos.spill) {
            s.spilled.fetch_add(1, relaxed);
            result = old_.find(id);
        } else if (mode_ == Mode::audit) {
            auto* expected = old_.find(id);
            compare(s, result == expected);
            result = expected;
        }
        if (result) s.hits.fetch_add(1, relaxed);
        return result;
    }

    // Fill a successful engine miss only if another writer hasn't populated
    // it in the meantime. The caller still returns its original engine result.
    void prime(Key id, T* value) {
        if (!value) return;
        if (mode_ == Mode::reference) { old_.prime(id, value); return; }
        auto& s = stripe(id);
        Guard guard(s.lock);
        ++s.primes;
        auto pos = locate(id, s, true);
        if (pos.spill) {
            s.spilled.fetch_add(1, relaxed);
            old_.prime(id, value);
            return;
        }
        if (!*pos.slot) *pos.slot = value;
        if (mode_ == Mode::audit) {
            old_.prime(id, value);
            compare(s, *pos.slot == old_.find(id));
        }
    }

    // The update callback invalidates the associated LOD entry. As with the
    // upstream writer, readers of this ID wait until it completes.
    template<class Commit>
    void publish(Key id, T* value, Commit&& commit) {
        if (!value) return;
        if (mode_ == Mode::reference) { old_.publish(id, value, commit); return; }
        auto& s = stripe(id);
        Guard guard(s.lock);
        ++s.updates;
        auto pos = locate(id, s, true);
        if (pos.spill) {
            s.spilled.fetch_add(1, relaxed);
            old_.publish(id, value, [&](bool replaced) {
                s.replacements += replaced;
                commit(replaced);
            });
            return;
        }
        bool replaced = *pos.slot != nullptr;
        s.replacements += replaced;
        *pos.slot = value;
        if (mode_ == Mode::audit) {
            bool agrees = false;
            old_.publish(id, value, [&](bool original) {
                agrees = original == replaced;
                commit(original);
            });
            compare(s, agrees && old_.find(id) == *pos.slot);
        } else {
            commit(replaced);
        }
    }

    void erase(Key id) {
        if (mode_ == Mode::reference) { old_.erase(id); return; }
        auto& s = stripe(id);
        Guard guard(s.lock);
        ++s.erases;
        auto pos = locate(id, s, false);
        if (pos.spill) {
            s.spilled.fetch_add(1, relaxed);
            s.removed += old_.erase(id);
            return;
        }
        bool present = pos.slot && *pos.slot;
        if (present) {
            ++s.removed;
            *pos.slot = nullptr;
        }
        if (mode_ == Mode::audit) compare(s, old_.erase(id) == present);
    }

    // Reset is infrequent. Never allow a lookup to see a partially freed page.
    void clear() {
        if (mode_ == Mode::reference) { old_.clear(); return; }
        AllLocks guards;
        exclusive(guards);
        old_.clear();
        release();
        ++resets_;
    }

    Snapshot snapshot() {
        AllLocks guards;
        exclusive(guards);
        Snapshot r{};
        r.cap = cap_;
        r.allocated = allocated_.load(relaxed);
        r.resets = resets_;
        for (auto& s : stripes_) {
            r.reads += s.reads.load(relaxed);
            r.hits += s.hits.load(relaxed);
            r.compared += s.compared.load(relaxed);
            r.different += s.different.load(relaxed);
            r.spilled += s.spilled.load(relaxed);
            r.primes += s.primes;
            r.updates += s.updates;
            r.replacements += s.replacements;
            r.erases += s.erases;
            r.removed += s.removed;
            r.pages += s.pages;
            r.branches += s.branches;
        }
        return r;
    }
};
} // namespace startup::formpages
