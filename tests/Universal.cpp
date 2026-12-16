#include "../startup/suite/SuiteConfig.h"
#include <fstream>
#include <iterator>
#include <cstdio>
using namespace startup::suite;
static_assert(moduleCount == 19);
static_assert(moduleNames[static_cast<std::size_t>(Module::OarBatch)] == "OarBatch");
int main() {
    std::ifstream ini("startup/suite/Universal.ini");
    if (!ini) return 1;
    const std::string text{std::istreambuf_iterator<char>{ini}, {}};
    const auto parsed = parseConfig(text);
    if (parsed.invalidValues || !parsed.config.discoverRoots || !parsed.config.reuseFileAttributes) return 2;
    for (std::size_t i = 0; i < moduleCount; ++i) {
        const auto id = static_cast<Module>(i);
        if (!text.contains("[" + std::string(moduleNames[i]) + "]") || !parsed.config.allows(id)) return 3;
        const auto off = parseConfig(text + "\n[" + std::string(moduleNames[i]) + "]\nEnabled=0\n");
        if (off.config.allows(id)) return 4;
    }
    std::puts("PASS Universal: all 19 enabled, individual opt-outs honored");
}
