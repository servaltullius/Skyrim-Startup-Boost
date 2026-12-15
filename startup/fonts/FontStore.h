#pragma once
#include <Windows.h>
#include <bcrypt.h>
#include <intrin.h>
#include <algorithm>
#include <array>
#include <atomic>
#include <chrono>
#include <cstdint>
#include <cstring>
#include <filesystem>
#include <fstream>
#include <map>
#include <span>
#include <stdexcept>
#include <string>
#include <utility>
#include <vector>

namespace StartupFonts {
    using Byte = unsigned char;
    using Bytes = std::vector<Byte>;
    using View = std::span<const Byte>;
    using Key = std::array<Byte, 32>;

    constexpr uint32_t kMagic = 0x314E4653u; // "SFN1"
    constexpr uint32_t kVersion = 1u;
    constexpr size_t kMaxFile = 32u << 20;
    constexpr size_t kMaxTagBytes = 64u << 20;
    constexpr uint32_t kMaxFonts = 256u;
    constexpr uint32_t kMaxTotalGlyphs = 500000u;

    constexpr uint8_t kFlagEligible = 0x01u;
    constexpr uint8_t kFlagHasBounds = 0x02u;

    // Closing the gate and admitting a reader must share one modification order.
    class ActivationGate {
        static constexpr uint64_t kActiveBit = 1ull << 63;
        static constexpr uint64_t kCountMask = kActiveBit - 1;
        std::atomic<uint64_t> state{0};

    public:
        void activate() noexcept { state.fetch_or(kActiveBit, std::memory_order_acq_rel); }
        bool isActive() const noexcept { return (state.load(std::memory_order_acquire) & kActiveBit) != 0; }

        [[nodiscard]] bool tryEnter() noexcept {
            auto current = state.load(std::memory_order_acquire);
            while ((current & kActiveBit) && (current & kCountMask) != kCountMask) {
                if (state.compare_exchange_weak(current, current + 1, std::memory_order_acq_rel,
                                               std::memory_order_acquire)) return true;
            }
            return false;
        }

        void leave() noexcept { state.fetch_sub(1, std::memory_order_acq_rel); }
        void deactivate() noexcept { state.fetch_and(~kActiveBit, std::memory_order_acq_rel); }
        uint64_t inFlightCount() const noexcept { return state.load(std::memory_order_acquire) & kCountMask; }

        [[nodiscard]] bool deactivateAndDrain(uint32_t timeoutMs) noexcept {
            deactivate();
            using Clock = std::chrono::steady_clock;
            const auto deadline = Clock::now() + std::chrono::milliseconds(timeoutMs);
            while (inFlightCount() != 0) {
                if (Clock::now() >= deadline) return false;
                Sleep(1);
            }
            return true;
        }
    };

    class ScopedGateEnter {
        ActivationGate& gate;
        const bool entered;

    public:
        explicit ScopedGateEnter(ActivationGate& g) noexcept : gate(g), entered(g.tryEnter()) {}
        ScopedGateEnter(const ScopedGateEnter&) = delete;
        ScopedGateEnter& operator=(const ScopedGateEnter&) = delete;
        ~ScopedGateEnter() noexcept { if (entered) gate.leave(); }
        explicit operator bool() const noexcept { return entered; }
    };

    // The x64 call sites are 5 or 7 bytes. Preserve the suffix of the exchanged word on both writes.
    class PatchSite {
        using Protect = decltype(&::VirtualProtect);
        using Flush = decltype(&::FlushInstructionCache);
        static constexpr size_t kWidth = sizeof(LONG64);
        void* address{};
        View patch{};
        DWORD origProt{};
        LONG64 original{};
        bool modified{};

