#include <algorithm>
#include "LookupProfile.h"
#include <atomic>
#include <chrono>
#include <memory>
#include <windows.h>

namespace LookupProfile {
namespace {
constexpr unsigned rowCap = 1u << 20;
constexpr unsigned textCap = 1u << 26;
std::unique_ptr<Row[]> rows;
std::unique_ptr<wchar_t[]> paths;
std::atomic<unsigned> num{}, chars{}, dropped{}, writers{};
std::atomic<bool> active{}, used{};
View view{};
std::int64_t now() noexcept
{
    using namespace std::chrono;
    return duration_cast<nanoseconds>(steady_clock::now().time_since_epoch()).count();
}
}

extern "C" __declspec(dllexport) bool usvfsBeginLookupProfileV1() noexcept
{
    if (used.exchange(true)) return false;
    try {
        rows.reset(new Row[rowCap]);
        paths.reset(new wchar_t[textCap]);
    } catch (...) { return false; }
    active.store(true);
    return true;
}

extern "C" __declspec(dllexport) void usvfsEndLookupProfileV1() noexcept
{
    active.store(false);
}

extern "C" __declspec(dllexport) const View* usvfsLookupSnapshotV1() noexcept
{
    if (!used.load() || active.load() || writers.load() || !rows || !paths) return nullptr;
    view = { rows.get(), paths.get(), num.load(), chars.load(), dropped.load() };
    return &view;
}

// No allocation, locks, or file IO in the directory tree lookup itself.
std::int64_t start() noexcept
{
    return active.load(std::memory_order_relaxed) ? now() : 0;
}

void finish(std::int64_t begin, const wchar_t* p, std::size_t length, bool hit) noexcept
{
    if (!begin) return;
    const auto end = now();
    ++writers;
    if (active.load()) {
        const auto i = num.fetch_add(1);
        if (i < rowCap && length <= 32768) {
            const auto offset = chars.fetch_add(static_cast<unsigned>(length));
            if (offset <= textCap-length) {
                std::copy_n(p, length, paths.get()+offset);
                rows[i] = {begin, end, offset, static_cast<unsigned>(length), GetCurrentThreadId(), hit};
            } else ++dropped;
        } else ++dropped;
        if (dropped.load()) active.store(false);
    }
    --writers;
}
}
