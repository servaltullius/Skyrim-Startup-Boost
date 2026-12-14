"""Produce an out-of-tree PGLite 2.5.0 integration for a local A/B test."""
import argparse
import hashlib
from pathlib import Path

INPUTS={
    'PGLite/src/Plan.cpp':'963a9e36bfb9aad1281619901203159ac734717678ded1467957307630bb5946',
    'PGLib/src/PGDirectory.cpp':'0b0e11fc31116086fcd9455c9d4797cf4d9b38c3d9f9e6f070ae7a299381f29c',
    'PGLite/CMakeLists.txt':'c7b0c617c27e6edf7afecb9b5b5035e7aa7fbacf13bd95ddd4c2da3388917433',
}
PREPASS=r"""
    const auto hasSwitch = [](const wchar_t* file) {
        const auto bits = ::GetFileAttributesW(file);
        return bits != INVALID_FILE_ATTRIBUTES && !(bits & FILE_ATTRIBUTE_DIRECTORY);
    };
    const bool trial = hasSwitch(L"Data\\SKSE\\Plugins\\SkyrimStartupPatterns.fast");
    const bool audit = hasSwitch(L"Data\\SKSE\\Plugins\\SkyrimStartupPatterns.audit");
    using BatchClock = std::chrono::steady_clock;
    const auto batchStart = BatchClock::now();
    const auto locale = ::GetThreadLocale();
    const auto& input = std::as_const(paths);
    const auto results = (trial != audit) ? startup::patterns::classify(input.size(), [&](std::size_t i) {
        if ((i & 127) == 0 && ::GetThreadLocale() != locale) throw std::runtime_error("inconsistent locale");
        return isExcluded(input.at(i));
    }) : startup::patterns::Batch{};
    const auto batchEnd = BatchClock::now();
    std::size_t checked = 0, mismatch = 0, reused = 0, native = 0;
    // Complete comparison once. On subsequent runs compare a sample before any edits.
    if (results.ready(input.size())) {
        for (std::size_t i = 0; i < input.size(); i += audit ? 1 : 97) {
            ++checked;
            if ((results.flags.at(i) != 0) != isExcluded(input.at(i))) ++mismatch;
        }
    }
    const bool useBatch = trial && !audit && checked && !mismatch && results.ready(input.size());
    const auto applyStart = BatchClock::now();
    std::uint64_t signature = 14695981039346656037ull;
    const auto covered = [&](std::size_t i) {
        if (useBatch) ++reused; else ++native;
        const auto value = useBatch ? results.flags.at(i) != 0 : isExcluded(input.at(i));
        signature = (signature ^ (static_cast<std::uint64_t>(i) * 2 + (value ? 1 : 0))) * 1099511628211ull;
        return value;
    };
"""
REPORT=r"""
    const auto applyEnd = BatchClock::now();
    const auto elapsedUs = [](auto start, auto end) {
        return std::chrono::duration_cast<std::chrono::microseconds>(end - start).count();
    };
    Logger::info("PatternBatch1 pid={} tid={} audit={} fast={} items={} workers={} checked={} mismatch={} "
                 "reused={} native={} signature={} batch_us={} compare_us={} plan_us={}",
                 ::GetCurrentProcessId(), ::GetCurrentThreadId(), int(audit), int(trial), paths.size(), results.workers,
                 checked, mismatch, reused, native, signature, elapsedUs(batchStart, batchEnd),
                 elapsedUs(batchEnd, applyStart), elapsedUs(applyStart, applyEnd));
"""

def once(src,old,new):
    if src.count(old)!=1:raise ValueError('Unexpected source: '+old[:48])
    return src.replace(old,new)


def render(src):
    src=once(src,'#include "Plan.hpp"','#include "Plan.hpp"\n#include "Batch.h"\n#include <Windows.h>\n#include <chrono>\n#include <stdexcept>\n#include <utility>')
    src=once(src,'    std::ranges::sort(paths);','    std::ranges::sort(paths);\n'+PREPASS)
    src=once(src,'    for (const auto& path : paths) {\n        if (planned.contains(path))',
             '    for (std::size_t batchIndex=0; batchIndex<paths.size(); ++batchIndex) {\n'
             '        const auto& path=paths.at(batchIndex);\n        if (planned.contains(path))')
    src=once(src,'        if (isExcluded(path)) {','        if (covered(batchIndex)) {')
    marker='    Logger::info("Planned {} mesh families'
    src=once(src,marker,REPORT+marker)
    return src


def prepare(repo,output):
    inputs={}
    for filename,sha in INPUTS.items():
        data=(repo/filename).read_text(encoding='utf-8')
        if hashlib.sha256(data.encode()).hexdigest()!=sha:raise ValueError('Wrong upstream '+filename)
        inputs[filename]=data
    if output.resolve().is_relative_to(repo.resolve()):
        raise ValueError('Output must be outside the upstream checkout')
    generated=render(inputs['PGLite/src/Plan.cpp'])
    output.mkdir(parents=True,exist_ok=True)
    target=output/'Plan.cpp'
    if not target.exists():
        with target.open('x',encoding='utf-8',newline='\n') as f:f.write(generated)
    if generated!=target.read_text(encoding='utf-8'):raise ValueError('Changed local trial file')
    print(hashlib.sha256(generated.encode()).hexdigest())


if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('repo',type=Path)
    p.add_argument('output',type=Path)
    args=p.parse_args()
    prepare(args.repo,args.output)