        bool exchange(View bytes, Protect protect, Flush flush) noexcept {
            DWORD ignored = 0;
            if (!protect(address, kWidth, PAGE_EXECUTE_READWRITE, &ignored)) return false;
            LONG64 word;
            std::memcpy(&word, address, kWidth);
            std::memcpy(&word, bytes.data(), bytes.size());
            const auto previous = _InterlockedExchange64(static_cast<volatile LONG64*>(address), word);
            if (!modified) {
                original = previous;
                modified = true;
            }
            // Even when protection restoration fails, flush the bytes that were actually written.
            const bool restored = protect(address, kWidth, origProt, &ignored) != FALSE;
            const bool flushed = flush(GetCurrentProcess(), address, kWidth) != FALSE;
            return restored && flushed && std::memcmp(address, &word, kWidth) == 0;
        }

    public:
        PatchSite() = default;
        PatchSite(uintptr_t site, View replacement) noexcept : address(reinterpret_cast<void*>(site)), patch(replacement) {}

        [[nodiscard]] bool install(Protect protect = ::VirtualProtect, Flush flush = ::FlushInstructionCache) noexcept {
            if (modified || patch.empty() || patch.size() >= kWidth) return false;
            MEMORY_BASIC_INFORMATION region{};
            if (VirtualQuery(address, &region, sizeof(region)) != sizeof(region) ||
                region.State != MEM_COMMIT || (region.Protect & (PAGE_GUARD | PAGE_NOACCESS))) return false;
            const auto offset = reinterpret_cast<uintptr_t>(address) - reinterpret_cast<uintptr_t>(region.BaseAddress);
            if (offset > region.RegionSize || region.RegionSize - offset < kWidth) return false;
            origProt = region.Protect;
            return exchange(patch, protect, flush);
        }

        [[nodiscard]] bool rollback() noexcept {
            if (!modified) return true;
            // A later plugin may already own this call. Do not overwrite it.
            if (std::memcmp(address, patch.data(), patch.size()) != 0) return false;
            const View bytes{reinterpret_cast<const Byte*>(&original), patch.size()};
            if (!exchange(bytes, ::VirtualProtect, ::FlushInstructionCache)) return false;
            modified = false;
            return true;
        }
    };

    struct GlyphRecord {
        uint32_t rawLen{};
        uint32_t shapes{};
        uint32_t paths{};
        uint16_t tag{};
        uint8_t flags{};
        uint8_t reserved{};
        uint32_t bounds[4]{};

        bool eligible() const noexcept { return (flags & kFlagEligible) != 0; }
        bool hasBounds() const noexcept { return (flags & kFlagHasBounds) != 0; }
        bool operator==(const GlyphRecord&) const noexcept = default;
    };
    static_assert(sizeof(GlyphRecord) == 32);

    struct FontEntry {
        std::vector<GlyphRecord> glyphs;
        bool operator==(const FontEntry&) const noexcept = default;
    };

    using Cache = std::map<Key, FontEntry>;

    inline void require(bool ok) {
        if (!ok) throw std::runtime_error("invalid font cache data");
    }

    inline Key sha256Chunks(std::initializer_list<View> chunks) {
        BCRYPT_HASH_HANDLE h = nullptr;
        require(BCryptCreateHash(BCRYPT_SHA256_ALG_HANDLE, &h, nullptr, 0, nullptr, 0, 0) == 0);
        struct Guard {
            BCRYPT_HASH_HANDLE handle;
            ~Guard() { if (handle) BCryptDestroyHash(handle); }
        } guard{h};
        for (View v : chunks) {
            if (v.empty()) continue;
            const Byte* p = v.data();
            size_t rem = v.size();
            while (rem > 0) {
                const ULONG step = static_cast<ULONG>(std::min<size_t>(rem, 16u << 20));
                require(BCryptHashData(h, const_cast<Byte*>(p), step, 0) == 0);
                p += step;
                rem -= step;
            }
        }
        Key out{};
        require(BCryptFinishHash(h, out.data(), 32, 0) == 0);
        return out;
    }

