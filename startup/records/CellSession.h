#pragma once
#include "BackgroundIndex.h"
#include <chrono>
#include <cstdio>
#include <io.h>
#include <windows.h>

namespace startup::records {
// The worker consumes immutable bytes. File identity and every FormID remap
// are handled on the game thread, after the original OpenTES call.
enum class Status : unsigned { ok, absent, stream, fileSize, changed, mapping, parse, layout, limit };

inline Status indexFile(RE::TESFile& file, CellIndex& result, Collection* source) {
    if (!source) return Status::absent;
    if (file.fileOffset != 0 || file.formoffset != 0 || file.isBigEndian ||
        file.currentform.form != tag("TES4")) return Status::layout;
    const auto leaf = file.GetFilename();
    const auto name = key(leaf);
    const auto it = source->files.find(name);
    if (name.empty() || it == source->files.end()) return Status::absent;
    auto& entry = it->second;
    const auto& identity = entry.identity;
    if (file.filesize != identity.info.nFileSizeLow) return Status::fileSize;
    if (file.file && file.file->file) {
        const auto fd = ::_fileno(file.file->file);
        if (fd < 0) return Status::stream;
        const auto raw = ::_get_osfhandle(fd);
        if (raw == -1 || raw == -2 || !raw) return Status::stream;
        if (!identity.matches(reinterpret_cast<HANDLE>(raw))) return Status::changed;
    } else {
        // Some masters are already supplied from an engine-owned memory buffer.
        // Require exact TES enumeration data as well as the current file identity.
        if (file.fileData.fileSizeHi || file.fileData.fileSizeLo != file.filesize ||
            !identity.stamp() || std::uint64_t(file.fileData.lastWriteTime) != identity.stamp()) return Status::changed;
        File check(source->base / std::string(leaf));
        if (!identity.matches(check.h)) return Status::changed;
    }

    result = std::move(entry.cells);
    source->files.erase(it);
    if (file.masterCount > 254 || (file.masterCount && !file.masterPtrs)) return Status::mapping;
    for (U32 i=0; i<file.masterCount; ++i)
        if (!file.masterPtrs[i]) return Status::mapping;
    for (auto& cell : result.list) {
        if ((cell.rawID >> 24) > file.masterCount || cell.rawID == 0) return Status::mapping;
        // SeekNextForm presents an already-adjusted ID, which is what the
        // original consumer then passes into its own GetRuntimeFormID call.
        cell.rawID = file.GetRuntimeFormID(cell.rawID);
    }
    return Status::ok;
}

struct Fingerprint {
    std::uint64_t value{14695981039346656037ULL};
    void feed(U32 v) {
        for (int i = 0; i < 4; ++i) {
            value = (value ^ (v & 255u)) * 1099511628211ULL;
            v >>= 8;
        }
    }
    void feed(std::string_view s) {
        feed(static_cast<U32>(s.size()));
        for (const unsigned char ch : s) value = (value ^ ch) * 1099511628211ULL;
    }
};

struct Batch {
    using Timer = std::chrono::steady_clock;
    Timer::time_point start{Timer::now()};
    bool fast{};
    unsigned opened{}, accelerated{}, compared{}, errors{}, matches{}, sample{}, records{}, named{}, matchedFiles{};
    unsigned states[static_cast<unsigned>(Status::limit)]{};
    std::uint64_t objects{}, compressed{}, output{}, indexUs{}, mapUs{}, originalUs{};
    unsigned offsetZero{}, header{}, other{};
    CellIndex index;
    std::unique_ptr<Collection> source;
    Fingerprint sequence;

