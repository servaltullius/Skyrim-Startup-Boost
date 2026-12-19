#include "../startup/suite/SuiteConfig.h"
#include <fstream>
#include <iterator>
#include <cstdio>
#ifdef STARTUP_RACE_PROBE
#include "../startup/suite/RaceProbeOwner.h"
#include <thread>
#include <memory>
#endif
using namespace startup::suite;
#ifdef STARTUP_ARCHIVE_TRIAL
#include "ArchivePages.h"
#ifdef STARTUP_OAR_NAME_SCAN
#include "OarNameScan.h"
#ifdef STARTUP_LIVE_WALK
static_assert(moduleCount == 27);
#elif defined(STARTUP_MENU_FACES)
static_assert(moduleCount == 26);
#elif defined(STARTUP_IMAGE_TRIAL)
static_assert(moduleCount == 25);
#elif defined(STARTUP_PG_RULES)
static_assert(moduleCount == 24);
#elif defined(STARTUP_MODEX_CELLS)
static_assert(moduleCount == 23);
#else
static_assert(moduleCount == 22);
#endif
#elif defined(STARTUP_OAR_LENGTH)
#include "OarStringLength.h"
static_assert(moduleCount == 22);
#else
static_assert(moduleCount == 21);
#endif
#elif defined(STARTUP_RACE_PROBE)
static_assert(moduleCount == 20);
#else
static_assert(moduleCount == 19);
#endif
static_assert(moduleNames[static_cast<std::size_t>(Module::OarBatch)] == "OarBatch");
int main() {
    std::ifstream ini("startup/suite/Universal.ini");
    if (!ini) return 1;
    std::string text{std::istreambuf_iterator<char>{ini}, {}};
#ifdef STARTUP_RACE_PROBE
    if (parseConfig(text).config.allows(Module::RaceModelProbe)) return 5;
    text += "\n[RaceModelProbe]\nEnabled=1\nAudit=1\n";
    if (!parseConfig(text).config.audit(Module::RaceModelProbe)) return 6;
    struct TestStream { std::shared_ptr<int> stream; };
    using Owner = RaceModelProbe::Owner<TestStream>;
    static thread_local Owner owner;
    TestStream stream{std::make_shared<int>(1)}, other{std::make_shared<int>(2)};
    try {
        Owner::Check check(owner);
        if (!owner.busy()) return 7;
        throw 1;
    } catch (int) {}
    if (owner.busy()) return 8;
    { Owner::Check check(owner); owner.stream=&stream; }
    bool independent{};
    std::thread worker([&] { independent=!owner.busy() && !owner.release(&stream); });
    worker.join();
    if (!independent || !owner.busy() || owner.release(&other) || !other.stream) return 9;
    if (!owner.release(&stream) || stream.stream || owner.busy() || owner.release(&stream)) return 10;
    std::puts("PASS RaceModelProbe: unwind, nested scope, thread isolation, one release");
#endif
#ifdef STARTUP_ARCHIVE_TRIAL
    if (parseConfig(text).config.allows(Module::ArchivePrefetch) || !testArchivePages()) return 11;
    text += "\n[ArchivePrefetch]\nEnabled=1\n";
    if (parseConfig(text).config.embeddedHeaders ||
        !parseConfig(text+"EmbeddedHeaders=1\n").config.embeddedHeaders ||
        parseConfig(text+"ReadPages=1\n").config.embeddedHeaders ||
        parseConfig(text+"EmbeddedHeaders=1\n").config.readArchivePages ||
        parseConfig(text).config.readArchivePages ||
        !parseConfig(text+"ReadPages=1\n").config.readArchivePages ||
        parseConfig(text+"ReadPages=1\nReadPages=0\n").config.readArchivePages ||
        parseConfig(text+"ReadPages=maybe\n").invalidValues!=1 ||
        parseConfig(text+"[General]\nReadPages=1\n").config.readArchivePages) return 13;
#endif
#ifdef STARTUP_OAR_NAME_SCAN
    if (parseConfig(text).config.allows(Module::OarNameScan) || !testOarNameScan()) return 12;
    text += "\n[OarNameScan]\nEnabled=1\n";
#elif defined(STARTUP_OAR_LENGTH)
    if (parseConfig(text).config.allows(Module::OarStringLength) || !testOarStringLength()) return 12;
    text += "\n[OarStringLength]\nEnabled=1\n";
#endif
#ifdef STARTUP_MODEX_CELLS
    if (parseConfig(text).config.allows(Module::ModexCells)) return 14;
    text += "\n[ModexCells]\nEnabled=1\n";
#endif
#ifdef STARTUP_PG_RULES
    if (parseConfig(text).config.allows(Module::PgRules)) return 15;
    text += "\n[PgRules]\nEnabled=1\n";
#endif
#ifdef STARTUP_LIVE_WALK
    if (parseConfig(text).config.allows(Module::LiveWalk)) return 18;
    text += "\n[LiveWalk]\nEnabled=1\n";
#endif
#ifdef STARTUP_MENU_FACES
    if (parseConfig(text).config.allows(Module::MenuFaces)) return 17;
    text += "\n[MenuFaces]\nEnabled=1\n";
#endif
#ifdef STARTUP_IMAGE_TRIAL
    if (parseConfig(text).config.allows(Module::Images)) return 16;
    text += "\n[Images]\nEnabled=1\n";
#endif
    const auto parsed = parseConfig(text);
    if (parsed.invalidValues || !parsed.config.discoverRoots || !parsed.config.reuseFileAttributes) return 2;
    for (std::size_t i = 0; i < moduleCount; ++i) {
        const auto id = static_cast<Module>(i);
        if (!text.contains("[" + std::string(moduleNames[i]) + "]") || !parsed.config.allows(id)) return 3;
        const auto off = parseConfig(text + "\n[" + std::string(moduleNames[i]) + "]\nEnabled=0\n");
        if (off.config.allows(id)) return 4;
    }
    std::printf("PASS Universal: all %zu enabled, individual opt-outs honored\n", moduleCount);
}