    inline Key hashTag(uint32_t tagType, View tagBody) {
        require(!tagBody.empty() && tagBody.size() <= kMaxTagBytes);
        uint8_t prefix[16]{'S', 'F', 'N', 'T', '1', 0, 0, 0};
        const uint32_t len = static_cast<uint32_t>(tagBody.size());
        std::memcpy(prefix + 8, &tagType, 4);
        std::memcpy(prefix + 12, &len, 4);
        return sha256Chunks({View{prefix, sizeof(prefix)}, tagBody});
    }

    inline uint32_t headerWidthForBody(uint32_t rawLen) noexcept {
        // Matches 88270 (FUN_141102360) for styles == 0: local_354 = (rawLen + 1) + 8
        const uint64_t base = static_cast<uint64_t>(rawLen) + 9ull;
        if (base < 0x100ull) return 1u;
        if (base < 0x10000ull) return 2u;
        if (base < 0x1000000ull) return 3u;
        return 4u;
    }

    inline uint32_t trailWidthForCounts(uint32_t shapes, uint32_t paths) noexcept {
        const uint32_t m = std::max(shapes, paths);
        if (m < 0x100u) return 1u;
        if (m < 0x10000u) return 2u;
        if (m < 0x1000000u) return 3u;
        return 4u;
    }

    inline bool buildPackedShape(uint32_t tag, View raw, uint32_t shapes, uint32_t paths, Bytes& out) {
        if (raw.size() > 0x0F000000u) return false;
        const uint32_t rawLen = static_cast<uint32_t>(raw.size());
        const uint32_t hdrW = headerWidthForBody(rawLen);
        const uint32_t trW = trailWidthForCounts(shapes, paths);
        const uint32_t finalLen = 1u + hdrW + rawLen + 2u * trW;
        out.resize(finalLen);
        const uint8_t bTag = (tag > 2u) ? 4u : 0u;
        const uint8_t bHdr = static_cast<uint8_t>(((hdrW - 1u) & 3u) << 3);
        const uint8_t bTr = static_cast<uint8_t>(((trW - 1u) & 3u) << 5);
        out[0] = static_cast<uint8_t>(bTag | bHdr | bTr);
        for (uint32_t i = 0; i < hdrW; ++i) {
            out[1u + i] = static_cast<uint8_t>((finalLen >> (i * 8u)) & 0xFFu);
        }
        if (rawLen > 0) {
            std::memcpy(out.data() + 1u + hdrW, raw.data(), rawLen);
        }
        uint8_t* tail = out.data() + 1u + hdrW + rawLen;
        for (uint32_t i = 0; i < trW; ++i) {
            tail[i] = static_cast<uint8_t>((shapes >> (i * 8u)) & 0xFFu);
        }
        for (uint32_t i = 0; i < trW; ++i) {
            tail[trW + i] = static_cast<uint8_t>((paths >> (i * 8u)) & 0xFFu);
        }
        return true;
    }

    inline bool decodeAndVerifyPackedShape(
        uint32_t tag, View raw, const Byte* origBuf, uint32_t& shapesOut, uint32_t& pathsOut) {
        if (!origBuf || raw.size() > 0x0F000000u) return false;
        const uint32_t rawLen = static_cast<uint32_t>(raw.size());
        const uint8_t b0 = origBuf[0];
        // Styles bits (0..1) must be 0, tag bit (2) must match (tag > 2).
        if ((b0 & 0x03u) != 0u) return false;
        const uint8_t expectTagBit = (tag > 2u) ? 4u : 0u;
        if ((b0 & 0x04u) != expectTagBit) return false;
        const uint32_t hdrW = ((b0 >> 3) & 3u) + 1u;
        const uint32_t trW = ((b0 >> 5) & 3u) + 1u;
        if (hdrW != headerWidthForBody(rawLen)) return false;

        uint32_t origLen = 0;
        for (uint32_t i = 0; i < hdrW; ++i) {
            origLen |= static_cast<uint32_t>(origBuf[1u + i]) << (i * 8u);
        }
        const uint32_t expectLen = 1u + hdrW + rawLen + 2u * trW;
        if (origLen != expectLen) return false;

        uint32_t shapes = 0, paths = 0;
        const Byte* tail = origBuf + 1u + hdrW + rawLen;
        for (uint32_t i = 0; i < trW; ++i) {
            shapes |= static_cast<uint32_t>(tail[i]) << (i * 8u);
            paths |= static_cast<uint32_t>(tail[trW + i]) << (i * 8u);
        }
        if (trailWidthForCounts(shapes, paths) != trW) return false;

        Bytes rebuilt;
        if (!buildPackedShape(tag, raw, shapes, paths, rebuilt)) return false;
        if (rebuilt.size() != expectLen || std::memcmp(rebuilt.data(), origBuf, expectLen) != 0) {
            return false;
        }
        shapesOut = shapes;
        pathsOut = paths;
        return true;
    }

