#pragma once
// Read-only SSE/AE plugin walk. Never moves the caller's input position.
// A failed walk is provisional. Callers must discard ALL derived records.
#include <cstdint>
#include <cstring>
#include <span>
#include <vector>
#include <zlib.h>

namespace startup::records {
using Bytes = std::span<const unsigned char>;
using U32 = std::uint32_t;

constexpr U32 tag(const char (&v)[5]) noexcept {
    return U32(v[0]) | (U32(v[1]) << 8) | (U32(v[2]) << 16) | (U32(v[3]) << 24);
}
inline U32 word(Bytes b, std::size_t pos) noexcept {
    const auto p = b.data() + pos;
    return U32(p[0]) | (U32(p[1]) << 8) | (U32(p[2]) << 16) | (U32(p[3]) << 24);
}
struct Record {
    U32 type, flags, id;
    Bytes bytes;
};
struct Totals {
    std::uint64_t objects{}, groups{}, expanded{}, inputBytes{}, outputBytes{};
};

template<class Visitor>
bool walk(Bytes region, unsigned depth, Visitor& visit, Totals& stats) {
    if (depth > 32) return false;
    while (!region.empty()) {
        if (region.size() < 24) return false;
        const auto type = word(region, 0);
        const auto n = word(region, 4);
        if (type == tag("GRUP")) {
            // GRUP sizes include the header. Regular records exclude it.
            if (n < 24 || n > region.size()) return false;
            ++stats.groups;
            if (!walk(region.subspan(24, n - 24), depth + 1, visit, stats)) return false;
            region = region.subspan(n);
        } else {
            if (!depth || !type || type == tag("TES4") || n > region.size() - 24) return false;
            ++stats.objects;
            if (!visit(Record{ type, word(region, 8), word(region, 12), region.subspan(24, n) })) return false;
            region = region.subspan(24ULL + n);
        }
    }
    return true;
}

template<class Visitor>
bool scan(Bytes file, Visitor&& visit, Totals& stats) {
    if (file.size() < 24 || word(file, 0) != tag("TES4")) return false;
    const auto n = word(file, 4);
    if (n < 18 || n > file.size() - 24 || word(file, 24) != tag("HEDR") ||
        file[28] != 12 || file[29] != 0 || (word(file, 8) & 0x40000)) return false;
    return walk(file.subspan(24ULL + n), 0, visit, stats);
}

// Only expand a record if a consumer selected it. The returned bytes refer to
// the mapped input or scratch, and do not survive the next use of scratch.
inline bool payload(const Record& r, std::vector<unsigned char>& scratch, Bytes& out, Totals& stats) {
    if ((r.flags & 0x40000) == 0) {
        out = r.bytes;
        return true;
    }
    if (r.bytes.size() < 5 || r.bytes.size() > 4 * 1024 * 1024) return false;
    const auto want = word(r.bytes, 0);
    if (!want || want > 4 * 1024 * 1024 || stats.outputBytes + want > 512ULL * 1024 * 1024) return false;
    scratch.resize(want);
    uLongf dest = want;
    uLong src = static_cast<uLong>(r.bytes.size() - 4);
    if (::uncompress2(scratch.data(), &dest, r.bytes.data() + 4, &src) != Z_OK ||
        dest != want || src != r.bytes.size() - 4) return false;
    ++stats.expanded;
    stats.inputBytes += src;
    stats.outputBytes += dest;
    out = scratch;
    return true;
}

template<class Visitor>
bool fields(Bytes region, Visitor&& visit) {
    while (!region.empty()) {
        if (region.size() < 6) return false;
        auto sig = word(region, 0);
        auto size = U32(region[4]) | (U32(region[5]) << 8);
        if (sig == tag("XXXX")) {
            if (size != 4 || region.size() < 16) return false;
            size = word(region, 6);
            region = region.subspan(10);
            sig = word(region, 0);
            if (sig == tag("XXXX")) return false;
        }
        if (!sig || size > region.size() - 6) return false;
        if (!visit(sig, region.subspan(6, size))) return false;
        region = region.subspan(6ULL + size);
    }
    return true;
}
}  // namespace startup::records
