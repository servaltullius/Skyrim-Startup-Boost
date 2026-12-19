#include <SKSE/SKSE.h>
#include "FontStore.h"
#ifdef STARTUP_SUITE_MODULE
#include "../suite/SuiteModules.h"
#endif
#include <ShlObj.h>
#include <atomic>
#include <chrono>
#include <cstring>
#include <memory>
#include <mutex>

namespace {
    using namespace StartupFonts;
    using Bus = SKSE::MessagingInterface;
    using Clock = std::chrono::steady_clock;
    using Path = std::filesystem::path;

    constexpr char kPlugin[] = "StartupFontCache";
    constexpr auto kRuntime = SKSE::RUNTIME_SSE_1_6_1170;
    constexpr REL::Version kPluginVersion{1, 0, 0, 0};

    struct GFxTagInfo {
        uint32_t type;
        uint32_t tagOffset;
        uint32_t tagLength;
        uint32_t tagDataOffset;
    };
    static_assert(sizeof(GFxTagInfo) == 16);

    using FontReadFn = void (*)(void* fontData, void* loadProcess, GFxTagInfo* tagInfo);
    using ShapeReadWrapFn = void (*)(void* shape, void* loadProcess, uint32_t tag, uint32_t len, uint8_t styles, void* pool);
    using ComputeBoundFn = void (*)(void* shape, float* outRect);
    using StreamReadBytesFn = uint64_t (*)(void* stream, void* dst, uint32_t len);
    using StreamSetPosFn = void (*)(void* stream, int32_t pos);
    using InMemStreamCtorFn = void* (*)(void* streamMem, const void* buf, uint32_t len, void* heap, void* log, void* parseCtrl);
    using StreamDtorFn = void (*)(void* streamMem);
    using PathAllocFn = Byte* (*)(void* pathAlloc, uint32_t size, uint32_t reserve);
    using PathShrinkFn = uint64_t (*)(void* pathAlloc, Byte* buf, uint32_t oldSize, uint32_t newSize);

    template <class T>
    inline T readField(const void* p, size_t off) noexcept {
        T v{};
        std::memcpy(&v, static_cast<const Byte*>(p) + off, sizeof(T));
        return v;
    }

    template <class T>
    inline void writeField(void* p, size_t off, T v) noexcept {
        std::memcpy(static_cast<Byte*>(p) + off, &v, sizeof(T));
    }

    inline int32_t streamPos(const void* stream) noexcept {
        const int32_t filePos = readField<int32_t>(stream, 0x54);
        const uint32_t dataSize = readField<uint32_t>(stream, 0x50);
        const uint32_t pos = readField<uint32_t>(stream, 0x4c);
        const int64_t absolute = static_cast<int64_t>(filePos) - dataSize + pos;
        return absolute >= 0 && absolute <= INT32_MAX ? static_cast<int32_t>(absolute) : -1;
    }

    inline uint64_t fnv1a(View data) noexcept {
        uint64_t h = 0xcbf29ce484222325ull;
        for (Byte c : data) h = (h ^ c) * 0x100000001b3ull;
        return h;
    }

    struct ActiveFontCtx {
        void* loadProcess{};
        void* tagStream{};
        const Byte* tagData{};
        uint32_t tagSize{};
        bool isHit{};
        bool auditAll{};
        bool aborted{};
        bool fontMismatch{};
        const FontEntry* cached{};
        FontEntry learning;
        uint32_t glyphIndex{};
        void* lastShape{};
        uint32_t lastIdx{UINT32_MAX};
        bool lastHit{};
        uint32_t expectedGlyphs{};
    };

    thread_local ActiveFontCtx* tlsCtx = nullptr;

    struct Session {
        FontReadFn origFontRead{};
        ShapeReadWrapFn origShapeRead{};
        StreamReadBytesFn streamReadBytes{};
        StreamSetPosFn streamSetPos{};
        InMemStreamCtorFn inMemStreamCtor{};
        StreamDtorFn streamDtor{};
        PathAllocFn pathAlloc{};
        PathShrinkFn pathShrink{};

        DWORD mainTid{};
        uint32_t error{};
        bool installed{};
        // PatchSite borrows its replacement bytes through the late conflict check.
        Byte patchFont[5]{}, patchShape[5]{}, patchBound[7]{};
        std::array<PatchSite, 3> sites{};
        bool auditMode{};
        bool cacheLoaded{};
        bool dirty{};
        bool invalidated{};
        bool finished{};
        Path cachePath;
        Cache store;
        std::mutex storeMu;

        ActivationGate gate;
        std::atomic<uint64_t> otherCalls{0};
        std::atomic<uint64_t> ioErrors{0};

        // Main-thread counters are read on kDataLoaded only after the gate has drained.
        uint64_t fontsHit{}, fontsMiss{}, fontsFallback{};
        uint64_t glyphsHit{}, glyphsMiss{}, glyphsFallback{};
        uint64_t boundsHit{}, boundsMiss{};
        uint64_t selfVerified{}, selfRejected{};
        uint64_t auditMatched{}, auditMismatch{};
        uint64_t totalUs{}, readUs{}, hashUs{};
        uint64_t loadedFonts{}, writtenFonts{}, diskBytes{};
    };

