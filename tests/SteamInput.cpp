#include "../startup/steam/Install.h"
#include <algorithm>
#include <cstdio>
#include <memory>
#include <vector>

using namespace startup::suite::SteamInput;

// ISteamInput as the game calls it, with the functions between the named ones left unnamed.
struct Analog { int mode; float x, y; bool active; };
struct Interface {
    virtual bool start(bool) = 0;
    virtual bool shutdown() = 0;
    virtual bool manifest(const char*) = 0;
    virtual void frame() = 0;
    virtual bool data4() = 0;
    virtual bool data5() = 0;
    virtual int controllers(std::uint64_t*) = 0;
#define GAP(n) virtual int gap##n() = 0;
    GAP(7) GAP(8) GAP(9) GAP(10) GAP(11) GAP(12) GAP(13) GAP(14) GAP(15) GAP(16) GAP(17) GAP(18) GAP(19) GAP(20)
    virtual Analog analog(std::uint64_t, std::uint64_t) = 0;
    GAP(22) GAP(23) GAP(24) GAP(25) GAP(26) GAP(27) GAP(28) GAP(29) GAP(30)
    virtual void vibrate(std::uint64_t, unsigned short, unsigned short, unsigned short, unsigned short) = 0;
#undef GAP
#define GAP(n) virtual int gap##n() { return n; }
    GAP(32) GAP(33) GAP(34) GAP(35) GAP(36) GAP(37) GAP(38) GAP(39) GAP(40) GAP(41) GAP(42) GAP(43) GAP(44) GAP(45) GAP(46) GAP(47)
#undef GAP
};
struct Steam : Interface {
    bool works{true};
    DWORD delay{100};
    std::vector<std::string> calls;
    std::vector<DWORD> threads;
    void note(std::string text) {
        Sleep(text[0] == 's' ? 2 * delay : delay);  // Starting takes the longest.
        calls.push_back(std::move(text));
        threads.push_back(GetCurrentThreadId());
    }
    bool start(bool explicitFrames) override { note(explicitFrames ? "start 1" : "start 0"); return works; }
    bool shutdown() override { note("shutdown"); return true; }
    bool manifest(const char* path) override { note(std::string("manifest ") + path); return false; }
    void frame() override { note("frame"); }
    bool data4() override { return true; }
    bool data5() override { return false; }
    int controllers(std::uint64_t* found) override { for (int i = 0; i < 16; ++i) found[i] = i + 100; note("controllers"); return 3; }
#define GAP(n) int gap##n() override { return n; }
    GAP(7) GAP(8) GAP(9) GAP(10) GAP(11) GAP(12) GAP(13) GAP(14) GAP(15) GAP(16) GAP(17) GAP(18) GAP(19) GAP(20)
    Analog analog(std::uint64_t a, std::uint64_t b) override { return {static_cast<int>(a), 1.5f, static_cast<float>(b), true}; }
    GAP(22) GAP(23) GAP(24) GAP(25) GAP(26) GAP(27) GAP(28) GAP(29) GAP(30)
    void vibrate(std::uint64_t a, unsigned short b, unsigned short c, unsigned short d, unsigned short e) override {
        note("vibrate " + std::to_string(a) + ' ' + std::to_string(b) + ' ' + std::to_string(c) + ' ' + std::to_string(d) + ' ' + std::to_string(e));
    }
};

// The function of Skyrim 1.6.1170 that starts Steam Input, as machine code of this program.
static unsigned char gameCode[]{
    0x53, 0x48, 0x81, 0xec, 0xa0, 0, 0, 0,                                            // push rbx; sub rsp, 0xa0
    0x48, 0x8d, 0x0d, 0, 0, 0, 0, 0xff, 0x15, 0, 0, 0, 0,                             // lea rcx, [context]; call [getInput]
    0x33, 0xd2, 0x48, 0x8b, 0x08, 0x48, 0x8b, 0x01, 0xff, 0x10,                       // xor edx, edx; mov rcx, [rax]; mov rax, [rcx]; call [rax]
    0x84, 0xc0, 0x74, 0x46,                                                           // test al, al; je end
    0x48, 0x8d, 0x0d, 0, 0, 0, 0, 0xff, 0x15, 0, 0, 0, 0,
    0x48, 0x8d, 0x15, 0, 0, 0, 0, 0x48, 0x8b, 0x08, 0x48, 0x8b, 0x01, 0xff, 0x50, 0x10,  // lea rdx, [manifest]; ...; call [rax + 0x10]
    0x48, 0x8d, 0x0d, 0, 0, 0, 0, 0xff, 0x15, 0, 0, 0, 0,
    0x48, 0x8d, 0x54, 0x24, 0x20, 0x48, 0x8b, 0x08, 0x48, 0x8b, 0x01, 0xff, 0x50, 0x30,  // lea rdx, [rsp + 0x20]; ...; call [rax + 0x30]
    0x8b, 0xd0, 0x48, 0x8d, 0x0d, 0, 0, 0, 0, 0xe8, 0, 0, 0, 0,                       // mov edx, eax; lea rcx, [format]; call print
    0x48, 0x81, 0xc4, 0xa0, 0, 0, 0, 0x5b, 0xc3                                       // end: add rsp, 0xa0; pop rbx; ret
};
static void* input;
static void* context[1];
static std::function<void()> between;  // Runs before the second call of the game.
static int asked;
static void* (*getInput)(void*) = +[](void*) -> void* {
    if (++asked == 2 && between) between();
    return &input;
};
static char manifestName[] = "steam_input_manifest.vdf", format[] = "\n#Controllers: %d\n";
static int printed;
__declspec(noinline) static int print(const char* text, int number) {
    printed = text == format ? number : -1;
    return 0;
}
// Fills in the addresses and runs it with this object.
static void runGame(void* object) {
    const auto point = [](std::size_t at, const void* to) {
        const auto distance = static_cast<std::int32_t>(static_cast<const unsigned char*>(to) - (gameCode + at + 4));
        std::memcpy(gameCode + at, &distance, 4);
    };
    for (const std::size_t at : {11, 38, 67}) point(at, context);
    for (const std::size_t at : {17, 44, 73}) point(at, &getInput);
    point(51, manifestName);
    point(96, format);
    point(101, reinterpret_cast<const void*>(&print));
    input = object;
    printed = -2;
    asked = 0;
    DWORD before;
    if (!VirtualProtect(gameCode, sizeof gameCode, PAGE_EXECUTE_READWRITE, &before)) std::exit(47);
    reinterpret_cast<void(*)()>(&gameCode)();
}

