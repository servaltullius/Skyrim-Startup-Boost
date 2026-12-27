#pragma once
#include <Windows.h>
#include <atomic>
#include <cstddef>
#include <cstdint>
#include <new>

namespace startup::suite::PluginMemory {
    // Small blocks of memory, by size. One thread takes blocks and gets the ones that it gives
    // back again, newest first. What other threads give back stays unused. After finish() all
    // threads only give back, and a run of 64 KB goes to Windows with its last block. Memory
    // that is not in use is zero, so this can be a global. It has no destructor, because
    // plugins still ask about their blocks when the process ends.
    class Blocks {
    public:
        static constexpr std::size_t unit = 16, largest = 512;

    private:
        static constexpr std::size_t run = 1 << 16, runs = 1 << 14, reserved = run * runs;
        struct Spare { Spare* next; };
        struct Size { char* at; char* end; Spare* spare; };
        char* first{};
        unsigned char* rest{};  // Per unit: the bytes at the end of the block that nobody asked for.
        std::size_t used{};
        Size sizes[largest / unit]{};
        std::uint8_t kind[runs]{};
        std::uint32_t live[runs]{};
        std::atomic_uint32_t gone[runs]{}, total[runs]{};

        std::size_t offset(const void* block) const noexcept { return static_cast<const char*>(block) - first; }
        std::size_t capacity(std::size_t at) const noexcept { return (kind[at / run] + 1) * unit; }
        bool advance(std::size_t i) noexcept {
            if (used == runs) return false;
            const auto next = first + used * run;
            if (!VirtualAlloc(next, run, MEM_COMMIT, PAGE_READWRITE) ||
                !VirtualAlloc(rest + used * (run / unit), run / unit, MEM_COMMIT, PAGE_READWRITE)) return false;
            kind[used++] = static_cast<std::uint8_t>(i);
            const auto bytes = (i + 1) * unit;
            sizes[i].at = next;
            sizes[i].end = next + run / bytes * bytes;
            return true;
        }
        void release(std::size_t i) noexcept { VirtualFree(first + i * run, run, MEM_DECOMMIT); }

    public:
        bool reserve() noexcept {
            const auto space = static_cast<char*>(VirtualAlloc(nullptr, reserved + reserved / unit, MEM_RESERVE, PAGE_READWRITE));
            if (!space) return false;
            rest = reinterpret_cast<unsigned char*>(space + reserved);
            first = space;
            return true;
        }
        bool contains(const void* block) const noexcept { return first && offset(block) < reserved; }
        std::size_t size(const void* block) const noexcept {
            const auto at = offset(block);
            return capacity(at) - rest[at / unit];
        }
        // Whether the block can have this size where it is.
        bool resize(const void* block, std::size_t bytes) noexcept {
            const auto at = offset(block);
            if (bytes > capacity(at) || capacity(at) - bytes > unit) return false;
            rest[at / unit] = static_cast<unsigned char>(capacity(at) - bytes);
            return true;
        }

        void* take(std::size_t bytes) noexcept {
            const auto i = bytes ? (bytes - 1) / unit : 0;
            auto& s = sizes[i];
            void* block = s.spare;
            if (block) s.spare = s.spare->next;
            else {
                if (s.at == s.end && !advance(i)) return nullptr;
                block = s.at;
                s.at += (i + 1) * unit;
            }
            const auto at = offset(block);
            ++live[at / run];
            rest[at / unit] = static_cast<unsigned char>((i + 1) * unit - bytes);
            return block;
        }
        void give(void* block) noexcept {
            const auto i = offset(block) / run;
            --live[i];
            auto& s = sizes[kind[i]];
            s.spare = new (block) Spare{s.spare};
        }
        // For every other thread, and for all of them after finish().
        void drop(const void* block) noexcept {
            const auto i = offset(block) / run;
            if (gone[i].fetch_add(1) + 1 == total[i].load()) release(i);
        }
        // Says how many blocks are still in use.
        std::uint64_t finish() noexcept {
            std::uint64_t held{};
            for (std::size_t i = 0; i < used; ++i) {
                total[i].store(live[i]);
                const auto left = live[i] - gone[i].load();
                if (!left) release(i);  // Also when the last drop() sees the total and does the same.
                held += left;
            }
            return held;
        }
        std::size_t committed() const noexcept { return used * run; }
    };
}