    Session* session = nullptr;

    Path archivePath() {
        PWSTR raw = nullptr;
        const HRESULT hr = SHGetKnownFolderPath(FOLDERID_LocalAppData, 0, nullptr, &raw);
        std::unique_ptr<wchar_t, decltype(&CoTaskMemFree)> local(raw, &CoTaskMemFree);
        require(SUCCEEDED(hr) && raw);
        Path folder(raw);
        require(folder.is_absolute() && std::filesystem::is_directory(folder));
        for (const auto& part : folder) {
            require(_wcsicmp(part.c_str(), L"Data") != 0 && _wcsicmp(part.c_str(), L"overwrite") != 0);
        }
        auto plain = [](const Path& p, bool dir) {
            const DWORD attr = GetFileAttributesW(p.c_str());
            require(attr != INVALID_FILE_ATTRIBUTES && !(attr & FILE_ATTRIBUTE_REPARSE_POINT) &&
                    bool(attr & FILE_ATTRIBUTE_DIRECTORY) == dir);
        };
        for (auto p = folder; p.has_relative_path(); p = p.parent_path()) plain(p, true);
        for (const auto* sub : {L"SkyrimStartup", L"FontCache"}) {
            folder /= sub;
            std::filesystem::create_directory(folder);
            plain(folder, true);
        }
        Path file = folder / L"fonts-v1.bin";
#ifdef STARTUP_UNIVERSAL
        if (REL::Module::get().version() == SKSE::RUNTIME_SSE_1_5_97) file = folder / L"fonts-se1597-v1.bin";
#endif
#ifdef STARTUP_RUNTIME_170104
        if (REL::Module::get().version() == SKSE::RUNTIME_SSE_1_7_104) file = folder / L"fonts-170104-v1.bin";
#endif
        if (std::filesystem::exists(file)) plain(file, false);
        return file;
    }

    bool auditSwitchPresent() noexcept {
#ifdef STARTUP_SUITE_MODULE
        return startup::suite::settings().audit(startup::suite::Module::FontCache);
#else
        const DWORD attr = GetFileAttributesW(L"Data\\SKSE\\Plugins\\StartupFontCache.audit");
        return attr != INVALID_FILE_ATTRIBUTES &&
               !(attr & (FILE_ATTRIBUTE_DIRECTORY | FILE_ATTRIBUTE_REPARSE_POINT));
#endif
    }

    inline void callOrigBound(void* shape, float* outRect) {
        auto** vt = *reinterpret_cast<void***>(shape);
        reinterpret_cast<ComputeBoundFn>(vt[5])(shape, outRect);
    }

    void onComputeBound(void* shape, float* outRect) {
        // Reproduce the displaced MOVUPS that zeroed the 16-byte output rectangle.
        std::memset(outRect, 0, 16);
        auto* s = session;
        if (!s) {
            callOrigBound(shape, outRect);
            return;
        }
        if (GetCurrentThreadId() != s->mainTid) {
            if (s->gate.isActive()) {
                s->otherCalls.fetch_add(1, std::memory_order_relaxed);
            }
            callOrigBound(shape, outRect);
            return;
        }
        ActiveFontCtx* ctx = tlsCtx;
        if (!ctx || !shape || shape != ctx->lastShape || ctx->lastIdx == UINT32_MAX) {
            callOrigBound(shape, outRect);
            return;
        }
        const uint32_t idx = ctx->lastIdx;
        if (ctx->isHit && ctx->cached && idx < ctx->cached->glyphs.size()) {
            const auto& rec = ctx->cached->glyphs[idx];
            if (ctx->lastHit && !ctx->auditAll && rec.hasBounds()) {
                std::memcpy(outRect, rec.bounds, 16);
                ++s->boundsHit;
                return;
            }
            callOrigBound(shape, outRect);
            ++s->boundsMiss;
            if (ctx->auditAll && rec.hasBounds()) {
                if (std::memcmp(rec.bounds, outRect, 16) == 0) {
                    ++s->auditMatched;
                } else {
                    ++s->auditMismatch;
                    ctx->fontMismatch = true;
                }
            }
            return;
        }
        callOrigBound(shape, outRect);
        ++s->boundsMiss;
        if (!ctx->isHit && !ctx->aborted && idx < ctx->learning.glyphs.size()) {
            auto& rec = ctx->learning.glyphs[idx];
            std::memcpy(rec.bounds, outRect, 16);
            rec.flags |= kFlagHasBounds;
        }
    }

