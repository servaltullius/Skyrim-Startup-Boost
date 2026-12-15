#include "../startup/fonts/FontStore.h"
#include <barrier>
#include <cstdio>
#include <cstdlib>
#include <iostream>
#include <string>
#include <thread>

namespace {
    using namespace StartupFonts;
    int failures = 0;

    void check(bool ok, const char* msg) {
        if (!ok) {
            std::cerr << "FAIL: " << msg << "\n";
            ++failures;
        }
    }

    size_t countTemp(const std::filesystem::path& dir) {
        size_t n = 0;
        for (const auto& e : std::filesystem::directory_iterator(dir)) {
            const auto name = e.path().filename().wstring();
            if ((!name.empty() && name[0] == L'~') || name.ends_with(L".new")) ++n;
        }
        return n;
    }

    Bytes makeSyntheticDefineFont(bool wideOff, bool wideCodes, bool hasLayout, uint16_t numGlyphs,
                                  uint16_t kernCount, bool corruptOffset = false, bool truncateKerning = false) {
        Bytes b;
        auto pushU8 = [&](uint8_t v) { b.push_back(v); };
        auto pushU16 = [&](uint16_t v) { b.push_back(v & 0xFF); b.push_back((v >> 8) & 0xFF); };
        auto pushU32 = [&](uint32_t v) {
            for (int i = 0; i < 4; ++i) b.push_back((v >> (i * 8)) & 0xFF);
        };
        uint8_t flags = (hasLayout ? 0x80u : 0u) | (wideOff ? 0x08u : 0u) | (wideCodes ? 0x04u : 0u);
        pushU8(flags);
        pushU8(1); // lang
        pushU8(4); // nameLen
        for (char c : std::string("Test")) pushU8(static_cast<uint8_t>(c));
        pushU16(numGlyphs);

        const uint32_t offStep = wideOff ? 4u : 2u;
        const uint32_t tableBytes = (numGlyphs + 1u) * offStep;
        const uint32_t shapeLen = 10u;
        for (uint32_t i = 0; i < numGlyphs; ++i) {
            uint32_t off = tableBytes + i * shapeLen;
            if (corruptOffset && i + 1 == numGlyphs) off += 50000u;
            if (wideOff) pushU32(off);
            else pushU16(static_cast<uint16_t>(off));
        }
        const uint32_t codeOff = tableBytes + numGlyphs * shapeLen;
        if (wideOff) pushU32(codeOff);
        else pushU16(static_cast<uint16_t>(codeOff));

        for (uint32_t i = 0; i < numGlyphs * shapeLen; ++i) pushU8(static_cast<uint8_t>(i & 0xFF));
        for (uint32_t i = 0; i < numGlyphs; ++i) {
            if (wideCodes) pushU16(static_cast<uint16_t>(0xAC00 + i));
            else pushU8(static_cast<uint8_t>('A' + (i % 26)));
        }
        if (hasLayout) {
            pushU16(100); pushU16(20); pushU16(10);
            for (uint32_t i = 0; i < numGlyphs; ++i) pushU16(512);
            // Bounds: numGlyphs empty RECT (nbits=0 -> 1 byte = 0x00)
            for (uint32_t i = 0; i < numGlyphs; ++i) pushU8(0x00);
            pushU16(kernCount);
            const size_t kStep = wideCodes ? 6u : 4u;
            const size_t totalK = static_cast<size_t>(kernCount) * kStep;
            const size_t emitK = truncateKerning && totalK >= 2 ? totalK - 1 : totalK;
            for (size_t i = 0; i < emitK; ++i) pushU8(0x11);
        }
        return b;
    }

