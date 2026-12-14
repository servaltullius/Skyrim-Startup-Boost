"""Materialize a local test build from tracked LoadAccel 0.3.3 files only."""
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]
SOURCE = ROOT / ".local/LoadAccel"
OUT = ROOT / ".local/loadOut"
REV = "1f3995cc99cb327a91ea48c312741348bbd08052"


def upstream(*args):
    return subprocess.check_output(["git", "-C", str(SOURCE), *args])


def patch(path, before, after):
    p = OUT / "src" / path
    s = p.read_text("utf-8")
    if s.count(before) != 1:
        raise ValueError(f"{path}: unexpected upstream text {before!r}")
    p.write_text(s.replace(before, after), encoding="utf-8")


def prepare():
    for path in upstream("ls-tree", "-r", "--name-only", REV, "src", "tests").decode().splitlines():
        dest = OUT / path
        dest.parent.mkdir(exist_ok=True, parents=True)
        dest.write_bytes(upstream("show", REV + ":" + path))
    for dest, src in (("src/VerifiedSearch.h", "VerifiedSearch.h"), ("tests/search_test.cpp", "search_test.cpp")):
        (OUT / dest).write_bytes(Path(__file__).with_name(src).read_bytes())
    patch("LargeRefCore.h", "#include <array>", '#include "VerifiedSearch.h"\n#include <array>')
    patch("LargeRefCore.h", "The ground truth, at the engine's cost:", "Live membership check:")
    patch("LargeRefCore.h", "\t\tconst auto same = [=]", """#if defined(_MSC_VER) && defined(_M_X64)
        if (verified_search::enabled()) {
            return verified_search::contains(a_data.filtered, a_formID) ||
                   verified_search::contains(a_data.full, a_formID);
        }
#endif
        const auto same = [=]""")
    # A fast validation walk no longer models the original engine's cost.
    patch("LargeRefs.cpp", "const double saved = sampled ? Seconds(stats.sampledTicks.load()) / static_cast<double>(sampled) * static_cast<double>(skipped) : 0.0;", "")
    patch("LargeRefs.cpp", "engine time saved about {:.2f} s (extrapolated from {} sampled walks)", "{} sampled walks")
    patch("LargeRefs.cpp", "saved, sampled);", "sampled);")
    patch("main.cpp", '#include "PCH.h"', '#include "PCH.h"\n#include "VerifiedSearch.h"')
    patch("main.cpp", "loadaccel::InitClock();", '''loadaccel::InitClock();
    logs::info("VerifiedSearch v1: {}", verified_search::enabled() ? "AVX512F" : "scalar");''')
    if "--audit" in sys.argv:
        patch("LargeRefCore.h", "return verified_search::contains(a_data.filtered, a_formID)", "const bool vectorResult = verified_search::contains(a_data.filtered, a_formID)")
        patch("LargeRefCore.h", "verified_search::contains(a_data.full, a_formID);", """verified_search::contains(a_data.full, a_formID);
            const auto equals = [=](std::uint32_t id) { return id == a_formID; };
            const bool reference = WalkMap(a_data.filtered, equals) || WalkMap(a_data.full, equals);
            verified_search::checks.fetch_add(1, std::memory_order_relaxed);
            if (reference != vectorResult) verified_search::different.fetch_add(1, std::memory_order_relaxed);
            return reference;""")
        patch("VerifiedSearch.h", "#include <cstdint>", "#include <cstdint>\n#include <atomic>")
        patch("VerifiedSearch.h", "    inline bool available()", """    inline std::atomic_uint64_t checks{}, different{};
    inline bool available()""")
        patch("main.cpp", 'Summaries("kDataLoaded");', '''logs::info("VerifiedSearch audit checks={} different={}", verified_search::checks.load(), verified_search::different.load());
            Summaries("kDataLoaded");''')
    (OUT / "Version.cpp").write_text('''#include "PCH.h"
SKSEPluginInfo(
    .Version = REL::Version{ 0, 3, 3, 0 },
    .Name = "LoadAccel"sv,
    .Author = "LoadAccel / local VerifiedSearch test"sv,
    .StructCompatibility = SKSE::StructCompatibility::Dependent,
    .RuntimeCompatibility = { SKSE::RUNTIME_SSE_1_6_1170 }
)
''', encoding="utf-8")


if __name__ == "__main__":
    prepare()