    void onShapeRead(void* shape, void* loadProcess, uint32_t tag, uint32_t len, uint8_t styles, void* pool) {
        auto* s = session;
        if (!s) {
            return;
        }
        if (GetCurrentThreadId() != s->mainTid) {
            if (s->gate.isActive()) {
                s->otherCalls.fetch_add(1, std::memory_order_relaxed);
            }
            s->origShapeRead(shape, loadProcess, tag, len, styles, pool);
            return;
        }
        ActiveFontCtx* ctx = tlsCtx;
        if (!ctx || loadProcess != ctx->loadProcess) {
            s->origShapeRead(shape, loadProcess, tag, len, styles, pool);
            return;
        }

        const uint32_t idx = ctx->glyphIndex++;
        ctx->lastShape = shape;
        ctx->lastIdx = idx;
        ctx->lastHit = false;

        // Fast path on cache HIT (non-audit)
        if (ctx->isHit && !ctx->auditAll && ctx->cached && idx < ctx->cached->glyphs.size() &&
            shape != nullptr && styles == 0 && pool == nullptr &&
            readField<const void*>(shape, 0x40) == nullptr) {
            const auto& rec = ctx->cached->glyphs[idx];
            if (rec.eligible() && rec.rawLen == len && rec.tag == tag && len <= 0x0F000000u) {
                const int32_t pos = streamPos(ctx->tagStream);
                if (pos >= 0 && static_cast<uint64_t>(pos) + static_cast<uint64_t>(len) <= ctx->tagSize) {
                    const auto movieDef = readField<uintptr_t>(loadProcess, 0x38);
                    void* alloc = movieDef ? readField<void*>(reinterpret_cast<const void*>(movieDef), 0x30) : nullptr;
                    if (alloc) {
                        const uint32_t hdrW = headerWidthForBody(len);
                        const uint32_t allocSize = len + 9u + hdrW;
                        Byte* buf = s->pathAlloc(alloc, allocSize, allocSize);
                        if (buf) {
                            const uint32_t trW = trailWidthForCounts(rec.shapes, rec.paths);
                            const uint32_t finalLen = 1u + hdrW + len + 2u * trW;
                            const uint8_t bTag = (tag > 2u) ? 4u : 0u;
                            const uint8_t bHdr = static_cast<uint8_t>(((hdrW - 1u) & 3u) << 3);
                            const uint8_t bTr = static_cast<uint8_t>(((trW - 1u) & 3u) << 5);
                            writeField<uint8_t>(ctx->tagStream, 0x29, 0);
                            s->streamReadBytes(ctx->tagStream, buf + 1u + hdrW, len);
                            if (tag == 0x4bu) {
                                const uint8_t f = readField<uint8_t>(shape, 0x38);
                                writeField<uint8_t>(shape, 0x38, static_cast<uint8_t>(f | 2u));
                            }
                            Byte* tail = buf + 1u + hdrW + len;
                            for (uint32_t i = 0; i < trW; ++i) {
                                tail[i] = static_cast<Byte>((rec.shapes >> (i * 8u)) & 0xFFu);
                                tail[trW + i] = static_cast<Byte>((rec.paths >> (i * 8u)) & 0xFFu);
                            }
                            if (finalLen < allocSize) {
                                s->pathShrink(alloc, buf, allocSize, finalLen);
                            }
                            buf[0] = static_cast<Byte>(bTag | bHdr | bTr);
                            for (uint32_t i = 0; i < hdrW; ++i) {
                                buf[1u + i] = static_cast<Byte>((finalLen >> (i * 8u)) & 0xFFu);
                            }
                            writeField<Byte*>(shape, 0x40, buf);
                            const uint8_t f2 = readField<uint8_t>(shape, 0x38);
                            writeField<uint8_t>(shape, 0x38, static_cast<uint8_t>(f2 & 0xFEu));
                            ctx->lastHit = true;
                            ++s->glyphsHit;
                            return;
                        }
                    }
                }
            }
        }

        // Original path (MISS learning, fallback glyph, or audit mode)
        const int32_t posBefore = streamPos(ctx->tagStream);
        writeField<void*>(loadProcess, 0x3e8, ctx->tagStream);
        s->origShapeRead(shape, loadProcess, tag, len, styles, pool);
        // 88270 clears loadProcess+0x3e8 on exit; restore altStream immediately.
        writeField<void*>(loadProcess, 0x3e8, ctx->tagStream);
        const int32_t posAfter = streamPos(ctx->tagStream);

        const Byte* origBuf = shape ? readField<const Byte*>(shape, 0x40) : nullptr;
        const uint8_t origFlags = shape ? readField<uint8_t>(shape, 0x38) : 0xFFu;
        const uint8_t expectFlags = (tag == 0x4bu) ? 2u : 0u;

        bool verified = false;
        uint32_t shapesCnt = 0, pathsCnt = 0;
        if (origBuf && styles == 0 && pool == nullptr && origFlags == expectFlags &&
            posBefore >= 0 && posAfter == posBefore + static_cast<int32_t>(len) &&
            static_cast<uint64_t>(posBefore) + static_cast<uint64_t>(len) <= ctx->tagSize) {
            try {
                const View rawView{ctx->tagData + static_cast<size_t>(posBefore), len};
                verified = decodeAndVerifyPackedShape(tag, rawView, origBuf, shapesCnt, pathsCnt);
            } catch (...) {
                verified = false;
            }
        }

        if (ctx->isHit) {
            if (ctx->auditAll && ctx->cached && idx < ctx->cached->glyphs.size()) {
                const auto& rec = ctx->cached->glyphs[idx];
                if (rec.eligible()) {
                    if (verified && rec.rawLen == len && rec.tag == tag &&
                        rec.shapes == shapesCnt && rec.paths == pathsCnt) {
                        ++s->auditMatched;
                    } else {
                        ++s->auditMismatch;
                        ctx->fontMismatch = true;
                    }
                } else {
                    ++s->glyphsFallback;
                }
            } else {
                ++s->glyphsFallback;
            }
            return;
        }

        // MISS learning
        ++s->glyphsMiss;
        if (!ctx->aborted && idx < ctx->learning.glyphs.size()) {
            auto& rec = ctx->learning.glyphs[idx];
            rec.rawLen = len;
            rec.tag = static_cast<uint16_t>(tag);
            if (verified) {
                rec.shapes = shapesCnt;
                rec.paths = pathsCnt;
                rec.flags = kFlagEligible;
                ++s->selfVerified;
            } else {
                rec.flags = 0;
                ++s->selfRejected;
            }
        } else {
            ctx->aborted = true;
        }
    }