    U32 openedForm{}, openedID{};
    std::uint64_t expected{}, oldCell{}, idDiff{}, presenceDiff{}, textDiff{}, extra{}, shorter{}, longer{}, shift{}, shiftedMatches{}, cellMismatch{}, snapshots{};
    void logLayout(RE::TESFile& file, Status state) {
        openedForm = file.currentform.form;
        openedID = file.currentform.formID;
        if (openedForm == tag("CELL")) ++oldCell;
        if (state != Status::ok && opened < 100) {
            SKSE::log::info("CellSource1 i={} state={} file={} stream={} locked={} size={} form={:08x} offset={} cursor={} saved_bytes={} stamp={}",
                opened, static_cast<unsigned>(state), file.file ? 1:0, (file.file && file.file->file)?1:0,
                file.lockedFile?1:0, file.filesize, openedForm, file.fileOffset, file.formoffset, file.fileData.fileSizeLo, std::uint64_t(file.fileData.lastWriteTime));
        }
        if (state == Status::ok) expected += index.list.size();
    }
    void finish(bool valid, std::size_t count) {
        longer += count > index.list.size();
        shorter += count < index.list.size();
        if (count != index.list.size() || !valid) {
            ++errors;
            cellMismatch += openedForm == tag("CELL");
            if (errors <= 10)
                SKSE::log::info("CellDifference1 i={} initial={:08x} id={:08x} got={} planned={} first={:08x} last={:08x}",
                    opened, openedForm, openedID, count, index.list.size(),
                    index.list.empty() ? 0 : index.list.front().rawID,
                    index.list.empty() ? 0 : index.list.back().rawID);
        } else ++matchedFiles;
    }
    void describe() const {
        SKSE::log::info("CellDetail1 expected={} old={} mismatch_old={} ids={} presence={} text={} extra={} fewer={} more={} lead={} shifted={}",
            expected,oldCell,cellMismatch,idDiff,presenceDiff,textDiff,extra,shorter,longer,shift,shiftedMatches);
    }
    explicit Batch(bool enable) : fast(enable), source(take()) {
        if (source) SKSE::log::info("CellWorker1 observed={} indexed={} skipped={} bytes={} cells={} ms={}",
            source->scanned,source->files.size(),source->skipped,source->bytes,source->count,source->ms);
    }

    static std::uint64_t us(Timer::time_point p) {
        return std::chrono::duration_cast<std::chrono::microseconds>(Timer::now() - p).count();
    }
    Status begin(RE::TESFile& file, std::string_view name) {
        ++opened;
        sequence.feed(0xF11E);
        sequence.feed(name);
        auto p = Timer::now();
        auto state = Status::parse;
        if (file.fileOffset == 0) ++offsetZero;
        else if (file.currentform.form == '4SET') ++header;
        else ++other;
        try {
            state = indexFile(file, index, source.get());
            if (state == Status::ok && file.fileOffset != 0 && file.currentform.form != '4SET') state = Status::layout;
        } catch (const std::exception&) {
            index.list.clear();
        }
        if (state == Status::ok) {
            objects += index.stats.objects;
            compressed += index.stats.expanded;
            output += index.stats.outputBytes;
        }
        ++states[static_cast<unsigned>(state)];
        indexUs += us(p);
        logLayout(file, state);
        return state;
    }
    void record(U32 raw, U32 runtimeID, bool present, std::string_view text) {
        ++records;
        named += present;
        sequence.feed(raw);
        sequence.feed(runtimeID);
        sequence.feed(present);
        sequence.feed(text);
    }
    void confirm(std::size_t pos, U32 raw, bool present, std::string_view text, bool& valid) {
        ++compared;
        if (!pos && raw == openedID && openedForm == tag("CELL")) ++shift;
        if (pos && pos <= index.list.size()) {
            const auto& prev = index.list[pos - 1];
            if (prev.rawID == raw && prev.found == present && prev.edid == text) ++shiftedMatches;
        }
        if (pos < index.list.size()) {
            const auto& cell = index.list[pos];
            if (cell.rawID == raw && cell.found == present && cell.edid == text) {
                ++matches;
                return;
            }
        }
        if (pos >= index.list.size()) ++extra;
        else {
            const auto& rec = index.list[pos];
            if (raw != rec.rawID) ++idDiff;
            else if (rec.found != present) ++presenceDiff;
            else ++textDiff;
            if (valid && ++snapshots <= 10)
                SKSE::log::info("CellFirst1 i={} pos={} raw={:08x} planned={:08x} got={} expected={} len={} bytes={}",
                    opened, pos, raw, rec.rawID, present?1:0, rec.found?1:0, text.size(), rec.edid.size());
        }
        valid = false;
    }
    template<class Map>
    void report(const Map& result) const {
        const auto elapsed = us(start);
        describe();
        Fingerprint final;
        for (const auto& [id, cell] : result) {
            final.feed(id);
            final.feed(cell.edid);
            final.feed(cell.plugin);
        }
        SKSE::log::info("CellScan1 fast={} opened={} used={} checked={} errors={} compared={} matches={} records={} named={} sequence={:016x} map={:016x}",
            fast ? 1 : 0, opened, accelerated, matchedFiles, errors, compared, matches, records, named, sequence.value, final.value);
        SKSE::log::info("CellStats1 ok={} absent={} stream={} size={} changed={} mapping={} parse={} layout={} zero={} header={} other={} objects={} compressed={} bytes={} index_us={} apply_us={} vanilla_us={} elapsed_us={}",
            states[0], states[1], states[2], states[3], states[4], states[5], states[6], states[7],
            offsetZero, header, other, objects, compressed, output, indexUs, mapUs, originalUs, elapsed);
    }
};
} // namespace startup::records