    void testShapePacking() {
        // Test across header widths (1, 2, 3) and trail widths (1, 2, 3) and DefineFont2 (22) vs DefineFont3 (75)
        struct Case { uint32_t tag; size_t rawLen; uint32_t shapes; uint32_t paths; };
        constexpr Case cases[] = {
            {75u, 12u, 1u, 1u},
            {22u, 12u, 1u, 1u},
            {75u, 246u, 5u, 200u},    // hdrW boundary (246+9=255 -> 1)
            {75u, 247u, 5u, 256u},    // hdrW=2, trW=2
            {75u, 65526u, 70000u, 2u},// hdrW=2, trW=3
            {75u, 65527u, 1u, 1u},    // hdrW=3, trW=1
            {75u, 0u, 0u, 0u},        // empty glyph
        };
        for (const auto& c : cases) {
            Bytes raw(c.rawLen);
            for (size_t i = 0; i < c.rawLen; ++i) raw[i] = static_cast<Byte>((i * 37u + 13u) & 0xFFu);
            Bytes packed;
            check(buildPackedShape(c.tag, raw, c.shapes, c.paths, packed), "buildPackedShape");
            uint32_t outS = 999, outP = 999;
            check(decodeAndVerifyPackedShape(c.tag, raw, packed.data(), outS, outP), "decodeAndVerifyPackedShape");
            check(outS == c.shapes && outP == c.paths, "decoded counts match");
            // Corrupting a single raw byte must fail verification
            if (!raw.empty()) {
                Bytes badRaw = raw;
                badRaw[0] ^= 0xFFu;
                check(!decodeAndVerifyPackedShape(c.tag, badRaw, packed.data(), outS, outP), "reject raw mismatch");
            }
            // Corrupted shape block (6 zero bytes written by 88270 error path) must fail
            Bytes corrupted(6, 0);
            check(!decodeAndVerifyPackedShape(c.tag, raw, corrupted.data(), outS, outP), "reject corrupted 6B");
            // Wrong tag (2 vs 75) must fail
            check(!decodeAndVerifyPackedShape(2u, raw, packed.data(), outS, outP), "reject tag bit mismatch");
        }
    }

    void testDefineFontValidation() {
        uint32_t ng = 0;
        auto good1 = makeSyntheticDefineFont(true, true, true, 16, 4);
        check(validateDefineFontBody(75u, good1, &ng) && ng == 16, "valid DefineFont3 wide");

        auto good2 = makeSyntheticDefineFont(false, false, false, 8, 0);
        check(validateDefineFontBody(48u, good2, &ng) && ng == 8, "valid DefineFont2 narrow no-layout");

        // Corrupted out-of-range offset must fail (Astra #2)
        auto badOff = makeSyntheticDefineFont(true, true, true, 16, 0, true, false);
        check(!validateDefineFontBody(75u, badOff), "reject out-of-range glyph offset");

        // Glyph offset pointing inside the offset table itself must fail (Astra 1-3)
        {
            Bytes insideOff;
            insideOff.push_back(0x00u); // narrow offsets, narrow codes, no layout
            insideOff.push_back(0x00u); // lang
            insideOff.push_back(0x00u); // nameLen=0
            insideOff.push_back(0x01u); insideOff.push_back(0x00u); // numGlyphs=1
            // offsetTable has 2 uint16 entries (4 bytes); firstOffset=2 points INSIDE offset table!
            insideOff.push_back(0x02u); insideOff.push_back(0x00u); // firstOffset=2 (< 4)
            insideOff.push_back(0x04u); insideOff.push_back(0x00u); // codeTableOffset=4
            insideOff.push_back(0x41u); // codeTable[0]
            check(!validateDefineFontBody(48u, insideOff), "reject firstOffset inside offset table");

            // GFx clears both buffer fields at EOF. The invalid tag must never reach ReadBytes.
            std::array<Byte, 100> buffer{};
            std::copy(insideOff.begin(), insideOff.end(), buffer.begin() + 90);
            check(canPeekInBuffer(buffer.data(), 90, 100, 10), "exact buffer end can be peeked");
            check(!canSafelyRewindInMemory(90, 10, 100, 100), "consuming last byte loses rewind window");
            check(canSafelyRewindInMemory(90, 9, 100, 100), "short read keeps rewind window");
            check(!canSafelyRewindInMemory(89, 1, 100, 10), "reject rewind before buffer start");
            check(!canPeekInBuffer(nullptr, 90, 100, 10) && !canPeekInBuffer(buffer.data(), 101, 100, 1) &&
                  !canPeekInBuffer(buffer.data(), 90, 100, UINT32_MAX), "guard null, invalid and overflowing ranges");
            auto plan = [&](bool file, uint32_t rem, int32_t pos = 90) {
                return planFontRead(48u, rem, pos, file, buffer.data(), 90, 100, 100, ng);
            };
            check(plan(false, 10) == FontReadPlan::fallback, "null GFile rejects insideOff before consuming EOF");
            check(plan(true, 10) == FontReadPlan::fallback, "file-backed insideOff also rejected before consume");
            check(plan(false, 11) == FontReadPlan::fallback, "no read beyond buffer without GFile");
            check(plan(true, 11) == FontReadPlan::file, "file-backed read may span buffers");
            buffer[95] = 4; // first offset now follows the complete table
            check(plan(false, 10) == FontReadPlan::buffered && ng == 1, "valid exact-end tag can advance without seek");
            check(plan(false, 10, 91) == FontReadPlan::fallback, "reject inconsistent stream position");
        }

        // Truncated kerning entry mid-record must fail (Astra #2)
        auto badKern = makeSyntheticDefineFont(true, true, true, 8, 3, false, true);
        check(!validateDefineFontBody(75u, badKern), "reject partial kerning entry");

        // Whole-record kerning truncation (declares 4, has 3 or 0 complete records) must fail (Astra 1-3)
        {
            Bytes kern3(good1.begin(), good1.end() - 6); // wideCodes kerning record = 6 bytes
            check(!validateDefineFontBody(75u, kern3), "reject 3-of-4 truncated kerning records");
            Bytes kern0(good1.begin(), good1.end() - 24); // 0-of-4 kerning records
            check(!validateDefineFontBody(75u, kern0), "reject 0-of-4 truncated kerning records");
        }

        // Truncated tag body anywhere before end of layout must fail
        Bytes trunc(good1.begin(), good1.begin() + good1.size() - 30);
        check(!validateDefineFontBody(75u, trunc), "reject truncated layout");

        // Unsupported tagType (DefineFont1 = 10) must fail
        check(!validateDefineFontBody(10u, good1), "reject DefineFont1");
    }