    // Validates that a DefineFont2 (48) or DefineFont3 (75) body (starting right after FontID u16)
    // stays strictly inside [0, body.size()] for every seek and read performed by GFxFontData::Read (88846).
    inline bool validateDefineFontBody(uint32_t tagType, View body, uint32_t* outNumGlyphs = nullptr) noexcept {
        if (tagType != 48u && tagType != 75u) return false;
        const size_t n = body.size();
        if (n < 5) return false;

        auto readU16 = [&](size_t off) noexcept -> uint32_t {
            return static_cast<uint32_t>(body[off]) | (static_cast<uint32_t>(body[off + 1]) << 8);
        };
        auto readU32 = [&](size_t off) noexcept -> uint32_t {
            return static_cast<uint32_t>(body[off]) |
                   (static_cast<uint32_t>(body[off + 1]) << 8) |
                   (static_cast<uint32_t>(body[off + 2]) << 16) |
                   (static_cast<uint32_t>(body[off + 3]) << 24);
        };

        const uint8_t flags = body[0];
        const bool hasLayout = (flags & 0x80u) != 0;
        const bool wideOffsets = (flags & 0x08u) != 0;
        const bool wideCodes = (flags & 0x04u) != 0;
        // body[1] = language code
        const uint8_t nameLen = body[2];
        size_t pos = 3u + static_cast<size_t>(nameLen);
        if (pos + 2u > n) return false;

        const uint32_t numGlyphs = readU16(pos);
        pos += 2u;
        if (outNumGlyphs) *outNumGlyphs = numGlyphs;

        const size_t offsetBase = pos;
        const size_t offStep = wideOffsets ? 4u : 2u;
        if (numGlyphs > 0) {
            if (pos + offStep > n) return false;
            const uint32_t firstOffset = wideOffsets ? readU32(pos) : readU16(pos);
            if (firstOffset == 0) {
                // For a font without shapes, 88846 reads only the zero and codeTableOffset.
                pos += offStep;
                if (pos + offStep > n) return false;
                const uint32_t codeOff = wideOffsets ? readU32(pos) : readU16(pos);
                const uint64_t codePos = static_cast<uint64_t>(offsetBase) + static_cast<uint64_t>(codeOff);
                if (codeOff < 2u * offStep || codePos > n) return false;
                pos = static_cast<size_t>(codePos);
            } else {
                const size_t offTableCount = static_cast<size_t>(numGlyphs) + 1u;
                if (offTableCount > (n - pos) / offStep) return false;
                const uint64_t minGlyphOff = static_cast<uint64_t>(offTableCount) * offStep;
                if (firstOffset < minGlyphOff) return false; // glyph offset points inside offset table
                uint32_t prev = firstOffset;
                for (uint32_t i = 0; i < numGlyphs; ++i) {
                    const uint32_t cur = wideOffsets ? readU32(pos + i * offStep) : readU16(pos + i * offStep);
                    if (cur < prev) return false; // non-monotonic offsets
                    const uint64_t absPos = static_cast<uint64_t>(offsetBase) + static_cast<uint64_t>(cur);
                    if (absPos > n) return false;
                    prev = cur;
                }
                const uint32_t codeOff = wideOffsets ? readU32(pos + numGlyphs * offStep)
                                                     : readU16(pos + numGlyphs * offStep);
                if (codeOff < prev) return false;
                const uint64_t codePos = static_cast<uint64_t>(offsetBase) + static_cast<uint64_t>(codeOff);
                if (codePos > n) return false;
                pos = static_cast<size_t>(codePos);
            }
        } else {
            // numGlyphs == 0: 88846 still reads 1 codeTableOffset (2 or 4 bytes).
            if (pos + offStep > n) return false;
            const uint32_t codeOff = wideOffsets ? readU32(pos) : readU16(pos);
            const uint64_t codePos = static_cast<uint64_t>(offsetBase) + static_cast<uint64_t>(codeOff);
            if (codePos != pos + offStep || codePos > n) return false;
            pos = static_cast<size_t>(codePos);
        }
        // CodeTable: numGlyphs * (wideCodes ? 2 : 1)
        const size_t codeStep = wideCodes ? 2u : 1u;
        if (static_cast<size_t>(numGlyphs) > (n - pos) / codeStep) return false;
        pos += static_cast<size_t>(numGlyphs) * codeStep;

        if (hasLayout) {
            // Ascent (2) + Descent (2) + Leading (2)
            if (pos + 6u > n) return false;
            pos += 6u;
            // AdvanceTable: numGlyphs * 2
            if (static_cast<size_t>(numGlyphs) > (n - pos) / 2u) return false;
            pos += static_cast<size_t>(numGlyphs) * 2u;
            // BoundsTable: numGlyphs SWF RECT records (each byte-aligned: 5 bits nbits + 4*nbits bits)
            for (uint32_t i = 0; i < numGlyphs; ++i) {
                if (pos >= n) return false;
                const uint32_t nbits = static_cast<uint32_t>(body[pos] >> 3);
                const size_t rectBytes = (5u + 4u * nbits + 7u) / 8u;
                if (rectBytes > n - pos) return false;
                pos += rectBytes;
            }
            // KerningCount (2) — reject any truncated kerning table (including whole-record truncation).
            if (pos + 2u > n) return false;
            const uint32_t kernCount = readU16(pos);
            pos += 2u;
            const size_t kernStep = wideCodes ? 6u : 4u;
            if (static_cast<size_t>(kernCount) > (n - pos) / kernStep) return false;
            pos += static_cast<size_t>(kernCount) * kernStep;
        }
        return pos <= n;
    }