    void onFontDataRead(void* fontData, void* loadProcess, GFxTagInfo* tagInfo) {
        auto* s = session;
        if (!s) {
            return;
        }
        if (GetCurrentThreadId() != s->mainTid) {
            if (s->gate.isActive()) {
                s->otherCalls.fetch_add(1, std::memory_order_relaxed);
            }
            s->origFontRead(fontData, loadProcess, tagInfo);
            return;
        }
        ScopedGateEnter entry{s->gate};
        if (!entry) {
            s->origFontRead(fontData, loadProcess, tagInfo);
            return;
        }
        if (tlsCtx != nullptr || !fontData || !loadProcess || !tagInfo ||
            (tagInfo->type != 48u && tagInfo->type != 75u) ||
            readField<void*>(loadProcess, 0x3e8) != nullptr) {
            s->origFontRead(fontData, loadProcess, tagInfo);
            return;
        }

        void* origStream = static_cast<Byte*>(loadProcess) + 0x48;
        // Skip debug outline logging mode (parseFlags & 0x10).
        if ((readField<uint32_t>(origStream, 0x18) & 0x10u) != 0u) {
            ++s->fontsFallback;
            s->origFontRead(fontData, loadProcess, tagInfo);
            return;
        }

        const int32_t origPos = streamPos(origStream);
        const uint64_t tagEnd64 = static_cast<uint64_t>(tagInfo->tagDataOffset) + static_cast<uint64_t>(tagInfo->tagLength);
        if (origPos < 0 || static_cast<uint64_t>(origPos) < tagInfo->tagDataOffset ||
            static_cast<uint64_t>(origPos) > tagEnd64) {
            ++s->fontsFallback;
            s->origFontRead(fontData, loadProcess, tagInfo);
            return;
        }
        const uint64_t tagRem64 = tagEnd64 - static_cast<uint64_t>(origPos);
        if (tagRem64 == 0 || tagRem64 > kMaxTagBytes) {
            ++s->fontsFallback;
            s->origFontRead(fontData, loadProcess, tagInfo);
            return;
        }
        const uint32_t tagRem = static_cast<uint32_t>(tagRem64);

        const auto movieDef = readField<uintptr_t>(loadProcess, 0x38);
        void* heap = movieDef ? readField<void*>(reinterpret_cast<const void*>(movieDef), 0x38) : nullptr;
        void* origFile = readField<void*>(origStream, 0x20);
        const auto* bufPtr = readField<const Byte*>(origStream, 0x60);
        const uint32_t bufPos = readField<uint32_t>(origStream, 0x4c);
        const uint32_t dataSize = readField<uint32_t>(origStream, 0x50);
        const int32_t filePos = readField<int32_t>(origStream, 0x54);
        const auto tTotal0 = Clock::now();
        uint32_t expectedGlyphs = 0;
        // Validate contiguous tags before even clearing the original bit cursor.
        const auto plan = heap ? planFontRead(tagInfo->type, tagRem, origPos, origFile != nullptr,
                                              bufPtr, bufPos, dataSize, filePos, expectedGlyphs)
                               : FontReadPlan::fallback;
        if (plan == FontReadPlan::fallback) {
            ++s->fontsFallback;
            s->origFontRead(fontData, loadProcess, tagInfo);
            return;
        }

        Bytes tagBuf;
        try {
            tagBuf.resize(tagRem);
        } catch (...) {
            ++s->fontsFallback;
            s->origFontRead(fontData, loadProcess, tagInfo);
            return;
        }

        const auto tRead0 = Clock::now();
        const auto bitPos = readField<uint8_t>(origStream, 0x29);
        writeField<uint8_t>(origStream, 0x29, 0);
        const uint64_t got = s->streamReadBytes(origStream, tagBuf.data(), tagRem);
        s->readUs += static_cast<uint64_t>(std::chrono::duration_cast<std::chrono::microseconds>(
            Clock::now() - tRead0).count());

        if (got != tagRem ||
            (plan == FontReadPlan::file && !validateDefineFontBody(tagInfo->type, tagBuf, &expectedGlyphs))) {
            ++s->fontsFallback;
            if (origFile) {
                s->streamSetPos(origStream, origPos);
            } else if (got < tagRem && readField<const Byte*>(origStream, 0x60) == bufPtr &&
                       readField<int32_t>(origStream, 0x54) == filePos &&
                       readField<uint32_t>(origStream, 0x50) == dataSize &&
                       canSafelyRewindInMemory(origPos, static_cast<uint32_t>(got), filePos, dataSize)) {
                // A short read in the same buffer needs only a cursor reset. Never seek a null GFile.
                writeField<uint32_t>(origStream, 0x4c, bufPos);
            }
            if (streamPos(origStream) == origPos) {
                writeField<uint8_t>(origStream, 0x29, bitPos);
                s->origFontRead(fontData, loadProcess, tagInfo);
            } else {
                s->ioErrors.fetch_add(1, std::memory_order_relaxed);
                SKSE::log::warn("StartupFontCache rewind failed (got={} tagRem={} origPos={} curPos={})",
                                got, tagRem, origPos, streamPos(origStream));
            }
            return;
        }

        const auto tHash0 = Clock::now();
        Key key{};
        bool hashOk = false;
        try {
            key = hashTag(tagInfo->type, tagBuf);
            hashOk = true;
        } catch (...) {
            hashOk = false;
        }
        s->hashUs += static_cast<uint64_t>(std::chrono::duration_cast<std::chrono::microseconds>(
            Clock::now() - tHash0).count());

        void* origLog = readField<void*>(origStream, 0x08);
        void* origParseCtrl = readField<void*>(origStream, 0x10);

        alignas(16) Byte streamMem[0x280]{};
        s->inMemStreamCtor(streamMem, tagBuf.data(), tagRem, heap, origLog, origParseCtrl);
        // Immediately guard streamMem destruction before any potentially throwing allocation.
        struct MemStreamGuard {
            Byte* sm;
            StreamDtorFn dtor;
            ~MemStreamGuard() noexcept {
                dtor(sm);
            }
        } streamGuard{streamMem, s->streamDtor};

        // Set tagStack[0] = tagRem, tagStackEntryCount = 1 so GetTagEnd(1410524c0) returns tagRem.
        writeField<int32_t>(streamMem, 0x40, static_cast<int32_t>(tagRem));
        writeField<int32_t>(streamMem, 0x48, 1);

        GFxTagInfo copyTag = *tagInfo;
        copyTag.tagDataOffset = 0;
        copyTag.tagLength = tagRem;

        ActiveFontCtx ctx;
        ctx.loadProcess = loadProcess;
        ctx.tagStream = streamMem;
        ctx.tagData = tagBuf.data();
        ctx.tagSize = tagRem;
        ctx.auditAll = s->auditMode;
        ctx.expectedGlyphs = expectedGlyphs;

        if (hashOk) {
            try {
                std::lock_guard<std::mutex> lock(s->storeMu);
                auto it = s->store.find(key);
                if (it != s->store.end() && it->second.glyphs.size() == expectedGlyphs) {
                    ctx.isHit = true;
                    ctx.cached = &it->second;
                    ++s->fontsHit;
                } else {
                    ctx.isHit = false;
                    ctx.learning.glyphs.resize(expectedGlyphs);
                    ++s->fontsMiss;
                }
            } catch (...) {
                ctx.isHit = false;
                ctx.cached = nullptr;
                ctx.aborted = true;
                ++s->fontsFallback;
            }
        } else {
            ctx.aborted = true;
            ++s->fontsFallback;
        }

        struct CtxGuard {
            void* lp;
            ~CtxGuard() noexcept {
                tlsCtx = nullptr;
                writeField<void*>(lp, 0x3e8, static_cast<void*>(nullptr));
            }
        } ctxGuard{loadProcess};

        tlsCtx = &ctx;
        writeField<void*>(loadProcess, 0x3e8, static_cast<void*>(streamMem));
        s->origFontRead(fontData, loadProcess, &copyTag);

        if (hashOk && ctx.auditAll && ctx.fontMismatch) {
            try {
                std::lock_guard<std::mutex> lock(s->storeMu);
                if (s->store.erase(key) > 0) {
                    s->dirty = true;
                    s->invalidated = true;
                }
            } catch (...) {
                s->ioErrors.fetch_add(1, std::memory_order_relaxed);
            }
        } else if (hashOk && !ctx.isHit && !ctx.aborted) {
            const uint64_t actualGlyphs = readField<uint64_t>(fontData, 0x38);
            if (actualGlyphs == expectedGlyphs && ctx.glyphIndex == expectedGlyphs) {
                try {
                    std::lock_guard<std::mutex> lock(s->storeMu);
                    if (s->store.size() < kMaxFonts) {
                        uint64_t currentTotal = 0;
                        for (const auto& [k, e] : s->store) currentTotal += e.glyphs.size();
                        if (currentTotal + expectedGlyphs <= kMaxTotalGlyphs) {
                            s->store[key] = std::move(ctx.learning);
                            s->dirty = true;
                        }
                    }
                } catch (...) {
                    s->ioErrors.fetch_add(1, std::memory_order_relaxed);
                }
            }
        }

        s->totalUs += static_cast<uint64_t>(std::chrono::duration_cast<std::chrono::microseconds>(
            Clock::now() - tTotal0).count());
    }

