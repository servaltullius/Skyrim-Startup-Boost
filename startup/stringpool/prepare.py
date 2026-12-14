"""Build a separate local source tree with one opt-in string pool comparison.

Only the exact upstream revision is accepted. No files in the checkout or
in the live mod list are changed. Run with -B.
"""
from hashlib import sha256
from pathlib import Path
import argparse
import shutil
import subprocess

BASE = 'ea3437b8a99acb39129d6c5b231f341d8e692618'
SOURCE = Path('src/string_pool_fast/string_pool_fast.cpp')
DIGEST = '09f45c0bc5ba95a31edb40796405006f96db3532c8a0335f8d3948d81c5e827a'
HERE = Path(__file__).resolve().parent


def patch(source):
    def change(before, after):
        nonlocal source
        if source.count(before) != 1:
            raise ValueError('unexpected upstream code ' + before[:65])
        source = source.replace(before, after)

    change('#include "string_pool_fast.h"', '#include "string_pool_fast.h"\n#include "Exact.h"')
    change('        struct Stripe\n', r'''        namespace exact = ::startup::strings;
        exact::Mode g_exactMode = exact::Mode::disabled;

        exact::Mode ReadExactMode() noexcept
        {
            auto marker = [](const wchar_t* path) {
                const auto value = GetFileAttributesW(path);
                if (value == INVALID_FILE_ATTRIBUTES) {
                    const auto error = GetLastError();
                    return (error == ERROR_FILE_NOT_FOUND || error == ERROR_PATH_NOT_FOUND) ? 0 : -1;
                }
                return (value & (FILE_ATTRIBUTE_DIRECTORY | FILE_ATTRIBUTE_REPARSE_POINT)) ? -1 : 1;
            };
            const int audit = marker(L"Data\\SKSE\\Plugins\\SkyrimStartupStrings.audit");
            const int fast = marker(L"Data\\SKSE\\Plugins\\SkyrimStartupStrings.fast");
            if (audit < 0 || fast < 0) return exact::Mode::disabled;
            return exact::choose(audit == 1, fast == 1);
        }

        struct Stripe
''')
    change('            SpEntryMap csMap;', '''            SpEntryMap csMap;
            exact::Counts exactCounts;''')
    for suffix, pick, assign in [('CI','ci','SpEntry* '), ('CS','cs','')]:
        change(f'''            if (!st{suffix}.csBuilt) BuildCsMapLocked(b{suffix} & 31u, st{suffix});
            {assign}hit = FindCSLocked(st{suffix}, b{suffix}, hCS_{pick}, text, len);''',
               f'''            {assign}hit = exact::select(g_exactMode, g_pool->buckets[b{suffix}], kWideBit, text,
                st{suffix}.exactCounts, [&]() {{
                    if (!st{suffix}.csBuilt) BuildCsMapLocked(b{suffix} & 31u, st{suffix});
                    return FindCSLocked(st{suffix}, b{suffix}, hCS_{pick}, text, len);
                }});''')
    change('        g_globalOn.store(true,', '''        g_exactMode = ReadExactMode();
        g_globalOn.store(true,''')
    change('        g_allowCsBuild.store(true, std::memory_order_release);',
           '''        g_allowCsBuild.store(true, std::memory_order_release);
        if (g_exactMode == exact::Mode::fast) return;''')
    change('            std::size_t ciUsed = 0, csUsed = 0, totalBytes = 0;',
           '''            std::size_t ciUsed = 0, csUsed = 0, totalBytes = 0, indexedBytes = 0;
            exact::Counts counts;''')
    change('                csUsed += st.csMap.used;', '''                csUsed += st.csMap.used;
                indexedBytes += st.csMap.slots.size() * sizeof(SpSlot);
                counts.add(st.exactCounts);''')
    change('            Log("[BSStringPoolFast] SUMMARY at %s:',
           '''            Log("[ExactPool] at %s mode=%u checks=%llu different=%llu matched=%llu visited=%llu csBytes=%zu indexed=%zu",
                when, static_cast<unsigned>(g_exactMode),
                static_cast<unsigned long long>(counts.examined), static_cast<unsigned long long>(counts.differences),
                static_cast<unsigned long long>(counts.found), static_cast<unsigned long long>(counts.traversed),
                indexedBytes, csUsed);
            Log("[BSStringPoolFast] SUMMARY at %s:''')
    return source


def prepare(origin, target, *, transform=patch, header=HERE/'Exact.h'):
    def git(*args):
        return subprocess.check_output(['git', '-C', str(origin), *args], text=True).strip()

    if git('rev-parse', 'HEAD') != BASE or git('status', '--porcelain', '--untracked-files=all'):
        raise ValueError('expected a clean upstream checkout at ' + BASE)
    buf = (origin / SOURCE).read_bytes()
    if sha256(buf).hexdigest() != DIGEST:
        raise ValueError('source digest')
    body = transform(buf.decode('utf-8').replace('\r\n', '\n'))
    if target.exists() or target.resolve().is_relative_to(origin.resolve()):
        raise ValueError('choose a new independent directory')
    target.mkdir(parents=True)
    # Exclude .git, assets, local settings and any untracked files.
    for rel in git('ls-files','--','src','tests','LICENSE','CMakeLists.txt').splitlines():
        orig = origin / rel
        if orig.is_symlink() or not orig.resolve().is_relative_to(origin.resolve()):
            raise ValueError('source link')
        dst = target / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(orig, dst)
    extra = (target / SOURCE).with_name(header.name)
    if extra.exists() or extra.is_symlink():
        raise ValueError('unexpected duplicate header')
    shutil.copyfile(header, extra)
    (target / SOURCE).write_text(body, encoding='utf-8')
    print(sha256((target / SOURCE).read_bytes()).hexdigest())


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('origin', type=Path)
    parser.add_argument('target', type=Path)
    args = parser.parse_args()
    prepare(args.origin, args.target)