    inline bool canPeekInBuffer(const Byte* bufPtr, uint32_t bufPos, uint32_t dataSize, uint32_t tagRem) noexcept {
        return bufPtr && bufPos <= dataSize && tagRem <= dataSize - bufPos;
    }

    inline bool canSafelyRewindInMemory(int32_t origPos, uint32_t tagRem, int32_t filePos, uint32_t dataSize) noexcept {
        // Stream_ReadBytes clears both cursor and size on the last byte.
        const int64_t bufStart = static_cast<int64_t>(filePos) - dataSize;
        return bufStart >= 0 && origPos >= bufStart && static_cast<int64_t>(origPos) + tagRem < filePos;
    }

    enum class FontReadPlan { fallback, buffered, file };

    inline FontReadPlan planFontRead(uint32_t tagType, uint32_t tagRem, int32_t origPos, bool hasFile,
                                     const Byte* bufPtr, uint32_t bufPos, uint32_t dataSize, int32_t filePos,
                                     uint32_t& expectedGlyphs) noexcept {
        const int64_t bufStart = static_cast<int64_t>(filePos) - dataSize;
        if (bufStart < 0 || bufStart + bufPos != origPos || bufPos > dataSize || (!bufPtr && bufPos < dataSize)) {
            return FontReadPlan::fallback;
        }
        if (!canPeekInBuffer(bufPtr, bufPos, dataSize, tagRem)) {
            return hasFile ? FontReadPlan::file : FontReadPlan::fallback;
        }
        return validateDefineFontBody(tagType, View{bufPtr + bufPos, tagRem}, &expectedGlyphs)
                   ? FontReadPlan::buffered : FontReadPlan::fallback;
    }

