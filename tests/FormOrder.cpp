// FormArray718BatchReverse and its comparison: the same order as the game, and an array without data is an anomaly.
#include <Windows.h>
#include "form_array_batch/form_array_batch.h"
#include <algorithm>
#include <cstdio>
#include <stdexcept>
#include <string>
#include <vector>

using namespace plo::formbatch;
#define CHECK(x) do { if (!(x)) throw std::runtime_error("line " + std::to_string(__LINE__) + ": " #x); } while (0)

namespace {
    struct Form { char before[0x14]; std::uint32_t id; };
    struct Game {
        BstPtrArray array;
        std::vector<void*> memory = std::vector<void*>(1000);
        std::vector<Form> forms = std::vector<Form>(1000);
        std::uint32_t made{};
        Game() { array.data = memory.data(); }
        void add(std::uint32_t count, bool atEnd) {
            for (; count; --count) {
                forms[made].id = 0x01000800 + made;
                const auto end = array.data + array.size++;
                if (!atEnd) std::move_backward(array.data, end, end + 1);
                *(atEnd ? end : array.data) = &forms[made++];
            }
        }
    };
    std::uint8_t atEnd;
    void (*file)(Game&);
    std::uintptr_t construct(void* game, void*, std::uint8_t) { file(*static_cast<Game*>(game)); return 7; }

    Stats run(Game& game, bool audit, std::initializer_list<void(*)(Game&)> files) {
        FormArrayBatchCore core;
        Config config;
        config.audit = audit;
        core.Configure({&construct, &atEnd, offsetof(Game, array), nullptr}, config);
        core.SetActive(true);
        for (const auto each : files) {
            file = each;
            CHECK(core.ConstructObjectList(&game, nullptr, 0) == 7 && !atEnd);
        }
        return core.GetStats();
    }
}

int main() try {
    const auto one = [](Game& game) { game.add(1, atEnd); };
    const auto many = [](Game& game) { game.add(300, atEnd); };
    const auto none = [](Game&) {};
    const auto lost = [](Game& game) { game.array.data = nullptr; };
    const auto emptied = [](Game& game) { game.array = {}; };
    const auto shrunk = [](Game& game) { game.array.size -= 5; };
    const auto sorted = [](Game& game) { game.add(2, false); std::reverse(game.array.data, game.array.data + game.array.size); };

    Game plain, fast;
    const auto a = run(plain, true, {many, none, one, many}), b = run(fast, false, {many, none, one, many});
    CHECK(a.size == 601 && a.calls == 4 && a.batched == 601 && !a.anomalies);
    CHECK(b.size == a.size && b.order == a.order && b.calls == a.calls && b.batched == a.batched && !b.anomalies);
    for (std::uint32_t i = 0; i < a.size; ++i)
        CHECK(static_cast<Form*>(plain.array.data[i])->id == static_cast<Form*>(fast.array.data[i])->id);
    std::swap(fast.memory[3], fast.memory[4]);
    CHECK(run(fast, false, {none}).order != a.order);
    fast.memory[3] = nullptr;
    CHECK(run(fast, true, {none}).order != a.order);

    { Game game; CHECK(run(game, true, {many, sorted}).anomalies == 1); }
    { Game game; CHECK(run(game, true, {many, shrunk}).anomalies == 1); }
    for (const bool audit : {true, false}) {
        Game game;
        CHECK(!run(game, audit, {none}).anomalies);
        CHECK(!run(game, audit, {emptied}).anomalies);
    }
    for (const bool audit : {true, false}) {
        Game game;
        const auto stats = run(game, audit, {many, lost});
        CHECK(stats.size == 300 && stats.anomalies == std::uint64_t(audit));  // Upstream looks at the data only after new forms.
    }
    {
        Game game;
        game.array = {nullptr, 0, 0, 1};
        const auto stats = run(game, true, {none, none});
        CHECK(stats.size == 1 && stats.anomalies == 2);
        CHECK(run(game, true, {[](Game& late) { late.array.data = late.memory.data(); }}).anomalies == 1);
    }
    std::puts("PASS form order: the comparison, the faster way, other changes and arrays without data");
    return 0;
} catch (const std::exception& error) {
    std::fprintf(stderr, "FAIL form order: %s\n", error.what());
    return 1;
}