    void testFontsWithoutShapes() {
        uint32_t ng = 0;
        Bytes narrow{0x00, 0x00, 0x00, 0x03, 0x00, 0x00, 0x00, 0x04, 0x00, 0x41, 0x42, 0x43};
        check(validateDefineFontBody(48u, narrow, &ng) && ng == 3, "12-byte no-shape DefineFont2");
        check(!validateDefineFontBody(48u, View{narrow}.first(11)), "truncated narrow no-shape codes");
        narrow[7] = 8;
        check(!validateDefineFontBody(48u, narrow), "no-shape code offset beyond tag");
        narrow[7] = 3;
        check(!validateDefineFontBody(48u, narrow), "no-shape codes overlap offset pair");

        Bytes wide{0x08, 0, 0, 3, 0, 0, 0, 0, 0, 8, 0, 0, 0, 0x41, 0x42, 0x43};
        check(validateDefineFontBody(48u, wide, &ng) && ng == 3, "wide no-shape offset pair");
        for (size_t len : {8u, 12u, 15u}) {
            check(!validateDefineFontBody(48u, View{wide}.first(len)), "truncated wide offset or code");
        }
        wide[9] = 7;
        check(!validateDefineFontBody(48u, wide), "wide codes cannot overlap offset pair");
    }

    void testPatchSite() {
        SYSTEM_INFO info{};
        GetSystemInfo(&info);
        const size_t page = info.dwPageSize;
        auto* mem = static_cast<Byte*>(VirtualAlloc(nullptr, 2 * page, MEM_COMMIT | MEM_RESERVE, PAGE_READWRITE));
        require(mem != nullptr);
        struct Release {
            Byte* mem;
            ~Release() { VirtualFree(mem, 0, MEM_RELEASE); }
        } release{mem};

        // Like the shape call, the exchange starts at the last byte of a cache line.
        Byte* code = mem + page / 2 - 1;
        const auto addr = reinterpret_cast<uintptr_t>(code);
        static constexpr Byte before[8]{1, 2, 3, 4, 5, 6, 7, 8};
        constexpr Byte patch[7]{9, 10, 11, 12, 13, 14, 15};
        std::memcpy(code, before, sizeof(before));
        DWORD previous{};
        require(VirtualProtect(mem, page, PAGE_EXECUTE_READ, &previous) != FALSE);
        auto protection = [&] {
            MEMORY_BASIC_INFORMATION region{};
            require(VirtualQuery(code, &region, sizeof(region)) == sizeof(region));
            return region.Protect;
        };
        auto restored = [&] {
            return protection() == PAGE_EXECUTE_READ && std::memcmp(code, before, sizeof(before)) == 0;
        };
        for (size_t size : {5u, 7u}) {
            PatchSite site{addr, View{patch}.first(size)};
            check(site.install() && protection() == PAGE_EXECUTE_READ, "install and restore RX");
            check(std::memcmp(code, patch, size) == 0 &&
                  std::memcmp(code + size, before + size, sizeof(before) - size) == 0, "preserve unpatched suffix");
            check(site.rollback() && restored(), "rollback restores full word and RX");
        }

        // Simulate a failed restore after the exchange. Rollback will encounter an RWX page.
        auto denyRestore = [](void* p, SIZE_T len, DWORD prot, DWORD* old) -> BOOL {
            if (prot == PAGE_EXECUTE_READ) return FALSE;
            return VirtualProtect(p, len, prot, old);
        };
        PatchSite failedRestore{addr, patch};
        check(!failedRestore.install(denyRestore) && protection() == PAGE_EXECUTE_READWRITE,
              "install fails with page left writable");
        check(failedRestore.rollback() && restored(), "rollback uses initial RX even when current page is RWX");

        auto failFlush = [](HANDLE, const void*, SIZE_T) -> BOOL { return FALSE; };
        PatchSite failedFlush{addr, patch};
        check(!failedFlush.install(VirtualProtect, failFlush), "instruction cache flush failure rejects install");
        check(failedFlush.rollback() && restored(), "rollback after flush failure");

        PatchSite crossing{reinterpret_cast<uintptr_t>(mem + page - 7), patch};
        check(!crossing.install() && restored(), "reject 8-byte exchange across protection regions");
    }