    inline Bytes encode(const Cache& entries) {
        require(!entries.empty() && entries.size() <= kMaxFonts);
        uint64_t totalGlyphs = 0;
        for (const auto& [k, e] : entries) {
            require(e.glyphs.size() <= kMaxTotalGlyphs);
            totalGlyphs += e.glyphs.size();
            require(totalGlyphs <= kMaxTotalGlyphs);
        }
        const size_t totalBytes = 12u + entries.size() * 36u + static_cast<size_t>(totalGlyphs) * sizeof(GlyphRecord) + 32u;
        require(totalBytes <= kMaxFile);

        Bytes out;
        out.reserve(totalBytes);
        auto push = [&](const void* src, size_t n) {
            const auto* p = static_cast<const Byte*>(src);
            out.insert(out.end(), p, p + n);
        };
        auto u32 = [&](uint32_t v) { push(&v, 4); };

        u32(kMagic);
        u32(kVersion);
        u32(static_cast<uint32_t>(entries.size()));
        for (const auto& [key, entry] : entries) {
            push(key.data(), key.size());
            u32(static_cast<uint32_t>(entry.glyphs.size()));
            if (!entry.glyphs.empty()) {
                push(entry.glyphs.data(), entry.glyphs.size() * sizeof(GlyphRecord));
            }
        }
        const Key sum = sha256Chunks({View{out.data(), out.size()}});
        push(sum.data(), sum.size());
        require(out.size() == totalBytes);
        return out;
    }

    inline Cache decode(View data) {
        require(data.size() >= 44u && data.size() <= kMaxFile);
        const View payload = data.first(data.size() - 32u);
        const Key sum = sha256Chunks({payload});
        require(std::memcmp(sum.data(), data.last(32u).data(), 32u) == 0);

        size_t pos = 0;
        auto take = [&](size_t n) -> View {
            require(n <= payload.size() - pos);
            View v = payload.subspan(pos, n);
            pos += n;
            return v;
        };
        auto u32 = [&]() -> uint32_t {
            uint32_t v = 0;
            std::memcpy(&v, take(4).data(), 4);
            return v;
        };

        require(u32() == kMagic);
        require(u32() == kVersion);
        const uint32_t fontCount = u32();
        require(fontCount > 0 && fontCount <= kMaxFonts);

        Cache out;
        uint64_t totalGlyphs = 0;
        for (uint32_t i = 0; i < fontCount; ++i) {
            Key k{};
            std::memcpy(k.data(), take(32).data(), 32);
            const uint32_t glyphCount = u32();
            require(glyphCount <= kMaxTotalGlyphs);
            totalGlyphs += glyphCount;
            require(totalGlyphs <= kMaxTotalGlyphs);
            const size_t bytesNeeded = static_cast<size_t>(glyphCount) * sizeof(GlyphRecord);
            View rawRecs = take(bytesNeeded);
            FontEntry entry;
            entry.glyphs.resize(glyphCount);
            if (bytesNeeded > 0) {
                std::memcpy(entry.glyphs.data(), rawRecs.data(), bytesNeeded);
            }
            for (const auto& rec : entry.glyphs) {
                require((rec.flags & ~(kFlagEligible | kFlagHasBounds)) == 0 && rec.reserved == 0);
            }
            require(out.emplace(k, std::move(entry)).second);
        }
        require(pos == payload.size());
        return out;
    }

    inline Bytes readFile(const std::filesystem::path& path) {
        std::ifstream f(path, std::ios::binary | std::ios::ate);
        require(bool(f));
        const auto sz = f.tellg();
        require(sz > 0 && sz <= static_cast<std::streamoff>(kMaxFile));
        Bytes buf(static_cast<size_t>(sz));
        require(bool(f.seekg(0).read(reinterpret_cast<char*>(buf.data()), static_cast<std::streamsize>(buf.size()))));
        return buf;
    }

