// Compiled three times: with LOADER as the DLL that holds PluginFileMap, with CEILING as a stand-in for
// StreamCeilingFix.dll, and as the program whose stream functions both of them replace.
#include <Windows.h>
#include <algorithm>
#include <cstdio>
#include <cstring>
#include <memory>
#include <mutex>
#include <string>
#include <vector>

#ifdef LOADER
#include "common/logger.h"
#include "plugin_file_map/plugin_file_map.h"

extern "C" __declspec(dllexport) void start(const wchar_t* log, bool (*below)(const void*)) {
    plo::GlobalLogger().OpenPath(log);
    plo::pfm::Config config;
    config.bypassStreamCeiling = true;
    config.below = below;
    config.compareFirst = 1000;
    plo::pfm::Initialize(config);
    plo::pfm::OnPostPostLoad();
}
extern "C" __declspec(dllexport) void* openedFile(FILE* stream) { return plo::pfm::OpenedFile(stream); }
extern "C" __declspec(dllexport) void finish() {
    plo::pfm::LogSummary("test");
    plo::GlobalLogger().Close();
}

#elif defined(CEILING)
#include "common/pe_utils.h"

// Its streams point into memory without access. The C runtime cannot look at one of them without a crash.
namespace {
    constexpr std::size_t kStreams = 65536, kStep = 256;
    struct Stream { std::vector<char> bytes; std::size_t at{}; bool end{}, open{}; };
    char* region;
    std::vector<std::unique_ptr<Stream>> streams;
    std::vector<std::size_t> unused;
    std::mutex mutex;

    Stream* own(FILE* file) {
        const auto at = reinterpret_cast<char*>(file);
        if (at < region || at >= region + kStreams * kStep) return nullptr;
        auto* stream = streams[(at - region) / kStep].get();
        if (!stream || !stream->open) abort();
        return stream;
    }
    errno_t(*nextOpen)(FILE**, const char*, const char*);
    std::size_t(*nextRead)(void*, std::size_t, std::size_t, FILE*);
    int(*nextSeek)(FILE*, long, int);
    long(*nextTell)(FILE*);
    int(*nextEnd)(FILE*);
    int(*nextClose)(FILE*);

    errno_t onOpen(FILE** out, const char* name, const char* mode) {
        const auto length = std::strlen(name);
        if (length < 4 || _stricmp(name + length - 4, ".esp") || std::strcmp(mode, "rb")) return nextOpen(out, name, mode);
        const auto file = CreateFileA(name, GENERIC_READ, FILE_SHARE_READ, nullptr, OPEN_EXISTING, 0, nullptr);
        if (file == INVALID_HANDLE_VALUE) return nextOpen(out, name, mode);
        auto stream = std::make_unique<Stream>();
        stream->bytes.resize(GetFileSize(file, nullptr));
        DWORD got{};
        if (!ReadFile(file, stream->bytes.data(), DWORD(stream->bytes.size()), &got, nullptr) || got != stream->bytes.size()) abort();
        CloseHandle(file);
        stream->open = true;
        std::scoped_lock lock(mutex);
        std::size_t index = streams.size();
        if (unused.empty()) streams.emplace_back();
        else { index = unused.back(); unused.pop_back(); }
        if (index >= kStreams) abort();
        streams[index] = std::move(stream);
        *out = reinterpret_cast<FILE*>(region + index * kStep);
        return 0;
    }
    std::size_t onRead(void* to, std::size_t size, std::size_t count, FILE* file) {
        std::scoped_lock lock(mutex);
        auto* stream = own(file);
        if (!stream) return nextRead(to, size, count, file);
        const auto want = size * count, left = stream->bytes.size() - (std::min)(stream->at, stream->bytes.size());
        const auto now = (std::min)(want, left);
        if (now) std::memcpy(to, stream->bytes.data() + stream->at, now);
        stream->at += now;
        if (now < want) stream->end = true;
        return size ? now / size : 0;
    }
    int onSeek(FILE* file, long offset, int from) {
        std::scoped_lock lock(mutex);
        auto* stream = own(file);
        if (!stream) return nextSeek(file, offset, from);
        const auto base = from == SEEK_SET ? 0ll : from == SEEK_CUR ? (long long)(stream->at) : (long long)(stream->bytes.size());
        if (base + offset < 0) return -1;
        stream->at = std::size_t(base + offset);
        stream->end = false;
        return 0;
    }
    long onTell(FILE* file) {
        std::scoped_lock lock(mutex);
        auto* stream = own(file);
        return stream ? long(stream->at) : nextTell(file);
    }
    int onEnd(FILE* file) {
        std::scoped_lock lock(mutex);
        auto* stream = own(file);
        return stream ? stream->end : nextEnd(file);
    }
    int onClose(FILE* file) {
        std::scoped_lock lock(mutex);
        auto* stream = own(file);
        if (!stream) return nextClose(file);
        stream->open = false;
        unused.push_back((reinterpret_cast<char*>(file) - region) / kStep);
        return 0;
    }
    template <class F> void hook(const char* name, F function, F& next) {
        for (const auto& import : plo::pe::ScanImports(reinterpret_cast<std::uint8_t*>(GetModuleHandleW(nullptr))).entries) {
            if (import.funcName != name) continue;
            DWORD old{};
            VirtualProtect(import.iatSlot, sizeof(void*), PAGE_READWRITE, &old);
            next = reinterpret_cast<F>(*import.iatSlot);
            *import.iatSlot = reinterpret_cast<void*>(function);
            VirtualProtect(import.iatSlot, sizeof(void*), old, &old);
            return;
        }
        abort();
    }
}
extern "C" __declspec(dllexport) BOOL SKSEPlugin_Load(const void*) {
    region = static_cast<char*>(VirtualAlloc(nullptr, kStreams * kStep, MEM_RESERVE, PAGE_NOACCESS));
    hook("fread", &onRead, nextRead);
    hook("fseek", &onSeek, nextSeek);
    hook("ftell", &onTell, nextTell);
    hook("feof", &onEnd, nextEnd);
    hook("fclose", &onClose, nextClose);
    hook("fopen_s", &onOpen, nextOpen);
    return TRUE;
}

