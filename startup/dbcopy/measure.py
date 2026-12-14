"""Read-only allocation samples and a control for passing big read-only indexes by value."""

from pathlib import Path
import argparse, csv, hashlib, json, math
from statistics import mean, median
from itertools import groupby
from startup.stacks.common_ops import store
from startup.stacks.common_ops import (
    Counter,
    defaultdict,
    RUNTIME,
    frames,
    load,
    clock,
    ROOT,
    Resolver,
    classify,
    check,
    validate_launch,
)
from functools import lru_cache
import re

v = ROOT / "verification/catalogOnly"


class Kind:
    def __init__(self, resolver):
        self.tables = {}
        self.resolve = resolver

    @lru_cache(65536)
    def kind(self, mod, off):
        if "heap" not in self.resolve.match(mod, off):
            return None
        obj, _ = self.resolve.tables[mod]
        if mod not in self.tables:
            m = defaultdict(set)
            for s in obj.pe.DIRECTORY_ENTRY_EXPORT.symbols:
                if s.name and not s.forwarder and s.address in obj.ranges:
                    n = s.name.decode("ascii", "ignore")
                    if n in ("RtlAllocateHeap", "_malloc_base", "malloc"):
                        m[s.address].add("allocate")
                    if n in ("RtlFreeHeap", "_free_base", "free"):
                        m[s.address].add("free")
            self.tables[mod] = m
        kinds = self.tables[mod][obj.resolve(off)]
        if len(kinds) == 1:
            return next(iter(kinds))
        return None

    def label(self, stack):
        for mod, off in stack:
            if mod not in RUNTIME:
                break
            tag = self.kind(mod, off)
            if tag:
                return tag
        return "other"


def samples(d, kinds):
    session = validate_launch(d)
    pid = session["game_pid"]
    t = load(d / "result.json")["timestamps"]
    s = load(v / (d.name + "-critical.json"))
    check(pid == s["pid"], "pid")
    beg = clock(t["game"])
    groups = defaultdict(list)
    for now, tid, path in frames(d, "game", pid, beg, clock(t["input"])):
        if tid != s["main"]:
            continue
        kind, owner = classify(path, kinds.resolve.match)
        if owner.endswith(".dll"):
            groups[owner].append((now - beg, kinds.label(path) if kind == "heap" else ".", kind))
    return groups


SIGNATURE = rb"versionlib-%d-%d-%d-%d.bin"
TRIAL = ROOT / ".local/catalogPartsTrial"
ARCHIVES = {
    243203: "21A2C8022553873324FED8451976B1F585756DDD85AC38AECB49D3B136CCF9B7",
    302312: "FB352E3BD8F16892738DED8482FCA5F2351351EA474975D0E4ACA7D231566907",
    808583: "73B5B326EE5B4CA86D779AD959BEF80962B879B50AB747CAAA9B4EB0A8493206",
}


def reports(body):
    lines = body.splitlines()
    size = re.fullmatch(r"verified=(\d+)", lines[0])
    check(size and int(size[1]) >= 8, "corpus")
    rows = list(csv.DictReader(lines[1:]))
    check(len(rows) == 12, "pair count")
    for i, r in enumerate(rows):
        check(
            r["mode"] == ("value" if i % 4 in (0, 3) else "const_ref")
            and int(r["pair"]) == 1 + i // 2,
            "unpaired observation",
        )
        for k in ("queries_ms", "load_ms", "total_ms"):
            r[k] = float(r[k])
            check(math.isfinite(r[k]) and r[k] > 0, "bad timing")
        check(r["total_ms"] >= r["load_ms"] + r["queries_ms"], "inconsistent total")
    results = {}
    for k in ("queries_ms", "load_ms", "total_ms"):
        by_mode = {
            mode: [x[k] for x in rows if x["mode"] == mode] for mode in ("value", "const_ref")
        }
        delta = [b - a for a, b in zip(*by_mode.values())]
        results[k] = dict(
            average={m: round(mean(p), 7) for m, p in by_mode.items()},
            paired_mean=round(mean(delta), 7),
            paired_median=round(median(delta), 7),
        )
    return dict(entries=int(size[1]), pairs=6, queries=8, rows=rows, effect=results)


