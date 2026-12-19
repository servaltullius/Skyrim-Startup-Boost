#pragma once
#include <cstddef>
#include <cstdint>
#include <cstring>
#include <limits>

namespace startup::suite::OarNameScan {
    // The caller owns the live Havok list and query for this synchronous
    // search. Never remember an address, a length or a result across calls.
    struct Query {
        const void* names;
        std::int32_t count;
        const char* path;
        std::size_t length;

        const char* name(std::size_t i) const noexcept {
            std::uintptr_t tagged;
            std::memcpy(&tagged,static_cast<const unsigned char*>(names)+i*sizeof(tagged),sizeof(tagged));
            return reinterpret_cast<const char*>(tagged & ~std::uintptr_t{1});
        }
    };

    struct Prefix {
        std::uint16_t skip{};
        bool eligible{};
    };

    extern "C" std::uint32_t OarBlockPrefix(const void*,std::uint32_t,const char*) noexcept;
    using BlockSearch=decltype(&OarBlockPrefix);

    // Skip only a prefix proved unequal on this call. The original loop
    // still compares the first possible match, or the last element if all
    // preceding entries differed. Leave all hash and insert logic alone.
    inline Prefix unequalPrefix(Query q,BlockSearch blocks=nullptr) noexcept {
        constexpr std::size_t limit=2048;
        if (!q.names || !q.path || q.count < 2 || q.count >= UINT16_MAX ||
            !q.length || q.length > limit || std::memchr(q.path,0,q.length)) return {};
        char path[limit+1];
        std::memcpy(path,q.path,q.length);
        path[q.length]=0;
        const auto last=static_cast<std::uint16_t>(q.count-1);
        if (blocks && q.length>=64) {
            const auto skip=blocks(q.names,last,path);
            if (skip>last) return {};
            return {static_cast<std::uint16_t>(skip),true};
        }
        for (std::uint16_t i=0; i<last; ++i) {
            const auto entry=q.name(i);
            if (!entry) return {};
            if (!std::strcmp(entry,path)) return {i,true};
        }
        return {last,true};
    }

    // Audit independently with the original length-then-bytes rule. Return
    // the last index that the original loop must visit, including misses.
    inline int referenceEnd(Query q) noexcept {
        for (int i=0; i<q.count; ++i) {
            const auto entry=q.name(i);
            if (!entry) return -1;
            if (std::strlen(entry)==q.length && !std::memcmp(entry,q.path,q.length)) return i;
        }
        return q.count-1;
    }
}
