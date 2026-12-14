"""Replay SKSE kDataLoaded delivery intervals against the archived log prefix."""

import csv
import hashlib
import json
import re
import sys
from bisect import bisect_left
from datetime import datetime
from pathlib import Path
from statistics import median

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "startup"))
from batch.report import read, verify_run, expect, digest, kid_diff, difference, variant_comparison
from children.compare import late_phases, data_listeners
from data.compare import parse as loadaccel
from early import get_events, analyze as timeline
from perf.compare import discovery

TRIAL = ROOT / ".local/dispatchTrial"
OUT = ROOT / "verification/dispatch"


def markers(prefix):
    """Only type 8 sends are boundaries. Nested sends do not close their parent."""
    names = {}
    for m in re.finditer(
        rb"^plugin (.+?\.dll) .+?loaded correctly \(handle (\d+)\)\r?$", prefix, re.M | re.I
    ):
        h = int(m[2])
        expect(h not in names, "Duplicate handle")
        names[h] = m[1].decode("utf-8", "replace")
    start = b"dispatch message (8) to plugin listeners"
    expect(prefix.count(start) == 1, "Expected one data dispatch")
    begin = prefix.index(start)
    # The last type-8 send is followed by the enclosing dispatch completion.
    sends = list(re.compile(rb"^sending message type 8 to plugin (\d+)\r?\n", re.M).finditer(prefix, begin))
    ids = [int(m[1]) for m in sends]
    expect(
        ids and len(ids) == len(set(ids)) and all(x in names for x in ids), "Missing or duplicate recipient"
    )
    end = re.match(rb"dispatched message\.\r?\n", prefix[sends[-1].end() :])
    expect(end, "Missing unambiguous dispatch completion")
    return [names[i] for i in ids], [m.end() for m in sends] + [sends[-1].end() + end.end()]


def intervals(raw, observation, pid):
    obs = observation
    expect(
        obs["pid"] == pid and obs["closed"] and obs["tid"] and abs(obs["drift_ns"]) < 25_000_000,
        "Session mismatch or excessive clock drift",
    )
    prefix = raw[: obs["bytes"]]
    expect(
        len(prefix) == obs["bytes"] and hashlib.sha256(prefix).hexdigest() == obs["sha256"],
        "Changed SKSE log",
    )
    names, ends = markers(prefix)
    chunks = obs["events"]
    offsets = [c[0] for c in chunks]
    expect(
        len(chunks) > 1
        and offsets[-1] == len(prefix)
        and offsets[0] > 0
        and all(
            a[0] < b[0] and a[1] <= a[2] <= b[2] and a[1] <= b[1] <= b[2] for a, b in zip(chunks, chunks[1:])
        ),
        "Invalid observation order",
    )
    bounds = [chunks[bisect_left(offsets, pos)] for pos in ends]
    expect(all(b[3] is not None and b[3] >= 0 for b in bounds), "CPU time unavailable")
    rows = []
    for name, a, b in zip(names, bounds, bounds[1:]):
        expect(b[3] >= a[3], "CPU counter decreased")
        rows.append(
            dict(
                plugin=name,
                observed_ms=(b[2] - a[2]) / 1e6,
                cpu_ms=(b[3] - a[3]) / 1e6,
                min_ms=max(0, b[1] - a[2]) / 1e6,
                max_ms=(b[2] - a[1]) / 1e6,
                same_read=a[0] == b[0],
                utc_ns=obs["utc"] + (a[2] - obs["origin"]),
            )
        )
    return rows