#else
#include "../startup/suite/StreamCeiling.h"
#include <filesystem>
#include <fstream>
#include <io.h>
#include <random>
#include <thread>

namespace fs = std::filesystem;
static int failures;
// Not through the replaced stream functions, which can be broken here.
static void failed(int line, const char* what) {
    char text[256];
    const int length = std::snprintf(text, sizeof text, "FAIL %d: %s\n", line, what);
    DWORD written{};
    WriteFile(GetStdHandle(STD_OUTPUT_HANDLE), text, DWORD(length), &written, nullptr);
    if (++failures > 20) ExitProcess(1);
}
#define CHECK(x) do { if (!(x)) failed(__LINE__, #x); } while (0)

// The C runtime behind the replaced imports.
static const HMODULE ucrt = GetModuleHandleW(L"ucrtbase.dll");
template <class F> static F* direct(F*, const char* name) { return reinterpret_cast<F*>(GetProcAddress(ucrt, name)); }
#define DIRECT(name) static auto* const real_##name = direct(static_cast<decltype(&name)>(nullptr), #name)
DIRECT(fopen_s); DIRECT(fread); DIRECT(fseek); DIRECT(ftell); DIRECT(feof); DIRECT(fclose);
DIRECT(_fileno); DIRECT(_get_osfhandle); DIRECT(fgetc); DIRECT(ferror); DIRECT(fflush);

static std::vector<char> random(std::size_t size, unsigned seed) {
    std::mt19937 draw(seed);
    std::vector<char> bytes(size);
    for (auto& byte : bytes) byte = char(draw());
    return bytes;
}
static std::vector<char> write(const fs::path& path, std::size_t size, unsigned seed) {
    const auto bytes = random(size, seed);
    std::ofstream(path, std::ios::binary).write(bytes.data(), std::streamsize(size));
    return bytes;
}

// The same random calls to a stream of the program and to one of the C runtime must give the same answers.
static void compare(FILE* one, FILE* two, long size, int rounds, unsigned seed) {
    std::mt19937 draw(seed);
    std::vector<char> a(70000), b(70000);
    for (int i = 0; i < rounds; ++i) {
        switch (draw() % 4) {
        case 0: {
            const auto from = int(draw() % 3);
            long to = from == SEEK_SET ? long(draw() % 320000) : long(draw() % 4000) - 2000;
            // Not in front of the file. That fails in both, but the C runtime then loses its position as well.
            const long base = from == SEEK_CUR ? real_ftell(two) : from == SEEK_END ? size : 0;
            to = (std::max)(to, -base);
            CHECK(fseek(one, to, from) == real_fseek(two, to, from));
            break;
        }
        case 1: CHECK(!feof(one) == !real_feof(two)); break;
        default: {
            const std::size_t each = 1 + draw() % 24, count = draw() % (draw() % 40 ? 40 : 2900);
            std::fill(a.begin(), a.end(), '\1');
            std::fill(b.begin(), b.end(), '\1');
            CHECK(fread(a.data(), each, count, one) == real_fread(b.data(), each, count, two));
            CHECK(a == b);
        }
        }
        CHECK(ftell(one) == real_ftell(two));
    }
}
static void compareFile(const fs::path& path, int rounds, unsigned seed) {
    FILE *one{}, *two{};
    CHECK(!fopen_s(&one, path.string().c_str(), "rb"));
    CHECK(!real_fopen_s(&two, path.string().c_str(), "rb"));
    if (one && two) compare(one, two, long(fs::file_size(path)), rounds, seed);
    if (one) CHECK(!fclose(one));
    if (two) real_fclose(two);
}
static std::vector<char> all(FILE* file, std::size_t size) {
    std::vector<char> bytes(size + 1);
    bytes.resize(fread(bytes.data(), 1, size + 1, file));
    return bytes;
}