    bool buildRelCallStub(SKSE::Trampoline& tramp, uintptr_t site, const void* target, Byte outCall[5]) noexcept {
        void* stub = nullptr;
        try {
            stub = tramp.allocate(14);
        } catch (...) {
            return false;
        }
        if (!stub) return false;
        const uintptr_t stubAddr = reinterpret_cast<uintptr_t>(stub);
        const int64_t diff = static_cast<int64_t>(stubAddr) - static_cast<int64_t>(site + 5u);
        if (diff < INT32_MIN || diff > INT32_MAX) return false;
        // 14-byte x64 absolute indirect jump: FF 25 00 00 00 00 <uint64_t target>
        Byte jmpStub[14] = {0xFF, 0x25, 0x00, 0x00, 0x00, 0x00};
        const uint64_t dst = reinterpret_cast<uint64_t>(target);
        std::memcpy(jmpStub + 6, &dst, 8);
        std::memcpy(stub, jmpStub, sizeof(jmpStub));
        if (!FlushInstructionCache(GetCurrentProcess(), stub, sizeof(jmpStub))) return false;
        const int32_t rel = static_cast<int32_t>(diff);
        outCall[0] = 0xE8;
        std::memcpy(outCall + 1, &rel, 4);
        return true;
    }

    struct FontFunction { uint32_t id, rva, length; uint64_t hash; };
    struct FontLayout {
        FontFunction shapeParser, shapeRead, fontRead, streamCtor, fontLoader, pathAlloc;
        FontFunction streamReadBytes, streamSetPos, streamDtor, pathShrink;
        uint32_t fontSite, shapeSite, boundsSite;
        std::array<Byte, 7> boundsBytes;
    };

#ifdef STARTUP_RUNTIME_170104
    constexpr FontLayout kSteam104{
        {88270, 0xe29810, 3180, 0x232f29d6cd541573ull},
        {88271, 0xe2a480, 45,   0x36fb06370b348b93ull},
        {88846, 0xe1b3a0, 4069, 0x4dd7f0e80f9689d9ull},
        {85164, 0xd77e70, 199,  0x12cce373c61b32ddull},
        {87619, 0xe0b610, 279,  0xf7194911d0abd5c4ull},
        {88175, 0xe26770, 96,   0x7ceb6dbeba570173ull},
        {85198, 0xd798a0, 66,   0x32217aa9874c5bf0ull},
        {85202, 0xd79cc0, 113,  0x19601bb4fe2669e1ull},
        {85166, 0xd77f50, 83,   0xf122db7b8c783870ull},
        {88275, 0xe2b240, 128,  0xda83781311d48fa9ull},
        0xe0b722, 0xe1bd5f, 0xe1bda1, {0x0f, 0x11, 0x45, 0xaf, 0xff, 0x50, 0x28}
    };
#endif

