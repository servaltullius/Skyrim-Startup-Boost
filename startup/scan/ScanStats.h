#pragma once
#include <cstdint>

// Private aggregate counters. No paths, records, callbacks or handles in the ABI.
namespace ScanStats {
using U = std::uint64_t;
enum Index : unsigned {
    directories, dots, wildcard, initialSingle, entries, singles, sources, sourceReads,
    sourceOpens, queries, returns, overflows, failures, buildNs, snapshotNs, regularOpenNs,
    gatherNs, regularNs, virtualNs, sourceOpenNs, sourceReadNs, queryNs, primes, primedFiles,
    namesHash, metadataHash, count
};
struct Group { U v[count]; };
constexpr unsigned groups=6;
struct View {
    unsigned tid, mode;
    Group group[groups];
};
using Begin = bool (*)() noexcept;
using End = const View* (*)() noexcept;
}
