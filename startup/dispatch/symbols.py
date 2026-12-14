"""Attribute loader CPU samples to named functions using the four local mod PDBs."""

import argparse
from collections import Counter
import json
from pathlib import Path
import subprocess
from analyze import TRIAL, OUT, digest, read, expect
from perf.analyze import parse


def symbols(binary, counts):
    # Keep function names only. Do not copy paths or debug files into the report.
    addrs = sorted(counts)
    result = subprocess.run(
        ["llvm-symbolizer", "--relative-address", f"--obj={binary}", "--no-inlines", "--output-style=JSON"],
        input="".join(hex(a) + "\n" for a in addrs),
        encoding="utf-8",
        errors="replace",
        capture_output=True,
        check=True,
    )
    identified = Counter()
    for addr, line in zip(addrs, result.stdout.splitlines(), strict=True):
        x = json.loads(line)
        expect(int(x["Address"], 16) == addr, "Unmatched address")
        name = x["Symbol"][0]["FunctionName"] or "??"
        identified[name] += counts[addr]
    return identified


def report(modules):
    d = TRIAL / "profile1"
    m = json.loads(read(d / "session.json"))
    tid = json.loads(read(d / "arrival.json"))["tid"]
    hashes = {f["name"].lower(): f["sha256"] for f in json.loads(read(TRIAL / "symbols.json"))}
    bins, total = parse(read(d / "SkyrimStartupProfile.log"), m["game_pid"])
    expect({p.name.lower() for p in modules} == {n for n in hashes if n.endswith(".dll")}, "Different DLLs")
    results = {}
    for path in modules:
        for file in [path, path.with_suffix(".pdb")]:
            expect(digest(file.read_bytes()) == hashes[file.name.lower()], "Changed module or symbols")
        counts = Counter()
        for (stage, epoch, t, module, addr), n in bins.items():
            if stage in (1, 2) and t == tid and module.lower() == path.name.lower():
                counts[addr] += n
        names = symbols(path, counts)
        results[path.name] = dict(
            total=sum(counts.values()),
            nanosvg=sum(v for k, v in names.items() if k.startswith("nsvg")),
            symbols=names.most_common(),
        )
    return dict(
        process_samples=total, mapped=sum(bins.values()), loader_thread=tid, libraries=hashes, modules=results
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("modules", nargs="+", type=Path)
    result = report(parser.parse_args().modules)
    (OUT / "functions.json").write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    for k, v in result["modules"].items():
        print(k, v["total"], v["nanosvg"], [(s[:75], n) for s, n in v["symbols"][:6]])