    void testActivationGate() {
        ActivationGate gate;
        check(!gate.isActive() && !gate.tryEnter(), "gate starts closed");
        {
            ScopedGateEnter rejected{gate};
            check(!rejected, "closed gate bypasses reader");
        }
        check(gate.inFlightCount() == 0 && gate.deactivateAndDrain(0), "bypass never decrements count");
        gate.activate();
        {
            ScopedGateEnter first{gate};
            gate.activate();
            ScopedGateEnter second{gate};
            check(first && second && gate.inFlightCount() == 2, "activation preserves existing readers");
            check(!gate.deactivateAndDrain(0), "drain times out while readers are held");
            check(!gate.isActive() && !gate.tryEnter() && gate.inFlightCount() == 2, "timeout blocks new readers");
        }
        check(gate.deactivateAndDrain(0) && gate.inFlightCount() == 0, "last leave completes drain");
    }

    void testActivationGateRace() {
        ActivationGate gate;
        constexpr int workers = 4;
        constexpr int rounds = 32;
        std::barrier phase(workers + 1);
        std::atomic<unsigned> admissions{0}, late{0};
        std::vector<std::jthread> threads;
        for (int i = 0; i < workers; ++i) {
            threads.emplace_back([&, i] {
                for (int r = 0; r < rounds; ++r) {
                    phase.arrive_and_wait(); // activated
                    const bool held = gate.tryEnter();
                    if (held) ++admissions;
                    phase.arrive_and_wait(); // all readers inside
                    if (i == 0) {
                        while (gate.isActive()) std::this_thread::yield();
                    }
                    if (held) gate.leave();
                    for (int n = 0; n < 256; ++n) {
                        if (gate.tryEnter()) gate.leave();
                    }
                    phase.arrive_and_wait(); // drain has returned
                    for (int n = 0; n < 256; ++n) {
                        if (gate.tryEnter()) {
                            ++late;
                            gate.leave();
                        }
                    }
                    phase.arrive_and_wait(); // no reactivation until all probes finish
                }
            });
        }
        for (int r = 0; r < rounds; ++r) {
            gate.activate();
            phase.arrive_and_wait();
            phase.arrive_and_wait();
            check(gate.deactivateAndDrain(5000), "drain completes under concurrent entry and exit");
            check(gate.inFlightCount() == 0 && !gate.isActive(), "drained gate is closed and empty");
            phase.arrive_and_wait();
            phase.arrive_and_wait();
        }
        check(admissions == workers * rounds, "all rounds exercised active readers");
        check(late == 0 && gate.inFlightCount() == 0, "no successful entry after drain");
    }