    constexpr FontLayout kAe1170{
        {88270, 0x1102360, 3180, 0x0de39f5ce9129e9cull},
        {88271, 0x1102fd0, 45,   0x36fb06370b348b93ull},
        {88846, 0x1136940, 4069, 0x275a277f9a1c5b78ull},
        {85164, 0x1052210, 199,  0xb0a14ef77daf2dbcull},
        {87619, 0x10e0310}, {88175, 0x10ff300},
        {85198, 0x1053c40}, {85202, 0x1054060}, {85166, 0x10522f0}, {88275, 0x1103d90},
        0x10e0422, 0x11372ff, 0x1137341, {0x0f, 0x11, 0x45, 0xaf, 0xff, 0x50, 0x28}
    };

#ifdef STARTUP_UNIVERSAL
    // The SE GFxStream and loader keep the field layout used by the hooks.
    // The DefineFont3 shape loop and its following bounds call use SE stack offsets.
    constexpr FontLayout kSe1597{
        {86118, 0x10148b0, 3077, 0xd1a9992f1517f24aull},
        {86119, 0x10154c0, 45,   0x78c39d77b8859633ull},
        {86754, 0x10400a0, 4053, 0xe0a3441e989284c0ull},
        {83217, 0xf709f0, 203,   0x18d7378dae3f5127ull},
        {83061, 0xf6a6b0, 475,   0x579c85837d9577adull},
        {86039, 0x1011ba0, 165,  0xa5a3f37ca57f41a5ull},
        {83249, 0xf72350, 66,    0xd422cc2b4b21d87bull},
        {83253, 0xf72790, 113,   0x19601bb4fe2669e1ull},
        {83218, 0xf70ad0, 83,    0x5676adbe5d1c1bb9ull},
        {86123, 0x1016370, 128,  0x8003eafb1240c610ull},
        0xf6a835, 0x1040aa8, 0x1040ae5, {0x0f, 0x11, 0x45, 0xdf, 0xff, 0x50, 0x28}
    };
#endif

