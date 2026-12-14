#pragma once
#include <cstdint>
#include <atomic>
#include <chrono>

// Private diagnostic API. No file name, file contents, or game memory in a sample.
namespace startup::traffic {
using U=std::uint64_t;
using I=std::uint32_t;
enum class Kind : unsigned char {
    DirOpen, Open, DirCreate, Create, Info, Attributes, FullAttributes, Listing,
    WinAttributes, FindFirst, Profile, FullPath, LoadModule, Count
};
constexpr const char* labels[]={"DirOpen","Open","DirCreate","Create","Info","Attributes",
    "FullAttributes","Listing","WinAttributes","FindFirst","Profile","FullPath","LoadModule"};
static_assert(sizeof(labels)/sizeof(labels[0])==static_cast<I>(Kind::Count));
inline U clockNs() noexcept {
    using namespace std::chrono;
    return duration_cast<nanoseconds>(steady_clock::now().time_since_epoch()).count();
}
constexpr I capacity=4*1024*1024, stride=64, depth=24;
struct Entry {
    I thread,beginUs,elapsedNs;
    Kind kind;
    unsigned char phase;
    std::uint16_t count;
};
static_assert(sizeof(Entry)==16);
struct Span { void* frames[depth]; };
struct Recorder {
    U start;
    std::atomic<I> cursor, sample, writers, phase;
    I version;
    Entry data[capacity];
    struct Item { I index; Span stack; } paths[capacity/stride];
};
using Configure=BOOL (WINAPI*)(Recorder*,std::size_t);
constexpr I version=1;
} // namespace startup::traffic