    void testInvalidation(const std::filesystem::path& parent) {
        const auto dir = cacheSibling(parent);
        require(std::filesystem::create_directory(dir));
        const auto target = dir / L"fonts-v1.bin";
        Cache remaining;
        remaining[Key{1}].glyphs.resize(1);
        Cache stale = remaining;
        stale[Key{2}].glyphs.resize(2);

        require(commit(target, stale));
        const auto saved = invalidateAndPersist(target, remaining);
        check(saved.committed && saved.staleCleared && saved.diskBytes == std::filesystem::file_size(target) &&
              decode(readFile(target)) == remaining, "replace stale cache with healthy entries only");
        const auto cleared = invalidateAndPersist(target, {});
        check(!cleared.committed && cleared.staleCleared && !cleared.diskBytes && !std::filesystem::exists(target),
              "empty remainder removes cache");
        check(invalidateAndPersist(target, {}).staleCleared, "missing cache already invalidated");

        require(commit(target, stale));
        Cache oversized;
        for (uint32_t i = 0; i <= kMaxFonts; ++i) {
            Key key{};
            std::memcpy(key.data(), &i, sizeof(i));
            oversized.emplace(key, FontEntry{});
        }
        const auto failedEncode = invalidateAndPersist(target, oversized);
        check(!failedEncode.committed && failedEncode.staleCleared && !std::filesystem::exists(target),
              "encoding exception still removes stale file");

        require(commit(target, stale));
        HANDLE locked = CreateFileW(target.c_str(), GENERIC_READ, FILE_SHARE_READ, nullptr, OPEN_EXISTING, 0, nullptr);
        require(locked != INVALID_HANDLE_VALUE);
        const auto blocked = invalidateAndPersist(target, remaining);
        require(CloseHandle(locked) != FALSE);
        check(!blocked.committed && !blocked.staleCleared && decode(readFile(target)) == stale,
              "sharing violation blocks replacement, deletion and quarantine");

        // Read-only blocks replacement and deletion but still permits a same-directory rename.
        require(SetFileAttributesW(target.c_str(), FILE_ATTRIBUTE_READONLY) != FALSE);
        const auto quarantined = invalidateAndPersist(target, remaining);
        check(!quarantined.committed && quarantined.staleCleared && !quarantined.diskBytes &&
              !std::filesystem::exists(target), "failed replacement quarantines stale file");
        bool found = false;
        for (const auto& file : std::filesystem::directory_iterator(dir)) {
            if (file.path().extension() != L".bad") continue;
            found = decode(readFile(file.path())) == stale;
            require(SetFileAttributesW(file.path().c_str(), FILE_ATTRIBUTE_NORMAL) != FALSE);
            require(std::filesystem::remove(file.path()));
        }
        check(found, "quarantine preserves the old file outside the cache name");
        check(std::filesystem::remove(dir), "no invalidation temp files remain");
    }