// Another plugin can pass a stream of the game to its own C runtime. It must get an error and leave the stream as it was.
static void useWrongly(const std::string& path, const std::vector<char>& want, void*(*openedFile)(FILE*)) {
    FILE* stream{};
    std::vector<char> bytes(want.size());
    FILE* last{};
    for (const long at : {0L, 1L, 3L, 5000L, 80000L}) {
        CHECK(!fopen_s(&stream, path.c_str(), "rb") && (!last || stream == last));
        CHECK(!fseek(stream, at, SEEK_SET));
        const int number = real__fileno(stream);
        CHECK(number < 0 && real__get_osfhandle(number) < 0);
        CHECK(!real_fread(bytes.data(), 1, 10, stream) && !real_fread(bytes.data(), 1, bytes.size(), stream));
        CHECK(real_fgetc(stream) == EOF && real_ftell(stream) == -1 && real_fseek(stream, 1, SEEK_SET));
        real_feof(stream);
        real_ferror(stream);
        real_fflush(stream);
        CHECK(real_fclose(stream) == EOF);
        CHECK(ftell(stream) == at && !feof(stream));
        CHECK(all(stream, want.size()) == std::vector<char>(want.begin() + at, want.end()));
        CHECK(!fclose(stream));
        last = stream;
    }
    CHECK(!fopen_s(&stream, path.c_str(), "rb"));
    BY_HANDLE_FILE_INFORMATION one{}, two{};
    const auto file = CreateFileA(path.c_str(), 0, 7, nullptr, OPEN_EXISTING, 0, nullptr);
    CHECK(GetFileInformationByHandle(file, &one) && GetFileInformationByHandle(openedFile(stream), &two));
    CHECK(one.nFileIndexLow == two.nFileIndexLow && one.nFileIndexHigh == two.nFileIndexHigh && two.nFileSizeLow == want.size());
    CloseHandle(file);
    CHECK(!fclose(stream) && !openedFile(stream));
    CHECK(!real_fopen_s(&stream, path.c_str(), "rb") && !openedFile(stream));
    real_fclose(stream);
}

// The build below PluginFileMap that this run calls tested.
static startup::suite::ImageKey build;
static bool below(const void* function) { return startup::suite::StreamCeiling::holds(function, {&build, 1}); }

