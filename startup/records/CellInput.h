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

// The file behind a stream of the C runtime, or a handle without a file. The game can also hold a stream of its own kind from
// StreamCeilingFix or from another PluginFileMap. Such a stream may have no memory or any number in it, and the
// C runtime ends the game for a number that it does not know unless a handler takes the error.
inline HANDLE runtimeFile(std::FILE* stream) {
    unsigned char head[64];
    SIZE_T read{};
    if (!ReadProcessMemory(GetCurrentProcess(), stream, head, sizeof head, &read)) return nullptr;
    const auto handler = _set_thread_local_invalid_parameter_handler(
        [](const wchar_t*, const wchar_t*, const wchar_t*, unsigned, uintptr_t) {});
    const auto file = ::_get_osfhandle(::_fileno(stream));
    _set_thread_local_invalid_parameter_handler(handler);
    return reinterpret_cast<HANDLE>(file);
}

// `opened` is the file behind the stream of `file`, if this core opened that stream.
inline Status indexFile(RE::TESFile& file, CellIndex& result, Collection* source, HANDLE opened = nullptr) {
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
    if (const auto stream = file.file ? file.file->file : nullptr) {
        // Only the stream tells which file the game reads. If it does not, the original search has to do the work.
        if (!opened) opened = runtimeFile(stream);
        if (!opened) return Status::stream;
        if (!identity.matches(opened)) return Status::changed;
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

} // namespace startup::records