    bool attachHooks(Session& s) {
        const auto& module = REL::Module::get();
        const auto version = module.version();
        const FontLayout* layout = nullptr;
        if (version == kRuntime) layout = &kAe1170;
#ifdef STARTUP_RUNTIME_170104
        if (version == SKSE::RUNTIME_SSE_1_7_104) layout = &kSteam104;
#endif
#ifdef STARTUP_UNIVERSAL
        if (version == SKSE::RUNTIME_SSE_1_5_97) layout = &kSe1597;
#endif
        if (!layout) {
            s.error = 1;
            return false;
        }
        const auto& font = *layout;
        const auto base = module.base();
        const FontFunction checks[] = {
            font.shapeParser, font.shapeRead, font.fontRead, font.streamCtor, font.fontLoader, font.pathAlloc,
            font.streamReadBytes, font.streamSetPos, font.streamDtor, font.pathShrink
        };
        for (const auto& c : checks) {
            const auto addr = REL::ID(c.id).address();
            if (addr != base + c.rva ||
                (c.length && fnv1a({reinterpret_cast<const Byte*>(addr), c.length}) != c.hash)) {
                s.error = c.id;
                return false;
            }
        }

        auto checkCall = [](uintptr_t site, uintptr_t target) noexcept {
            const auto* p = reinterpret_cast<const Byte*>(site);
            if (*p != 0xe8) return false;
            int32_t rel = 0;
            std::memcpy(&rel, p + 1, 4);
            return site + 5 + rel == target;
        };

        const uintptr_t siteFont = base + font.fontSite;
        const uintptr_t siteShape = base + font.shapeSite;
        const uintptr_t siteBound = base + font.boundsSite;

        if (!checkCall(siteFont, base + font.fontRead.rva) ||
            !checkCall(siteShape, base + font.shapeRead.rva)) {
            s.error = 2;
            return false;
        }
        if (std::memcmp(reinterpret_cast<const void*>(siteBound), font.boundsBytes.data(), font.boundsBytes.size()) != 0) {
            s.error = 3;
            return false;
        }

        s.origFontRead = reinterpret_cast<FontReadFn>(base + font.fontRead.rva);
        s.origShapeRead = reinterpret_cast<ShapeReadWrapFn>(base + font.shapeRead.rva);
        s.streamReadBytes = reinterpret_cast<StreamReadBytesFn>(base + font.streamReadBytes.rva);
        s.streamSetPos = reinterpret_cast<StreamSetPosFn>(base + font.streamSetPos.rva);
        s.inMemStreamCtor = reinterpret_cast<InMemStreamCtorFn>(base + font.streamCtor.rva);
        s.streamDtor = reinterpret_cast<StreamDtorFn>(base + font.streamDtor.rva);
        s.pathAlloc = reinterpret_cast<PathAllocFn>(base + font.pathAlloc.rva);
        s.pathShrink = reinterpret_cast<PathShrinkFn>(base + font.pathShrink.rva);

        // Pre-allocate all trampoline stubs BEFORE modifying any executable .text bytes.
        auto& tramp = SKSE::GetTrampoline();
        if (!buildRelCallStub(tramp, siteFont, reinterpret_cast<const void*>(&onFontDataRead), s.patchFont) ||
            !buildRelCallStub(tramp, siteShape, reinterpret_cast<const void*>(&onShapeRead), s.patchShape) ||
            !buildRelCallStub(tramp, siteBound, reinterpret_cast<const void*>(&onComputeBound), s.patchBound)) {
            s.error = 4;
            return false;
        }
        s.patchBound[5] = 0x90;
        s.patchBound[6] = 0x90;

        auto& sites = s.sites;
        sites = {{{siteFont, s.patchFont}, {siteShape, s.patchShape}, {siteBound, s.patchBound}}};
        for (size_t i = 0; i < std::size(sites); ++i) {
            if (sites[i].install()) continue;
            s.error = 5u + static_cast<uint32_t>(i);
            // The failing exchange may already have changed the call and left its page writable.
            uint32_t failed = 0;
            for (size_t j = i + 1; j > 0; --j) {
                if (!sites[j - 1].rollback()) failed |= 1u << (j - 1);
            }
            if (failed) {
                SKSE::log::error("StartupFontCache hook rollback failed (font={} shape={} bound={})",
                                 bool(failed & 1u), bool(failed & 2u), bool(failed & 4u));
            }
            return false;
        }
        return true;
    }