// The arguments are the DLL with PluginFileMap, the plugin below it or -, and what PluginFileMap has to do: on or aside.
// A plugin with another build than the tested one is there for aside.
int main(int argc, char** argv) {
    if (argc != 4) return 2;
    const bool ceiling = std::strcmp(argv[2], "-") != 0, works = std::strcmp(argv[3], "on") == 0;
    // Beside the DLL. PluginFileMap keeps the files mapped, so only the next run can delete them.
    const auto dir = fs::path(argv[1]).parent_path() / "PluginStreamFiles";
    fs::remove_all(dir);
    fs::create_directories(dir);
    const auto file = [&](const char* name) { return (dir / name).string(); };
    write(dir / "empty.esp", 0, 1);
    write(dir / "one.esp", 1, 2);
    write(dir / "large.esp", 300001, 3);
    const auto early = write(dir / "early.esp", 90000, 4), brief = write(dir / "small.esp", 100, 5);
    write(dir / "other.txt", 5000, 6);
    if (ceiling) {
        const auto plugin = LoadLibraryA(argv[2]);
        CHECK(plugin);
        reinterpret_cast<BOOL(*)(const void*)>(GetProcAddress(plugin, "SKSEPlugin_Load"))(nullptr);
        build = startup::suite::ImageKey::ofFunctions(plugin);
        CHECK(build.code);
        if (!works) ++build.code;
    }

    // This stream is older than PluginFileMap. It stays with the functions that opened it.
    FILE* first{};
    std::vector<char> part(1000);
    CHECK(!fopen_s(&first, file("early.esp").c_str(), "rb"));
    CHECK(fread(part.data(), 1, part.size(), first) == part.size());

    const auto loader = LoadLibraryA(argv[1]);
    CHECK(loader);
    const auto log = dir / "loader.log";
    reinterpret_cast<void(*)(const wchar_t*, bool(*)(const void*))>(GetProcAddress(loader, "start"))(log.c_str(), &below);
    CHECK(ftell(first) == 1000);
    const auto rest = all(first, early.size());
    CHECK(std::equal(rest.begin(), rest.end(), early.begin() + 1000, early.end()));
    CHECK(feof(first) && !fclose(first));

    unsigned seed = 100;
    for (const auto* name : {"empty.esp", "one.esp", "small.esp", "large.esp", "early.esp", "other.txt"})
        for (int i = 0; i < 6; ++i) compareFile(dir / name, 4000, ++seed);
    FILE* none = first;
    CHECK(fopen_s(&none, file("absent.esp").c_str(), "rb") == ENOENT && !none);
    FILE* made{};
    const auto text = random(20000, 7);
    CHECK(!fopen_s(&made, file("made.esp").c_str(), "wb"));
    CHECK(fwrite(text.data(), 1, text.size(), made) == text.size() && !fclose(made));
    compareFile(dir / "made.esp", 2000, ++seed);

    std::vector<std::thread> threads;
    for (int t = 0; t < 4; ++t) threads.emplace_back([&, t] {
        for (int i = 0; i < 1000; ++i) {
            FILE* stream{};
            const auto& want = i & 1 ? brief : early;
            CHECK(!fopen_s(&stream, file(i & 1 ? "small.esp" : "early.esp").c_str(), "rb"));
            const long at = long((i * 37 + t) % want.size());
            CHECK(!fseek(stream, at, SEEK_SET));
            const auto got = all(stream, want.size());
            CHECK(std::equal(got.begin(), got.end(), want.begin() + at, want.end()));
            CHECK(!fclose(stream));
        }
    });
    for (auto& thread : threads) thread.join();

    if (works) {
        useWrongly(file("early.esp"), early, reinterpret_cast<void*(*)(FILE*)>(GetProcAddress(loader, "openedFile")));
        // More plugins than the pool of PluginFileMap holds. The rest goes to the functions below it.
        std::vector<FILE*> open(65536 + 64);
        const auto name = file("small.esp");
        for (auto& stream : open) CHECK(!fopen_s(&stream, name.c_str(), "rb") && stream);
        FILE* save{};
        CHECK(!fopen_s(&save, file("save.ess").c_str(), "wb"));
        CHECK(fwrite(text.data(), 1, text.size(), save) == text.size() && !fclose(save));
        for (std::size_t i = open.size() - 200; i < open.size(); ++i) CHECK(all(open[i], brief.size()) == brief);
        for (std::size_t i = open.size() - 200; i < open.size(); ++i) {
            FILE* two{};
            CHECK(!fseek(open[i], 0, SEEK_SET) && !real_fopen_s(&two, name.c_str(), "rb"));
            compare(open[i], two, long(brief.size()), 50, ++seed);
            real_fclose(two);
        }
        for (auto* stream : open) CHECK(!fclose(stream));
    }

    reinterpret_cast<void(*)()>(GetProcAddress(loader, "finish"))();
    std::ifstream input(log);
    const std::string lines((std::istreambuf_iterator<char>(input)), {});
    input.close();
    const auto has = [&](const char* part) { return lines.find(part) != std::string::npos; };
    if (works) {
        CHECK(has("[PluginFileMap] SUMMARY at test: on, files mapped "));
        CHECK(has(", MISMATCHES 0, pageErrors 0, iatTamper 0, handedBack 0, "));
        CHECK(has("bypassCeiling=1"));
        CHECK(has("StreamCeilingFix.dll keeps the streams that PluginFileMap does not open") == ceiling);
    } else CHECK(has("is already hooked by ") && !has("SUMMARY"));
    if (failures) std::printf("%s\n", lines.c_str());
    std::printf("%s plugin streams, %s below, %s\n", failures ? "FAIL" : "PASS", ceiling ? fs::path(argv[2]).filename().string().c_str() : "C runtime",
                works ? "on" : "aside");
    return failures ? 1 : 0;
}
#endif