def profile(seq):
    # A run is an uninterrupted sequence of like heap labels, ignoring other
    # samples. These are sampled operations, neither counts of copies nor calls.
    kinds = [k for _, k, _ in seq if k in ("allocate", "free")]
    waves = [(kind, len(list(group))) for kind, group in groupby(kinds)]
    major = [n for k, n in waves if k == "allocate" and n >= 10]
    return dict(samples=len(seq), heap=Counter(kinds), allocation_groups_10_or_more=major)


def inventory(mods, winners):
    paths = set()
    found = {}
    total = 0
    for filename, provider in winners.items():
        if not provider:
            continue
        check(
            all(x and x not in (".", "..") and Path(x).name == x for x in (filename, provider))
            and filename.lower().endswith(".dll"),
            "unexpected winner",
        )
        path = mods / provider / "SKSE" / "Plugins" / filename
        check(
            path.is_file() and path.resolve() == path and path.stat().st_size < 256 * 1024 * 1024,
            "asset",
        )
        name = filename.lower()
        check(name not in paths, "duplicate provider")
        paths.add(name)
        raw = path.read_bytes()
        total += len(raw)
        if SIGNATURE in raw:
            found[name] = hashlib.sha256(raw).hexdigest()
    return dict(
        reported=len(winners),
        resolved=len(paths),
        bytes=total,
        matching=found,
        unresolved=len(winners) - len(paths),
        file_digest_at_trace=False,
    )


def analyze(directory, mods):
    info = inventory(mods, load(directory / "winners.json"))
    replaced = {x.lower() for x in load(TRIAL / "before.json")["plugins"]}
    check(not (set(info["matching"]) & replaced), "trial used a different build")
    for number, want in ARCHIVES.items():
        p = directory / f"{number}.archive"
        check(hashlib.sha256(p.read_bytes()).hexdigest().upper() == want, "source archive changed")
    header = directory / "243203/versionlibdb.h"
    check(
        hashlib.sha256(header.read_bytes()).hexdigest().upper()
        == "A5CC27E6A94363F5092E2653F581B287BD53379E41DB157E1C305703311DF1AF",
        "header",
    )
    source = (directory / "302312/main.cpp").read_bytes()
    check(
        b"FindID(VersionDb db," in source
        and source.count(b"FindID(db,") == 8
        and b"FindID(VersionDb db," not in (directory / "808583/main.cpp").read_bytes(),
        "example revision",
    )
    db = Kind(Resolver())
    traces = {}
    for tag in ("B6", "B7"):
        sequence = samples(TRIAL / tag, db)
        heap = load(v / "common.json")["runs"][tag]["counts"]["pre"]["heap"]
        winners = set(load(directory / "winners.json"))
        listed = re.findall(
            r"(?mi)^plugin (.*?\.dll) \(.*\) loaded correctly \(handle [0-9]+\)",
            (TRIAL / tag / "skse64.log").read_text("utf8", errors="replace"),
        )
        check(len(listed) == len(winners) and set(listed) == winners, "wrong module set")
        by_name = {name: profile(sequence[name]) for name in sorted(info["matching"])}
        major = sum(sum(r["heap"].values()) for r in by_name.values())
        check(0 < major <= heap, "unexpected allocation total")
        traces[tag] = dict(pre_heap_all=heap, marked_heap=major, by_module=by_name)
    system = load(v / "common.json")["system"]
    check(
        all(system[k]["sha256"] == values["sha256"] for k, values in db.resolve.manifest.items()),
        "runtime",
    )
    return dict(
        assets=info,
        logs=traces,
        archives=ARCHIVES,
        offline=reports((directory / "one/times.csv").read_text("ascii")),
    )


if __name__ == "__main__":
    cli = argparse.ArgumentParser()
    cli.add_argument("mods", type=Path)
    cli.add_argument("--study", type=Path, default=ROOT / ".local/addr136")
    cli.add_argument("--out", type=Path, default=ROOT / "verification/dbcopy/results.json")
    args = cli.parse_args()
    result = analyze(args.study, args.mods.resolve())
    store(args.out, result)
    print(result["offline"]["effect"])
    print({t: r["marked_heap"] for t, r in result["logs"].items()})