int main() {
    const std::vector<std::string> inOrder{"start 0", "manifest steam_input_manifest.vdf", "controllers"};
    std::uint64_t found[16]{};
    {
        Steam steam;
        Later calls;
        const auto game = static_cast<Interface*>(calls.over(&steam));
        if (static_cast<void*>(game) != &calls) return 1;
        // Steam takes 400 ms. The game goes on at once.
        const auto begin = GetTickCount64();
        runGame(game);
        if (printed) return 2;
        manifestName[0] = 'x';
        if (GetTickCount64() - begin > 90) return 3;
        // Whoever comes first waits, and all who come meanwhile.
        std::vector<std::thread> others;
        std::atomic_int early{};
        for (int i = 0; i < 4; ++i) others.emplace_back([&] { calls.wait(); if (steam.calls.size() != 3) ++early; });
        for (auto& t : others) t.join();
        manifestName[0] = 's';
        if (early || steam.calls != inOrder) return 4;
        for (const auto t : steam.threads) if (t != steam.threads[0] || t == GetCurrentThreadId()) return 5;
        auto s = calls.stats();
        if (s.moved != 3 || s.direct || s.busy < 250000 || !s.blocked) return 6;

        // From then on every call goes to Steam with its arguments and results.
        steam.delay = 0;
        if (!game->start(true) || game->manifest("other") || game->controllers(found) != 3 || found[15] != 115) return 7;
        const auto a = game->analog(7, 9);
        if (a.mode != 7 || a.x != 1.5f || a.y != 9 || !a.active || game->gap7() != 7 || game->gap30() != 30 || game->gap47() != 47) return 8;
        if (!game->data4() || game->data5()) return 9;
        game->vibrate(1ull << 40, 1, 2, 3, 65535);
        if (steam.calls.back() != "vibrate 1099511627776 1 2 3 65535" || steam.threads.back() != GetCurrentThreadId()) return 10;
        s = calls.stats();
        if (s.moved != 3 || s.direct != 10) return 11;
        // Steam hands out one object. Another one is left alone.
        Steam second;
        if (calls.over(&steam) != &calls || calls.over(&second) != &second) return 12;
    }
    {
        // Any other call waits for the ones before it.
        Steam steam;
        Later calls;
        const auto game = static_cast<Interface*>(calls.over(&steam));
        runGame(game);
        game->frame();
        if (steam.calls != std::vector<std::string>{inOrder[0], inOrder[1], inOrder[2], "frame"}) return 20;
        if (steam.threads[0] == steam.threads[3] || steam.threads[3] != GetCurrentThreadId()) return 21;
    }
    {
        // The game asks nothing more of a Steam Input that did not start.
        Steam steam;
        steam.works = false;
        Later calls;
        runGame(calls.over(&steam));
        calls.wait();
        if (steam.calls != std::vector<std::string>{"start 0"}) return 30;
    }
    {
        // Code that may use the results gets them.
        Steam steam;
        steam.works = false;
        Later calls;
        const auto game = static_cast<Interface*>(calls.over(&steam));
        if (game->start(false) || game->manifest("steam_input_manifest.vdf") || game->controllers(found) != 3 || steam.calls != inOrder) return 35;
        const auto s = calls.stats();
        if (s.moved || s.direct != 3 || !s.strange) return 36;
    }
    {
        // An observer that comes first leaves everything in place.
        Steam steam;
        Later calls;
        calls.wait();
        runGame(calls.over(&steam));
        if (printed != 3 || steam.calls != inOrder) return 40;
        for (const auto t : steam.threads) if (t != GetCurrentThreadId()) return 41;
        const auto s = calls.stats();
        if (s.moved || s.direct != 3 || s.blocked) return 42;
    }
    {
        // The calls move only if exactly this code makes them.
        const auto moves = [&] {
            Steam steam;
            steam.delay = 0;
            Later calls;
            runGame(calls.over(&steam));
            calls.wait();
            const auto s = calls.stats();
            if (steam.calls != inOrder || s.moved + s.direct != 3 || s.strange != (s.moved == 0) || printed != (s.moved ? 0 : 3)) std::exit(43);
            return s.moved == 3;
        };
        if (!moves()) return 44;
        // Another function of Steam Input, another use of the number, another end.
        for (const std::size_t at : {63, 91, 108}) {
            gameCode[at] ^= 2;
            const bool same = goesOn(gameCode + 31);
            gameCode[at] ^= 2;
            if (same) return 45;
        }
        manifestName[0] = 'S';
        const bool otherFile = goesOn(gameCode + 31);
        manifestName[0] = 's';
        format[1] = '$';
        const bool otherText = moves();
        format[1] = '#';
        if (otherFile || otherText || !moves() || goesOn(gameCode) || goesOn(nullptr) || goesOn(GetModuleHandleW(L"ntdll.dll"))) return 46;
    }
    {
        // Other code that asks while the game's calls still run gets what Steam says.
        Steam steam;
        Later calls;
        const auto other = static_cast<Interface*>(calls.over(&steam));
        runGame(other);
        std::uint64_t mine[16]{};
        if (other->controllers(mine) != 3 || mine[15] != 115) return 47;
        if (steam.calls.size() != 4 || calls.stats().moved != 3 || calls.stats().direct != 1) return 48;
    }
    {
        // The same if the other code comes between two calls of the game.
        Steam steam;
        Later calls;
        const auto other = static_cast<Interface*>(calls.over(&steam));
        between = [&] { if (other->manifest("mine.vdf")) std::exit(49); };
        runGame(other);
        between = nullptr;
        calls.wait();
        if (steam.calls != std::vector<std::string>{"start 0", "manifest mine.vdf", "manifest steam_input_manifest.vdf", "controllers"} || printed != 3) return 49;
    }
    // Without Steam in the import table nothing changes.
    if (install() || restore() || finder.attached) return 50;
    {
        // One mod changed an import before, another one does so after.
        static Steam steam;
        static int mods[2];
        static constexpr auto steamFinds = +[](int user, const char* name) -> void* { return user == 7 && name ? &steam : nullptr; };
        static constexpr auto runs = +[] {};
        static constexpr auto creates = +[](HINSTANCE a, DWORD b, REFIID, void** c, IUnknown*) -> HRESULT { ++mods[0]; *c = a; return static_cast<HRESULT>(b); };
        static constexpr auto lists = +[](const GUID*, const wchar_t*, HWND, DWORD flags) -> HANDLE { return reinterpret_cast<HANDLE>(std::uintptr_t{flags}); };
        static constexpr auto states = +[](DWORD user, void*) -> DWORD { return user + 1; };
        static constexpr auto abilities = +[](DWORD user, DWORD flags, void*) -> DWORD { return user + flags; };
        void* slots[]{reinterpret_cast<void*>(runs), reinterpret_cast<void*>(creates), reinterpret_cast<void*>(lists), reinterpret_cast<void*>(states),
                      reinterpret_cast<void*>(abilities), reinterpret_cast<void*>(steamFinds)};
        void* before[std::size(slots)];
        std::ranges::copy(slots, before);
        for (std::size_t i = 0; i < std::size(observers); ++i) observers[i].call.slot = &slots[i];
        finder.slot = &slots[std::size(observers)];
        if (!attach()) return 51;
        static decltype(states) below = reinterpret_cast<decltype(states)>(slots[3]);
        slots[3] = reinterpret_cast<void*>(+[](DWORD user, void* out) -> DWORD { ++mods[1]; return below(user, out) + 10; });

        if (reinterpret_cast<Find>(slots[5])(7, "SteamInput005") != &steam || reinterpret_cast<Find>(slots[5])(8, version)) return 52;
        const auto game = static_cast<Interface*>(reinterpret_cast<Find>(slots[5])(7, version));
        if (static_cast<void*>(game) != &later) return 53;
        runGame(game);
        if (!steam.calls.empty()) return 53;
        void* made{};
        const auto result = reinterpret_cast<decltype(creates)>(slots[1])(reinterpret_cast<HINSTANCE>(0x1234), 0x800, IID_IUnknown, &made, nullptr);
        if (steam.calls != inOrder || result != 0x800 || made != reinterpret_cast<void*>(0x1234) || mods[0] != 1) return 54;
        // The function below the later mod stays and passes every call on.
        const auto top = slots[3];
        if (restore() != 1 || slots[3] != top || finder.attached) return 55;
        slots[3] = before[3];
        if (!std::ranges::equal(slots, before)) return 56;
        if (reinterpret_cast<decltype(states)>(top)(2, nullptr) != 13 || mods[1] != 1) return 57;
    }
    std::puts("PASS Steam Input on another thread: order, arguments, results, waiting, failure, late start, other code that asks before, between and after, other mods");
    return 0;
}