    void onMessage(Bus::Message* m) {
        if (!session || !m) return;
        auto& s = *session;
        try {
            if (m->type == Bus::kPostPostLoad) {
                s.mainTid = GetCurrentThreadId();
                s.auditMode = auditSwitchPresent();
                s.cachePath = archivePath();
                if (std::filesystem::exists(s.cachePath)) {
                    try {
                        s.store = decode(readFile(s.cachePath));
                        s.loadedFonts = s.store.size();
                        s.cacheLoaded = true;
                    } catch (...) {
                        s.store.clear();
                        s.ioErrors.fetch_add(1, std::memory_order_relaxed);
                    }
                }
                s.installed = attachHooks(s);
                SKSE::log::info("FONTSTART1 pid={} armed={} error={} audit={} loadedFonts={} ioErrors={}",
                                GetCurrentProcessId(), int(s.installed), s.error, int(s.auditMode),
                                s.loadedFonts, s.ioErrors.load(std::memory_order_relaxed));
            } else if (m->type == Bus::kInputLoaded) {
                if (s.installed && GetCurrentThreadId() == s.mainTid) {
                    s.gate.activate();
                }
            } else if (m->type == Bus::kDataLoaded) {
                if (!s.gate.deactivateAndDrain(5000)) {
                    s.ioErrors.fetch_add(1, std::memory_order_relaxed);
                    SKSE::log::warn("StartupFontCache timed out waiting for in-flight font load");
                    return;
                }
                std::lock_guard<std::mutex> lock(s.storeMu);
                if (s.finished) return;
                s.finished = true;
                if (s.installed && s.invalidated) {
                    const auto result = invalidateAndPersist(s.cachePath, s.store);
                    s.diskBytes = result.diskBytes;
                    if (result.committed) {
                        s.writtenFonts = s.store.size();
                    } else if (!s.store.empty()) {
                        s.ioErrors.fetch_add(1, std::memory_order_relaxed);
                        SKSE::log::warn("StartupFontCache failed to save remaining fonts after audit mismatch");
                    }
                    if (!result.staleCleared) {
                        s.ioErrors.fetch_add(1, std::memory_order_relaxed);
                        SKSE::log::error("StartupFontCache failed to remove or quarantine stale cache after audit mismatch");
                    }
                } else if (s.installed && s.dirty && !s.store.empty() && s.auditMismatch == 0) {
                    try {
                        if (commit(s.cachePath, s.store)) {
                            s.writtenFonts = s.store.size();
                            std::error_code ec;
                            s.diskBytes = std::filesystem::file_size(s.cachePath, ec);
                        } else {
                            s.ioErrors.fetch_add(1, std::memory_order_relaxed);
                        }
                    } catch (...) {
                        s.ioErrors.fetch_add(1, std::memory_order_relaxed);
                    }
                } else if (std::filesystem::exists(s.cachePath)) {
                    std::error_code ec;
                    s.diskBytes = std::filesystem::file_size(s.cachePath, ec);
                }
                SKSE::log::info(
                    "FONTEND1 pid={} armed={} error={} audit={} fontsHit={} fontsMiss={} fontsFallback={} "
                    "glyphsHit={} glyphsMiss={} glyphsFallback={} boundsHit={} boundsMiss={} "
                    "selfVerified={} selfRejected={} auditMatched={} auditMismatch={} otherCalls={} "
                    "totalUs={} readUs={} hashUs={} loadedFonts={} writtenFonts={} diskBytes={} ioErrors={}",
                    GetCurrentProcessId(), int(s.installed), s.error, int(s.auditMode),
                    s.fontsHit, s.fontsMiss, s.fontsFallback,
                    s.glyphsHit, s.glyphsMiss, s.glyphsFallback,
                    s.boundsHit, s.boundsMiss,
                    s.selfVerified, s.selfRejected, s.auditMatched, s.auditMismatch,
                    s.otherCalls.load(std::memory_order_relaxed),
                    s.totalUs, s.readUs, s.hashUs,
                    s.loadedFonts, s.writtenFonts, s.diskBytes, s.ioErrors.load(std::memory_order_relaxed));
            }
        } catch (...) {
            s.ioErrors.fetch_add(1, std::memory_order_relaxed);
            SKSE::log::warn("StartupFontCache disabled due to initialization error");
        }
    }
}

#ifdef STARTUP_SUITE_MODULE
namespace startup::suite::FontCache {
    void rollbackOnLegacyConflict() {
        if (!session || !session->installed) return;
        auto& s = *session;
        if (GetCurrentThreadId() != s.mainTid || s.gate.isActive() || s.gate.inFlightCount() || s.finished) {
            SKSE::log::warn("StartupFontCache late legacy conflict: unsafe rollback phase or thread");
            return;
        }
        uint32_t failed{};
        for (size_t i = s.sites.size(); i > 0; --i)
            if (!s.sites[i - 1].rollback()) failed |= 1u << (i - 1);
        s.installed = false;
        if (failed)
            SKSE::log::warn("StartupFontCache late legacy rollback failed (font={} shape={} bound={})",
                            bool(failed & 1u), bool(failed & 2u), bool(failed & 4u));
    }
    void onPostPostLoad(Message* m) {
        if (!session) session = new (std::nothrow) Session;
        if (!session) {
            SKSE::log::error("StartupFontCache session allocation failed");
            return;
        }
        onMessage(m);
    }
    void onInputLoaded(Message* m) { onMessage(m); }
    void onDataLoaded(Message* m) { onMessage(m); }
}
#else
SKSE_PLUGIN_VERSION = [] {
    SKSE::PluginVersionData v{};
    v.PluginName(kPlugin);
    v.PluginVersion(kPluginVersion);
    v.CompatibleVersions({kRuntime});
    return v;
}();

SKSE_PLUGIN_QUERY(const SKSE::QueryInterface* skse, SKSE::PluginInfo* info) {
    if (!skse || !info || skse->IsEditor() || skse->RuntimeVersion() != kRuntime) return false;
    *info = {SKSE::PluginInfo::kVersion, kPlugin, kPluginVersion.pack()};
    return true;
}

SKSE_PLUGIN_LOAD(const SKSE::LoadInterface* skse) {
    if (!skse || skse->IsEditor() || skse->RuntimeVersion() != kRuntime) return false;
    SKSE::Init(skse, {.logName = kPlugin, .trampoline = true, .trampolineSize = 128});
    session = new (std::nothrow) Session;
    const auto* bus = SKSE::GetMessagingInterface();
    return session && bus && bus->RegisterListener(onMessage);
}
#endif
