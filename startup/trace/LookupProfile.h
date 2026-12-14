#pragma once
#include <cstdint>

// Private, read-only snapshot in the calling game process. No file handles,
// callbacks, shared-memory addresses or path inputs cross the interface.
namespace LookupProfile {
struct Row {
    std::int64_t startNs, endNs;
    std::uint32_t pos, length, tid, found;
};
struct View {
    const Row* rows;
    const wchar_t* text;
    std::uint32_t count, chars, dropped;
};
using Begin = bool (*)() noexcept;
using End = void (*)() noexcept;
using Snapshot = const View* (*)() noexcept;
}
