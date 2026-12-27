#include "../startup/suite/SuiteConfig.h"
#include <fstream>
#include <iterator>
#include <algorithm>
#include <cstdio>
#ifdef STARTUP_MENU_FACES
#include "../startup/fonts/MenuFields.h"
#endif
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
#ifdef STARTUP_PLUGIN_MEMORY
static_assert(moduleCount == 31);
#elif defined(STARTUP_ADDRESS_LISTS)
static_assert(moduleCount == 30);
#elif defined(STARTUP_STEAM_INPUT)
static_assert(moduleCount == 29);
#elif defined(STARTUP_MISSING_FILES)
static_assert(moduleCount == 28);
#elif defined(STARTUP_LIVE_WALK)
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
#ifdef STARTUP_MENU_FACES
namespace MenuFaceControl {
    // Every order of the seven prepared requests with every set of recompressed
    // libraries. Checking each step also covers sessions that end early.
    bool holds() {
        constexpr unsigned source[]{0, 1, 0, 2, 2, 3, 3};
        unsigned order[]{0, 1, 2, 3, 4, 5, 6};
        do {
            for (unsigned layouts = 0; layouts < 16; ++layouts) {
                unsigned checked{}, used{}, verified{};
                for (auto index : order) {
                    const auto bit = 1u << source[index];
                    const bool compare = startup::suite::MenuFaces::needsComparison(
                        false, checked, index, (layouts & bit) && !(verified & bit));
                    if (!startup::suite::MenuFaces::needsComparison(true, checked, index, false)) return false;
                    // Request 0 is compared even when other requests came first.
                    if (!index && !compare) return false;
                    if (compare) { ++checked; verified |= bit; }
                    else if (!checked || ((layouts & bit) && !(verified & bit))) return false;
                    else ++used;
                }
                if (checked + used != 7) return false;
                // The stock setup starts with request 0 and still reuses the other six.
                if (!order[0] && !layouts && checked != 1) return false;
            }
        } while (std::next_permutation(std::begin(order), std::end(order)));
        std::puts("PASS MenuFaces: 5040 orders compare before the first reuse");
        return true;
    }
}
#endif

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
#ifdef STARTUP_MISSING_FILES
    // On without a section, so an INI from before 1.2.3.13 gets it too.
    if (!parseConfig(text).config.allows(Module::MissingFiles)) return 24;
    text += "\n[MissingFiles]\nEnabled=1\n";
#endif
#ifdef STARTUP_STEAM_INPUT
    if (!parseConfig(text).config.allows(Module::SteamInput)) return 25;
    text += "\n[SteamInput]\nEnabled=1\n";
#endif
#ifdef STARTUP_ADDRESS_LISTS
    if (!parseConfig(text).config.allows(Module::AddressLists)) return 26;
    text += "\n[AddressLists]\nEnabled=1\n";
#endif
#ifdef STARTUP_PLUGIN_MEMORY
    if (!parseConfig(text).config.allows(Module::PluginMemory)) return 27;
    text += "\n[PluginMemory]\nEnabled=1\n";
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
#ifdef STARTUP_MENU_FACES
    if (!MenuFaceControl::holds()) return 19;
#endif
#ifdef STARTUP_RUNTIME_170104
    static_assert(std::ranges::find(native104, Module::CompassWait) != native104.end());
    static_assert(std::ranges::find(native104, Module::RaceModelProbe) == native104.end());
#endif
    std::printf("PASS Universal: all %zu enabled, individual opt-outs honored\n", moduleCount);
}