def run(d):
    from early import stamp

    raw = (d / "skse64.log").read_bytes()
    obs = json.loads(read(d / "arrival.json"))
    r, km, spells = verify_run(d, True)
    m = r["session"]
    expect(
        m["shaders"] == m["child"] == "absent"
        and not any(m[k] for k in ("child_audit", "child_fast", "shader_audit")),
        "Other trial enabled",
    )
    expect((d.name == "profile1") == (m["prof"] != "absent"), "Wrong profile condition")
    timing = timeline(d)
    _, threads = get_events(d, timing)
    expect(str(obs["tid"]) == threads["cache_writer"], "Wrong CPU thread")
    la = read(d / "LoadAccel.log")
    expect(f"thread {obs['tid']}, worldspace" in la, "Wrong loader")
    r["large_refs"] = loadaccel(la, "base")["counts"]
    r["discovery"] = discovery(read(d / "OpenAnimationReplacer.log"))
    marks = {k: datetime.fromisoformat(v) for k, v in timing["timestamps"].items()}
    r["after_data"] = late_phases(d, marks)
    rows = intervals(raw, obs, m["game_pid"])
    r["listeners"] = data_listeners(read(d / "skse64.log"))
    expect(len(rows) == r["listeners"]["total"], "Recipient count changed")
    by_name = {x["plugin"]: x for x in rows}
    expect(len(by_name) == len(rows), "Duplicate plugin name")
    # Cross-check the log observation against independent plugin timestamps.
    # Intervals can include work before or after each plugin's own message.
    pg = read(d / "PGLite.log")
    match = re.findall(
        r"Data-load work done in (\d+) ms: offline output (\d+) ms, uses (\d+) ms, plan (\d+) ms, streams (\d+) ms",
        pg,
    )
    expect(len(match) == 1, "Missing PGLite work detail")
    r["pg_ms"] = dict(zip(("data", "offline", "uses", "plan", "streams"), map(int, match[0]), strict=True))
    modex = read(d / "Modex.log")
    counts = re.findall(r"Cached (\d+) cells from (\d+) mods. Raw records (\d+)", modex)
    expect(len(counts) == 1, "Missing cell count")
    r["modex_counts"] = list(map(int, counts[0]))
    r["modex_gap_ms"] = round(
        (
            stamp(modex, "OK: Cached ", marks["game"])
            - stamp(modex, "GraphicManager Initialized.", marks["game"])
        ).total_seconds()
        * 1000
    )
    anchors = {
        "FasterCellLookup.dll": marks["data"],
        "po3_KeywordItemDistributor.dll": marks["kid_begin"],
        "OpenAnimationReplacer.dll": stamp(
            read(d / "OpenAnimationReplacer.log"), "Creating replacer mods...", marks["game"]
        ),
        "PGLite.dll": stamp(pg, "An offline output generated in PGLite mode is enabled", marks["game"]),
        "SkyPatcher.dll": stamp(read(d / "SkyPatcher.log"), "Processing config file ", marks["game"]),
    }
    offsets = {k: round(by_name[k]["utc_ns"] / 1e6 - t.timestamp() * 1000, 3) for k, t in anchors.items()}
    sky_error = by_name["SkyPatcher.dll"]["observed_ms"] - 1000 * r["seconds"]["sky_total"]
    expect(max(map(abs, offsets.values())) < 30 and abs(sky_error) < 30, "Dispatch clock mismatch")
    total = sum(x["observed_ms"] for x in rows)
    expect(
        abs(total - (rows[-1]["utc_ns"] - rows[0]["utc_ns"]) / 1e6 - rows[-1]["observed_ms"]) < 0.001,
        "Span sum",
    )
    r["timing"] = dict(
        phase_ms=round(total, 4),
        loader_cpu_ms=sum(x["cpu_ms"] for x in rows),
        before_fcl_ms=round((by_name["FasterCellLookup.dll"]["utc_ns"] - rows[0]["utc_ns"]) / 1e6, 3),
        log_offsets_ms=offsets,
        sky_error_ms=round(sky_error, 4),
        batches=len(obs["events"]),
        shared_boundaries=sum(x["same_read"] for x in rows),
        loader_tid=obs["tid"],
    )
    return r, rows, km, spells


def ranking(observations):
    names = [x["plugin"] for x in observations[0]]
    expect(
        len(observations) == 3 and all([x["plugin"] for x in seq] == names for seq in observations),
        "Changed recipient order",
    )
    table = []
    for i, samples in enumerate(zip(*observations, strict=True), 1):
        resolved = all(x["min_ms"] > 0 and not x["same_read"] for x in samples)
        times = [round(x["observed_ms"], 6) for x in samples]
        table.append(
            dict(
                order=i,
                plugin=samples[0]["plugin"],
                all_separated=resolved,
                median_ms=median(times) if resolved else None,
                cpu_median_ms=median(x["cpu_ms"] for x in samples) if resolved else None,
                median_lower_ms=round(median(x["min_ms"] for x in samples), 6),
                median_upper_ms=round(median(x["max_ms"] for x in samples), 6),
                **{
                    f"run{j}_ms": t if not x["same_read"] else None
                    for j, (x, t) in enumerate(zip(samples, times), 1)
                },
            )
        )
    return sorted(table, key=lambda row: -(row["median_ms"] or 0))


