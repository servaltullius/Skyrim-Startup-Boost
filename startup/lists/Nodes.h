#pragma once
#include <Windows.h>
#include <cstddef>
#include <cstdint>
#include <cstring>

namespace startup::suite::AddressLists {
    // Memory for the entries of std::map<uint64_t, uint64_t>, one after the other. One thread takes
    // and gives them. It has no destructor, because plugins can still ask about an entry when the
    // process ends.
    class Nodes {
    public:
        static constexpr std::size_t size = 48;

    private:
        // Behind the entries of a chunk is one byte for each: how much shorter its plugin made it.
        static constexpr std::size_t chunk = 1 << 20, limit = 1024, entries = chunk / (size + 1);
        char* first{};
        char* at{};
        char* end{};
        std::size_t current{}, committed{}, spares{};
        std::uint32_t live[limit]{};
        std::uint16_t spare[limit]{};
        bool shorter[limit]{};

        void use(std::size_t next) noexcept {
            current = next;
            at = first + next * chunk;
            end = at + entries * size;
            if (!shorter[next]) return;
            std::memset(end, 0, entries);
            shorter[next] = false;
        }
        bool advance() noexcept {
            if (spares) {
                use(spare[--spares]);
                return true;
            }
            if (!first) first = static_cast<char*>(VirtualAlloc(nullptr, chunk * limit, MEM_RESERVE, PAGE_READWRITE));
            if (!first || committed == limit || !VirtualAlloc(first + committed * chunk, chunk, MEM_COMMIT, PAGE_READWRITE)) return false;
            use(committed++);
            return true;
        }
        std::size_t chunkOf(const void* block) const noexcept { return (static_cast<const char*>(block) - first) / chunk; }
        std::uint8_t& missing(const void* block) const noexcept {
            const auto start = first + chunkOf(block) * chunk;
            return reinterpret_cast<std::uint8_t*>(start + entries * size)[(static_cast<const char*>(block) - start) / size];
        }

    public:
        bool contains(const void* block) const noexcept {
            return first && static_cast<std::size_t>(static_cast<const char*>(block) - first) < chunk * limit;
        }
        void* take() noexcept {
            if (at == end && !advance()) return nullptr;
            const auto block = at;
            at += size;
            ++live[current];
            return block;
        }
        void give(const void* block) noexcept {
            const auto i = chunkOf(block);
            if (--live[i]) return;
            if (i == current) use(i);
            else spare[spares++] = static_cast<std::uint16_t>(i);
        }
        // The number of bytes that the plugin asked for last.
        std::size_t length(const void* block) const noexcept { return size - missing(block); }
        bool resize(const void* block, std::size_t bytes) noexcept {
            if (bytes > size) return false;
            missing(block) = static_cast<std::uint8_t>(size - bytes);
            shorter[chunkOf(block)] = true;
            return true;
        }
        // Returns the empty chunks to Windows and says how many entries are still in use.
        std::uint64_t finish() noexcept {
            std::uint64_t held{};
            for (std::size_t i = 0; i < committed; ++i) {
                if (!live[i]) VirtualFree(first + i * chunk, chunk, MEM_DECOMMIT);
                held += live[i];
            }
            at = end = nullptr;
            spares = 0;
            committed = limit;
            return held;
        }
    };
}
