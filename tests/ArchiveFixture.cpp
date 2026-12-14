// SPDX-License-Identifier: MIT
// Generate a disposable compressed archive without priming the system file
// cache by writing it normally. No game files or paths are read.
#define NOMINMAX
#define WIN32_LEAN_AND_MEAN
#include <Windows.h>
#include <bsa/tes4.hpp>
#include <binary_io/any_stream.hpp>
#include <binary_io/memory_stream.hpp>
#include <algorithm>
#include <cstdio>
#include <iostream>
#include <memory>
#include <random>
#include <span>
#include <string>
#include <vector>

int wmain(int argc, wchar_t** argv) {
    using namespace bsa::tes4;
    if (argc != 2 || std::wstring_view(argv[1]) != L"listing-fixture.bsa") return 1;
    constexpr std::size_t n=4096, bytes=32768;
    constexpr DWORD alignment=65536;
    constexpr DWORD batch=16*alignment;
    std::mt19937 random(1473);
    std::vector<std::uint32_t> payload(bytes/4);
    std::generate(payload.begin(), payload.end(), [&]{ return random(); });
    file prototype;
    prototype.set_data(std::as_bytes(std::span(payload)));
    prototype.compress(version::sse);
    if (!prototype.compressed() || prototype.decompressed_size() != bytes) return 2;

    archive a;
    a.archive_flags(archive_flag::directory_strings | archive_flag::file_strings | archive_flag::compressed);
    directory d;
    for (std::size_t i = 0; i < n; ++i) {
        file item;
        item.set_data(prototype.as_bytes(), bytes);
        if (!d.insert("element" + std::to_string(i + n) + ".bin", std::move(item)).second) return 3;
    }
    if (!a.insert("fixture", std::move(d)).second || !a.verify_offsets(version::sse)) return 4;
    binary_io::any_ostream out{std::in_place_type<binary_io::memory_ostream>};
    a.write(out, version::sse);
    const auto& buffer = out.get<binary_io::memory_ostream>().rdbuf();
    if (buffer.size() < 100ULL*1024*1024 || buffer.size() > 150ULL*1024*1024) return 5;

    auto block = std::unique_ptr<void, decltype(&_aligned_free)>(_aligned_malloc(batch,alignment),&_aligned_free);
    if (!block) return 6;
    const auto h = CreateFileW(argv[1], GENERIC_WRITE, 0, nullptr, CREATE_NEW,
                               FILE_FLAG_NO_BUFFERING | FILE_FLAG_WRITE_THROUGH, nullptr);
    if (h == INVALID_HANDLE_VALUE) return 7;
    std::size_t total{};
    for (std::size_t pos = 0; pos < buffer.size(); pos += batch) {
        const auto length = static_cast<DWORD>((std::min)(buffer.size()-pos, static_cast<std::size_t>(batch)));
        const DWORD padded = ((length+alignment-1)/alignment)*alignment;
        std::memcpy(block.get(), buffer.data()+pos, length);
        if (length < padded)
            std::memset(static_cast<std::byte*>(block.get())+length, 0, padded-length);
        DWORD written{};
        if (!WriteFile(h,block.get(),padded,&written,nullptr) || written!=padded) {
            CloseHandle(h);
            return 8;
        }
        total += written;
    }
    if (!CloseHandle(h)) return 9;
    std::cout << n << ' ' << bytes << ' ' << buffer.size() << ' ' << total << '\n';
}