    void testStoreAndCommit(const std::filesystem::path& dir) {
        Cache c;
        Bytes tag1 = makeSyntheticDefineFont(true, true, true, 5, 1);
        Key k1 = hashTag(75u, tag1);
        FontEntry fe;
        fe.glyphs.resize(5);
        for (uint32_t i = 0; i < 5; ++i) {
            fe.glyphs[i] = GlyphRecord{10u, i + 1u, i + 2u, 75u, kFlagEligible | kFlagHasBounds, 0, {i, i + 1, i + 2, i + 3}};
        }
        c[k1] = fe;

        // Roundtrip encode/decode
        Bytes enc = encode(c);
        Cache dec = decode(enc);
        check(dec == c, "encode/decode roundtrip");

        // Flip 1 byte in payload -> must throw
        Bytes bad = enc;
        bad[20] ^= 0x01u;
        bool threw = false;
        try { (void)decode(bad); } catch (...) { threw = true; }
        check(threw, "corrupted payload rejected");

        // Commit tests: orphan .new preserved, consecutive commits, 257-char path, directory conflict cleanup
        const auto target = dir / L"fonts-v1.bin";
        const auto staleNew = dir / L"fonts-v1.bin.new";
        {
            std::ofstream f(staleNew, std::ios::binary);
            f.write("stale", 5);
        }
        check(commit(target, c), "commit 1 with stale .new");
        check(std::filesystem::exists(staleNew), "orphan .new untouched");
        check(decode(readFile(target)) == c, "committed file decodes");
        check(countTemp(dir) == 1, "only stale .new remains, zero ~xxxx temp files");

        // Second consecutive commit
        c[k1].glyphs[0].shapes = 42u;
        check(commit(target, c), "consecutive commit 2");
        check(decode(readFile(target)) == c, "commit 2 decodes");
        check(countTemp(dir) == 1, "zero ~xxxx after commit 2");

        // Long path test: parent ALWAYS reaches exactly 244 chars regardless of starting base length (Astra 1-6)
        auto buildExact244 = [](std::filesystem::path base) {
            while (base.wstring().size() + 24u <= 244u) base /= L"sub_folder_0123456789"; // +22 chars
            if (base.wstring().size() < 244u) {
                const size_t pad = 244u - base.wstring().size() - 1u;
                base /= std::wstring(pad, L'x');
            }
            return base;
        };
        for (size_t baseLen = 40; baseLen <= 242; ++baseLen) {
            std::filesystem::path synth(L"C:\\" + std::wstring(baseLen - 3u, L'a'));
            check(buildExact244(synth).wstring().size() == 244u, "buildExact244 invariant");
        }
        auto longDir = buildExact244(dir);
        std::filesystem::create_directories(longDir);
        const auto longTarget = longDir / L"fonts-v1.bin";
        check(longTarget.wstring().size() == 257u, "long path is 257 chars");
        check(commit(longTarget, c), "commit to 257-char path");
        check(decode(readFile(longTarget)) == c, "long path file decodes");
        check(countTemp(longDir) == 0, "zero temp files in longDir");

        // Target is an existing directory -> MoveFileExW fails and temp ~xxxx must be cleaned up
        const auto conflictDir = dir / L"dir_conflict.bin";
        std::filesystem::create_directory(conflictDir);
        check(!commit(conflictDir, c), "commit to directory fails cleanly");
        check(countTemp(dir) == 1, "failed commit cleans up ~xxxx temp file");
    }
}

int main(int argc, char** argv) {
    if (argc < 2) {
        std::cerr << "usage: StartupFontCache.Tests.exe <tempDir>\n";
        return 2;
    }
    try {
        std::filesystem::path dir(argv[1]);
        std::filesystem::create_directories(dir);
        testShapePacking();
        testDefineFontValidation();
        testFontsWithoutShapes();
        testPatchSite();
        testActivationGate();
        testActivationGateRace();
        testStoreAndCommit(dir);
        testInvalidation(dir);
    } catch (const std::exception& e) {
        std::cerr << "EXCEPTION: " << e.what() << "\n";
        return 1;
    }
    if (failures == 0) {
        std::cout << "StartupFontCache tests passed\n";
        return 0;
    }
    return 1;
}