    // A short sibling name also fits when the cache path is close to MAX_PATH.
    inline std::filesystem::path cacheSibling(const std::filesystem::path& parent) {
        static volatile LONG64 sequence = 0;
        const auto tick = GetTickCount64();
        const uint32_t seed = GetCurrentProcessId() ^ static_cast<uint32_t>(tick) ^ static_cast<uint32_t>(tick >> 32);
        constexpr wchar_t hex[] = L"0123456789abcdef";
        const auto n = static_cast<uint32_t>(InterlockedIncrement64(&sequence));
        const uint32_t tag = (seed ^ (n * 2654435761u)) & 0xFFFFu;
        const wchar_t leaf[6] = {L'~', hex[(tag >> 12) & 15], hex[(tag >> 8) & 15], hex[(tag >> 4) & 15], hex[tag & 15], L'\0'};
        return parent / leaf;
    }

    inline bool commit(const std::filesystem::path& path, const Cache& entries) {
        const Bytes bytes = encode(entries);
        const auto parent = path.parent_path();
        std::filesystem::path temp;
        HANDLE h = INVALID_HANDLE_VALUE;
        for (int attempt = 0; attempt < 64; ++attempt) {
            temp = cacheSibling(parent);
            h = CreateFileW(temp.c_str(), GENERIC_WRITE, 0, nullptr, CREATE_NEW, FILE_ATTRIBUTE_NORMAL, nullptr);
            if (h != INVALID_HANDLE_VALUE) break;
            if (GetLastError() != ERROR_FILE_EXISTS) return false;
        }
        if (h == INVALID_HANDLE_VALUE) return false;
        DWORD done = 0;
        const bool ok = WriteFile(h, bytes.data(), static_cast<DWORD>(bytes.size()), &done, nullptr) &&
                        done == bytes.size();
        const bool closed = CloseHandle(h) != FALSE;
        if (ok && closed && MoveFileExW(temp.c_str(), path.c_str(), MOVEFILE_REPLACE_EXISTING) != FALSE) {
            return true;
        }
        DeleteFileW(temp.c_str());
        return false;
    }

    struct InvalidateResult {
        bool committed{};
        bool staleCleared{};
        uint64_t diskBytes{};
    };

    inline InvalidateResult invalidateAndPersist(const std::filesystem::path& cachePath, const Cache& remaining) noexcept {
        if (!remaining.empty()) {
            try {
                if (commit(cachePath, remaining)) {
                    std::error_code ec;
                    const auto bytes = std::filesystem::file_size(cachePath, ec);
                    return {true, true, ec ? 0u : bytes};
                }
            } catch (...) {
                // Encoding and allocation failures must also invalidate the old file.
            }
        }
        if (DeleteFileW(cachePath.c_str()) || GetLastError() == ERROR_FILE_NOT_FOUND) {
            return {false, true, 0};
        }

        // A directory can be renamed by MoveFileExW. Never quarantine a directory in place of a cache.
        const DWORD attrs = GetFileAttributesW(cachePath.c_str());
        if (attrs == INVALID_FILE_ATTRIBUTES) return {false, GetLastError() == ERROR_FILE_NOT_FOUND, 0};
        if (attrs & (FILE_ATTRIBUTE_DIRECTORY | FILE_ATTRIBUTE_REPARSE_POINT)) return {};
        try {
            const auto parent = cachePath.parent_path();
            for (int attempt = 0; attempt < 64; ++attempt) {
                auto quarantine = cacheSibling(parent);
                quarantine += L".bad";
                if (MoveFileExW(cachePath.c_str(), quarantine.c_str(), 0)) {
                    const bool gone = GetFileAttributesW(cachePath.c_str()) == INVALID_FILE_ATTRIBUTES &&
                                      GetLastError() == ERROR_FILE_NOT_FOUND;
                    return {false, gone, 0};
                }
                const DWORD error = GetLastError();
                if (error != ERROR_ALREADY_EXISTS && error != ERROR_FILE_EXISTS) break;
            }
        } catch (...) {
            return {};
        }
        return {};
    }
}
