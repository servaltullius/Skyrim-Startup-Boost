// SPDX-License-Identifier: MIT
// Standalone comparison. Paths are supplied on stdin, only counters go to stdout.
#define NOMINMAX
#define WIN32_LEAN_AND_MEAN
#include <Windows.h>
#include <Psapi.h>
#include "DirectoryView.h"
#include <binary_io/any_stream.hpp>
#include <binary_io/memory_stream.hpp>
#include <chrono>
#include <exception>
#include <iostream>
#include <stdexcept>
#include <string>

namespace {
using namespace startup::bsa_index;
using Native = bsa::tes4::archive;
using Clock = std::chrono::steady_clock;
void check(bool ok, const char* what) { if (!ok) throw std::runtime_error(what); }

struct Count {
    std::uint64_t archives{}, fast{}, directories{}, files{}, compressed{}, samples{}, zipped{}, sampleBytes{};
    std::uint64_t digest{14695981039346656037ULL}, matched{}, offsets{}, nativeFallback{}, fastFiles{};
    void fold(std::uint64_t hash, std::string_view name) {
        digest = (digest ^ hash) * 1099511628211ULL;
        for (unsigned char c : name) digest = (digest ^ c) * 1099511628211ULL;
    }
};

std::uint64_t numeric(const Key& key) { return key.value; }
template<class T>
std::uint64_t numeric(const T& key) { return key.hash().numeric(); }

auto unpack(const bsa::tes4::file& file, bsa::tes4::version version) {
    binary_io::any_ostream stream{std::in_place_type<binary_io::memory_ostream>};
    file.write(stream, version);
    return stream.get<binary_io::memory_ostream>().rdbuf();
}

std::uintptr_t displacement(const std::byte* data) {
    MEMORY_BASIC_INFORMATION info{};
    check(VirtualQuery(data, &info, sizeof info) && info.Type == MEM_MAPPED, "file mapping");
    return reinterpret_cast<std::uintptr_t>(data) - reinterpret_cast<std::uintptr_t>(info.AllocationBase);
}

void audit(const Archive& archive, const std::filesystem::path& path, bsa::tes4::version v, Count& stats) {
    Native reference;
    check(reference.read(path) == v, "version");
    auto d = reference.begin();
    bool sample[2]{};
    archive.visit([&](const auto& dir, const auto& entries) {
        check(d != reference.end() && d->first.name() == dir.name() &&
              d->first.hash().numeric() == numeric(dir), "directory");
        auto f = d->second.begin();
        for (const auto& [name, unused] : entries) {
            check(f != d->second.end() && f->first.name() == name.name() &&
                  f->first.hash().numeric() == numeric(name), "entry order");
            const auto& expected = f->second;
            const bool found = archive.with_file(d->first, f->first, [&](const auto& actual) {
                check(expected.compressed() == actual.compressed() &&
                      expected.as_bytes().size() == actual.as_bytes().size(), "size or compression");
                const bool compressed = expected.compressed();
                if (compressed) {
                    ++stats.compressed;
                    check(expected.decompressed_size() == actual.decompressed_size(), "decompressed size");
                }
                if (!expected.as_bytes().empty()) {
                    check(displacement(expected.data()) == displacement(actual.data()), "mapping position");
                    ++stats.offsets;
                }
                const auto length = compressed ? expected.decompressed_size() : expected.as_bytes().size();
                if (archive.index() && !sample[compressed] && length && length <= 65536 &&
                    expected.as_bytes().size() <= 131072) {
                    auto bytes = unpack(actual, v);
                    check(bytes.size() == length && unpack(expected, v) == bytes, "decoded sample");
                    sample[compressed] = true;
                    ++stats.samples;
                    stats.zipped += compressed;
                    stats.sampleBytes += bytes.size();
                }
            });
            check(found, "hash lookup");
            ++stats.matched;
            ++f;
        }
        check(f == d->second.end(), "short directory");
        ++d;
    });
    check(d == reference.end(), "short archive");
    const auto missing = archive.with_file("__nonexistent_index_control__",
        "__nonexistent_index_control__.dds", [](const auto&) {});
    check(!missing, "miss");
}

auto faults() {
    PROCESS_MEMORY_COUNTERS c{};
    check(GetProcessMemoryInfo(GetCurrentProcess(), &c, sizeof c) != 0, "query faults");
    return c.PageFaultCount;
}
} // namespace

int main(int argc, char** argv) {
    Count c;
    try {
        check(argc == 2, "mode");
        std::string_view mode(argv[1]);
        check(mode == "check" || mode == "native" || mode == "fast", "unknown mode");
        std::vector<std::filesystem::path> paths;
        for (std::string line; std::getline(std::cin, line);) {
            auto p = std::filesystem::path(std::u8string_view(
                reinterpret_cast<const char8_t*>(line.data()), line.size()));
            check(p.is_absolute() && !p.empty(), "input");
            paths.emplace_back(std::move(p));
        }
        check(!paths.empty(), "empty set");
        const auto startFaults = faults();
        const auto start = Clock::now();
        for (const auto& path : paths) {
            Archive test;
            const auto v = test.read(path, mode != "native");
            if (test.index()) {
                ++c.fast;
                c.fastFiles += test.index()->count();
            } else ++c.nativeFallback;
            test.visit([&](const auto& dir, const auto& entries) {
                ++c.directories;
                c.fold(numeric(dir), dir.name());
                for (const auto& [key, unused] : entries) {
                    ++c.files;
                    c.fold(numeric(key), key.name());
                }
            });
            if (mode == "check") audit(test, path, v, c);
            test.clear();
            test.clear();
            ++c.archives;
        }
        const auto ms = std::chrono::duration<double, std::milli>(Clock::now() - start).count();
        const auto delta = faults() - startFaults;
        std::cout << "{\"mode\":\"" << mode << "\",\"archives\":" << c.archives
            << ",\"indexed\":" << c.fast << ",\"fallback\":" << c.nativeFallback
            << ",\"indexed_files\":" << c.fastFiles << ",\"directories\":" << c.directories
            << ",\"files\":" << c.files << ",\"checked\":" << c.matched << ",\"offsets\":" << c.offsets
            << ",\"compressed\":" << c.compressed << ",\"decoded\":" << c.samples
            << ",\"decoded_compressed\":" << c.zipped << ",\"decoded_bytes\":" << c.sampleBytes
            << ",\"digest\":\"" << c.digest << "\",\"ms\":" << ms << ",\"faults\":" << delta << "}\n";
    } catch (const std::exception& e) {
        std::cerr << "Archive #" << c.archives << " comparison failed: " << e.what() << '\n';
        return 2;
    }
}
