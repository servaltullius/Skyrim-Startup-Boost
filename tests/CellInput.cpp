// Which file does the index of a plugin belong to? Only the stream that the game opened can tell. The C runtime may
// not know that stream.
#include <cstddef>
#include <cstdint>
#include <cstdio>
#include <string_view>

namespace RE {
struct TESFile {
    struct Stream { std::FILE* file; };
    std::uint32_t fileOffset{}, formoffset{}, filesize{}, masterCount{};
    bool isBigEndian{};
    struct { std::uint32_t form{}; } currentform;
    struct { std::uint32_t fileSizeHi{}, fileSizeLo{}; std::uint64_t lastWriteTime{}; } fileData;
    Stream* file{};
    TESFile** masterPtrs{};
    std::string_view name;
    std::string_view GetFilename() const { return name; }
    std::uint32_t GetRuntimeFormID(std::uint32_t id) const { return id + 0x05000000; }
};
}
#include "../startup/records/CellInput.h"
#include <fstream>
#include <stdexcept>

using namespace startup::records;
#define CHECK(x) do { if (!(x)) throw std::runtime_error("line " + std::to_string(__LINE__) + ": " #x); } while (0)

int main() try {
    const auto dir = fs::temp_directory_path() / ("CellInput-" + std::to_string(GetCurrentProcessId()));
    struct Clean { fs::path dir; ~Clean() { std::error_code ignored; fs::remove_all(dir, ignored); } } clean{dir};
    fs::create_directories(dir);
    const auto write = [&](const char* name, char byte) { std::ofstream(dir / name, std::ios::binary) << std::string(100, byte); };
    write("a.esp", 'a');
    write("b.esp", 'b');

    RE::TESFile master, *masters[]{&master};
    RE::TESFile::Stream stream{};
    Collection source;
    source.base = dir;
    const auto index = [&](HANDLE opened, auto&& change) {
        Entry entry;
        CHECK(entry.identity.assign(File(dir / "a.esp").h));
        entry.cells.list.push_back({0x00000800, true, "Cell"});
        RE::TESFile file;
        file.name = "A.esp";
        file.filesize = file.fileData.fileSizeLo = 100;
        file.fileData.lastWriteTime = entry.identity.stamp();
        file.currentform.form = tag("TES4");
        file.masterCount = 1;
        file.masterPtrs = masters;
        file.file = stream.file ? &stream : nullptr;
        source.files.clear();
        source.files.emplace("a.esp", std::move(entry));
        change(file);
        CellIndex cells;
        const auto status = indexFile(file, cells, &source, opened);
        CHECK((status == Status::ok) == source.files.empty());
        CHECK(status != Status::ok || cells.list.size() == 1 && cells.list[0].rawID == 0x05000800 && cells.list[0].edid == "Cell");
        return status;
    };
    const auto same = [](RE::TESFile&) {};
    const auto older = [](RE::TESFile& file) { --file.fileData.lastWriteTime; };
    // Streams that the C runtime does not know: without memory, and with each number where it keeps the file number.
    auto* const memory = static_cast<char*>(VirtualAlloc(nullptr, 8192, MEM_RESERVE | MEM_COMMIT, PAGE_READWRITE));
    DWORD old{};
    CHECK(memory && VirtualProtect(memory + 4096, 4096, PAGE_NOACCESS, &old));
    const auto foreign = [&](int number) {
        std::fill_n(reinterpret_cast<int*>(memory), 16, number);
        return reinterpret_cast<std::FILE*>(memory);
    };
    {
        const File a(dir / "a.esp"), b(dir / "b.esp");
        stream.file = reinterpret_cast<std::FILE*>(memory + 4096);
        CHECK(index(a.h, same) == Status::ok);
        CHECK(index(a.h, older) == Status::ok);  // The open file is the better evidence.
        CHECK(index(b.h, same) == Status::changed);
        CHECK(index(nullptr, same) == Status::stream);
        stream.file = reinterpret_cast<std::FILE*>(memory + 4096 - 8);  // It begins in front of the memory without access.
        CHECK(index(nullptr, same) == Status::stream);
    }
    for (const int number : {-3, -2, -1, 0, 1, 2, 3, 40, 63, 64, 5000, 8191, 8192, 90000, INT_MAX, INT_MIN}) {
        stream.file = foreign(number);
        CHECK(index(nullptr, same) != Status::ok);
    }
    // A module can open another file of the same size than the one that has the name of the plugin.
    CHECK(!fopen_s(&stream.file, (dir / "b.esp").string().c_str(), "rb"));
    CHECK(index(nullptr, same) == Status::changed);
    std::fclose(stream.file);
    CHECK(!fopen_s(&stream.file, (dir / "a.esp").string().c_str(), "rb"));
    CHECK(index(nullptr, same) == Status::ok);
    CHECK(index(nullptr, older) == Status::ok);
    std::fclose(stream.file);
    stream.file = nullptr;
    CHECK(index(nullptr, same) == Status::ok);  // The engine reads a master from memory.
    CHECK(index(nullptr, older) == Status::changed);
    CHECK(index(nullptr, [](RE::TESFile& file) { file.fileData.fileSizeHi = 1; }) == Status::changed);
    CHECK(index(nullptr, [&](RE::TESFile&) { fs::remove(dir / "a.esp"); fs::rename(dir / "b.esp", dir / "a.esp"); }) == Status::changed);
    CHECK(index(nullptr, [&](RE::TESFile&) { fs::remove(dir / "a.esp"); }) == Status::changed);
    std::puts("PASS cell input: the open file, streams that the C runtime does not know, a memory buffer, replaced and absent files");
    return 0;
} catch (const std::exception& error) {
    std::fprintf(stderr, "FAIL cell input: %s\n", error.what());
    return 1;
}