def cpu_windows(bins, tid, deliveries):
    """Use only whole half-second bins that fit inside a single delivery."""
    from collections import Counter

    step = 500_000_000
    cushion = 30_000_000
    last = max(e for stage, e, *_ in bins if stage == 1)
    first = min(e for stage, e, *_ in bins if stage == 2)
    expect(0 <= first - last <= 1, "Cannot align profiler phase change")
    i = next(i for i, row in enumerate(deliveries) if row["plugin"] == "SkyrimStartupProfile.dll")
    earliest = deliveries[i]["utc_ns"] - (first + 1) * step - cushion
    latest = deliveries[i + 1]["utc_ns"] - last * step + cushion
    # An epoch may include samples from other threads. Isolate the loader.
    indices = sorted({epoch for stage, epoch, *_ in bins if stage > 0})
    windows = {}
    for a, b in zip(deliveries, deliveries[1:]):
        certain = [
            e
            for e in indices
            if earliest + e * step >= a["utc_ns"] and latest + (e + 1) * step <= b["utc_ns"]
        ]
        if not certain:
            continue
        modules = Counter()
        for (stage, epoch, thread, module, _), count in bins.items():
            if stage > 0 and thread == tid and epoch in certain:
                modules[module] += count
        windows[a["plugin"]] = dict(
            epochs=certain, samples=sum(modules.values()), modules=dict(modules.most_common())
        )
    return dict(last_stage1=last, first_stage2=first, cushion_ms=cushion // 1000000, intervals=windows)


def compare():
    files = ["sample1", "sample2", "sample3", "profile1"]
    runs, seq, maps, tables = zip(*(run(TRIAL / n) for n in files))
    expect(len({r["session"]["game"] for r in runs}) == 4, "Reused launch")
    suite = json.loads(read(OUT.parent / "perf/package.json"))["suite"]
    expect(
        runs[-1]["session"]["prof"] == digest((TRIAL / "SkyrimStartupProfile.dll").read_bytes()),
        "Profiler build",
    )
    inv = json.loads(read(OUT.parent / "io/spell_inventory.json"))
    for r, table in zip(runs, tables):
        m = r["session"]
        expect(all(m[k] == v for k, v in suite.items()), "Unverified suite")
        for k in (
            "sky_dll",
            "oar_ini",
            "cs",
            "loadaccel",
            "loadaccel_ini",
            "decompress",
            "decompress_ini",
            "wheeler",
            "pglite",
            "audit",
            "modlist",
            "profile",
            "plugins_idle",
            "mo2",
        ):
            expect(m[k] == runs[0]["session"][k], "Changed " + k)
        for k in (
            "scanned",
            "kid_rows",
            "spells",
            "no_absorb",
            "ini_signature",
            "existing_oar_errors",
            "large_refs",
            "modex_counts",
        ):
            expect(r[k] == runs[0][k], "Changed " + k)
        if m["prof"] == "absent":
            expect(
                r["skse"] == runs[0]["skse"] and r["listeners"] == runs[0]["listeners"], "Different SKSE set"
            )
        for key in ("roots", "files", "directories", "fingerprint"):
            expect(r["discovery"][key] == runs[0]["discovery"][key], "Different OAR input")
        dif = difference(tables[0], table)
        impact = variant_comparison(tables[0], table, inv)
        expect(
            not any(
                (
                    dif["flags"],
                    dif["keywords"],
                    impact["absorption_effect_changes"],
                    impact["other_changed_spells"],
                )
            ),
            "Unknown spell differences",
        )
        r.update(changed=dif, impact=impact)
    diffs = kid_diff(maps)
    expect(all((x["group"], x["keyword"]) == ("Armor", "HighHeel") for x in diffs), "Unexpected KID change")
    expect(
        [r["plugin"] for r in seq[-1] if r["plugin"] != "SkyrimStartupProfile.dll"]
        == [r["plugin"] for r in seq[0]],
        "Profile comparison changed",
    )
    tab = ranking(seq[:3])
    top = {x["plugin"] for x in tab[:6]}
    unresolved = {row["plugin"] for row in tab if not row["all_separated"]}
    expect(len(top) == 6 and not unresolved.intersection(top), "Unresolved ranking")
    for r, items in zip(runs, seq):
        if r["session"]["prof"] == "absent":
            other = [x["max_ms"] for x in items if x["plugin"] in unresolved]
            r["timing"].update(
                unresolved_count=len(other),
                max_unresolved_ms=max(other, default=0),
                unresolved_sum_upper_ms=round(sum(other), 4),
            )
            expect(
                min(x["min_ms"] for x in items if x["plugin"] in top)
                > max(x["max_ms"] for x in items if x["plugin"] not in top),
                "Uncertain top six",
            )
        sky = read(TRIAL / r["session"]["label"] / "SkyPatcher.log")
        parts = {
            k: float(v) for k, v in re.findall(r"> ([\w ]+ Patcher) finished in ([\d.e-]+) seconds", sky)
        }
        expect(
            0 < parts["Spell Patcher"] <= sum(parts.values()) <= r["seconds"]["sky_total"] + 0.05,
            "Unverified stages",
        )
        r["sky_parts_s"] = parts
        r["timing"]["top_six_ms"] = round(sum(x["observed_ms"] for x in items if x["plugin"] in top), 4)
        r["timing"]["top_six_percent"] = round(100 * r["timing"]["top_six_ms"] / r["timing"]["phase_ms"], 2)
        r["delivery"] = items
    from perf.analyze import parse

    diag = runs[-1]
    bins, _ = parse(read(TRIAL / "profile1/SkyrimStartupProfile.log"), diag["session"]["game_pid"])
    diag["cpu_windows"] = cpu_windows(bins, diag["timing"]["loader_tid"], seq[-1])
    return dict(runs=runs[:3], diagnostic=runs[3], kid_diff=diffs), tab


if __name__ == "__main__":
    data, tab = compare()
    (OUT / "comparison.json").write_text(
        json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    with (OUT / "listeners.csv").open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(tab[0]))
        writer.writeheader()
        writer.writerows(tab)
    print(len(tab), sum(r["all_separated"] for r in tab))
    for r in tab[:12]:
        print(r["plugin"], r["median_ms"], r["cpu_median_ms"])
