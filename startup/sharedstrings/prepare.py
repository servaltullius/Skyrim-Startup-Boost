"""Folded index for both ASCII queries. Preserve original case-sensitive equality."""
from pathlib import Path
import sys
HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
sys.path.insert(0,str(ROOT))
from startup.stringpool.prepare import prepare, SOURCE, BASE, DIGEST
from startup.traversal.prepare import edit


def patch(s):
    s=edit(s,'#include "string_pool_fast.h"','#include "string_pool_fast.h"\n#include "ExactIndex.h"')
    first='        struct Stripe\n'
    s=edit(s,first,r'''        namespace ss = ::startup::sharedstrings;
        ss::Mode g_sharedMode = ss::Mode::off;
        std::atomic<bool> g_stopped{false};
        ss::Mode SharedChoice() noexcept
        {
            auto marker = [](const wchar_t* path) {
                const auto attr = GetFileAttributesW(path);
                if (attr == INVALID_FILE_ATTRIBUTES) {
                    const auto error = GetLastError();
                    return (error == ERROR_FILE_NOT_FOUND || error == ERROR_PATH_NOT_FOUND) ? 0 : -1;
                }
                return (attr & (FILE_ATTRIBUTE_DIRECTORY | FILE_ATTRIBUTE_REPARSE_POINT)) ? -1 : 1;
            };
            const auto before = GetLastError();
            const auto check = marker(L"Data\\SKSE\\Plugins\\SkyrimStartupSharedStrings.audit");
            const auto fast = marker(L"Data\\SKSE\\Plugins\\SkyrimStartupSharedStrings.fast");
            SetLastError(before);
            return ss::choose(check, fast);
        }

'''+first)
    s=edit(s,'            SpEntryMap csMap;', '            SpEntryMap csMap;\n            ss::Counts sharedStats;')
    s=edit(s,'        g_globalOn.store(true,','        g_sharedMode = SharedChoice();\n        g_globalOn.store(true,')
    # A regular build or audit can construct the original CS index. The shared
    # build keeps csBuilt false for every stripe, including background work.
    s=edit(s,'        g_allowCsBuild.store(true, std::memory_order_release);',
           '''        g_allowCsBuild.store(true, std::memory_order_release);
        if (g_sharedMode == ss::Mode::shared) return;''')
    marker='            const char* oldStr = *outStrPtr;'
    s=edit(s,marker,'''            std::uint32_t checkedLen = 0;
            bool checkedAscii = false;
            std::uint64_t sharedCI = 0, sharedCS = 0;
            if (g_sharedMode != ss::Mode::off) {
                sharedCI = HashCI(bCI, text, checkedLen, checkedAscii);
                if (!checkedAscii || checkedLen != len) {
                    o_LookupCS(outStrPtr, text);
                    return;
                }
                sharedCS = HashCI(bCS, text, checkedLen, checkedAscii);
            }
'''+marker)
    for suffix,raw,assign in [('CI','ci','SpEntry* '),('CS','cs','')]:
        s=edit(s,f'''            if (!st{suffix}.csBuilt) BuildCsMapLocked(b{suffix} & 31u, st{suffix});
            {assign}hit = FindCSLocked(st{suffix}, b{suffix}, hCS_{raw}, text, len);''',
               f'''            {assign}hit = ss::lookup(g_sharedMode, st{suffix}.ciMap.slots, g_pool->buckets[b{suffix}], kWideBit,
                text, b{suffix}, shared{suffix}, g_headTracker.NeedsMissWalk(b{suffix}, g_pool->buckets[b{suffix}]),
                st{suffix}.sharedStats, g_stopped, [&]() {{
                    if (!st{suffix}.csBuilt) BuildCsMapLocked(b{suffix} & 31u, st{suffix});
                    return FindCSLocked(st{suffix}, b{suffix}, hCS_{raw}, text, len);
                }});''')
    s=edit(s,'            std::size_t ciUsed = 0, csUsed = 0, totalBytes = 0;',
           '''            std::size_t ciUsed = 0, csUsed = 0, totalBytes = 0, extraBytes = 0;
            ss::Counts sharedTotals;''')
    s=edit(s,'                csUsed += st.csMap.used;', '''                csUsed += st.csMap.used;
                extraBytes += st.csMap.slots.size() * sizeof(SpSlot);
                sharedTotals.add(st.sharedStats);''')
    return edit(s,'            Log("[BSStringPoolFast] SUMMARY at %s:',
        '''            Log("[SharedString1] at %s pid=%lu mode=%u stopped=%u probes=%llu matched=%llu verified=%llu different=%llu direct=%llu ambiguous=%llu shifted=%llu extra=%zu",
                when, GetCurrentProcessId(), static_cast<unsigned>(g_sharedMode), static_cast<unsigned>(g_stopped.load()),
                sharedTotals.probes, sharedTotals.matched, sharedTotals.verified, sharedTotals.different,
                sharedTotals.direct, sharedTotals.ambiguous, sharedTotals.shifted, extraBytes);
            Log("[BSStringPoolFast] SUMMARY at %s:''')

if __name__=='__main__':
    if len(sys.argv)!=2:raise ValueError('new output directory')
    prepare(ROOT/'.local/audit8/FasterSaveAndStartupLoading',Path(sys.argv[1]),
            transform=patch,header=HERE/'ExactIndex.h')
