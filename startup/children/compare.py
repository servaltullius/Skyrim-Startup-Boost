"""Validate the local player enable-child experiment, keeping all four observations."""

import json
import re
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "startup"))
from batch.report import (
    LABELS,
    PROJECTS,
    verify_run,
    read,
    digest,
    expect,
    kid_diff,
    difference,
    variant_comparison,
    skse_names,
)
from early import stamp, analyze, get_events, event
from perf.compare import discovery
from data.compare import summary, parse as loadaccel

TRIAL = ROOT / ".local/childrenTrial"
OUT = ROOT / "verification/children"
MODES = {"base": 0, "audit": 1, "fast": 2}


def parse(text, pid, mode, save=False):
    events = re.findall(r"\bCHILD(?:1|END1|SAVE1)\b[^\r\n]*", text)
    expect(len(events) == 2 + int(save), "Invalid event count")
    expect(
        events[0].split() == ["CHILD1", str(pid), str(MODES[mode])] and events[1].startswith("CHILDEND1 "),
        "Missing or wrong measurement",
    )
    keys = "calls player zero checks present added direct mismatches foreign disabled engine_ns search_ns player_ns total_ns length tid".split()
    values = events[1].split()[1:]
    expect(len(values) == len(keys) and values[9] == "false", "Disabled or malformed result")
    values[9] = "0"
    r = dict(zip(keys, map(int, values), strict=True))
    expect(
        all(x >= 0 for x in r.values())
        and r["calls"] >= r["player"] > 256
        and r["tid"]
        and not r["mismatches"]
        and not r["foreign"]
        and r["added"] == r["length"] > 256
        and r["added"] + r["present"] + r["zero"] == r["player"],
        "Inconsistent registration",
    )
    expect(
        r["checks"] == (0 if mode == "base" else r["player"] - r["zero"] - 1)
        and r["direct"] == (r["added"] - 256 if mode == "fast" else 0),
        "Wrong path",
    )
    expect(
        r["total_ns"] >= r["player_ns"] >= r["engine_ns"] + r["search_ns"] > 0
        and bool(r["search_ns"]) == (mode != "base"),
        "Timing mismatch",
    )
    if save:
        expect(
            events[2].split() == ["CHILDSAVE1", "false", str(r["direct"])],
            "Unexpected activity after startup",
        )
    return r


def oar_end_marker(log, marks):
    # Loading a save registers more animation projects, each logging another Total.
    times = (event(marks["game"], line) for line in log.splitlines() if "  Total: " in line)
    totals = [t for t in times if marks["data"] <= t < marks["menu"]]
    # One shared replacer discovery pass followed by the two character projects.
    expect(
        len(totals) == 1 + len(PROJECTS) and totals == sorted(totals), "Unexpected startup animation totals"
    )
    return totals[-1]


def data_listeners(skse):
    """Order of message delivery, not a measurement of individual callbacks."""
    names = {
        int(h): name
        for name, h in re.findall(
            r"^plugin (.+?)\.dll .+?loaded correctly \(handle (\d+)\)", skse, re.M | re.I
        )
    }
    ids = [int(h) for h in re.findall(r"sending message type 8 to plugin (\d+)", skse)]
    expect(ids and len(set(ids)) == len(ids) and all(i in names for i in ids), "Incomplete message routing")
    order = [names[i] for i in ids]
    markers = [
        "FasterCellLookup",
        "OpenAnimationReplacer",
        "po3_KeywordItemDistributor",
        "SkyPatcher",
        "wheeler",
    ]
    expect(all(order.count(m) == 1 for m in markers), "Missing or duplicate listener")
    pos = [order.index(m) for m in markers]
    expect(pos == sorted(pos), "Listener order changed")
    return dict(
        total=len(ids),
        signature=digest(json.dumps(order).encode()),
        fcl_to_oar_exclusive=pos[1] - pos[0] - 1,
        kid_to_sky_exclusive=pos[3] - pos[2] - 1,
        after_sky=len(ids) - pos[3] - 1,
        wheeler_position=pos[4] + 1,
    )


def late_phases(d, marks):
    """Successive log intervals only. Intervening time can include other plugins."""
    game = marks["game"]
    oar = read(d / "OpenAnimationReplacer.log")
    pg = read(d / "PGLite.log")
    fcl = read(d / "FasterCellLookup.log")
    sky = read(d / "SkyPatcher.log")
    events = dict(
        data=marks["data"],
        fcl_end=stamp(fcl, "Phase: post-kDataLoaded work took", game),
        oar_begin=stamp(oar, "Creating replacer mods...", game),
        oar_end=oar_end_marker(oar, marks),
        pg_begin=stamp(pg, "An offline output generated in PGLite mode is enabled", game),
        pg_main=stamp(pg, "Data-load work done in ", game),
        pg_end=stamp(pg, "The main menu was held for", game),
        kid_begin=marks["kid_begin"],
        kid_end=marks["kid_end"],
        sky_begin=stamp(sky, "Processing config file ", game),
        sky_end=marks["sky_end"],
        menu=marks["menu"],
    )
    spans = {}
    for a, b in zip(events, list(events)[1:]):
        expect(events[a] <= events[b], "Cannot partition " + a + " to " + b)
        spans[a + "_to_" + b] = round((events[b] - events[a]).total_seconds(), 3)
    elapsed = (events["menu"] - events["data"]).total_seconds()
    expect(abs(sum(spans.values()) - elapsed) < 0.001, "Menu timing does not reconcile")
    return spans


def run(d, build):
    row, mapping, spells = verify_run(d, True)
    m = row["session"]
    mode = d.name.rstrip("0123456789")
    expect(
        m["child"] == build and m["child_audit"] == (mode == "audit") and m["child_fast"] == (mode == "fast"),
        "Wrong client or mode",
    )
    expect(m["prof"] == m["shaders"] == "absent" and not m["shader_audit"], "Additional startup trial")
    names = skse_names(read(d / "skse64.log"), True)
    for name in ("SkyrimChildWalk.dll", "LoadAccel.dll", "FastDecompressSkyrim.dll"):
        expect(names.count(name) == 1, "Missing or duplicate " + name)
    child_log = read(d / "SkyrimChildWalk.log")
    r = parse(child_log, m["game_pid"], mode, d.name == "fast2")
    la = read(d / "LoadAccel.log")
    expect(f"thread {r['tid']}, worldspace" in la, "Wrong registration thread")
    if d.name == "fast2":
        expect("SUMMARY at kPostLoadGame" in la, "No LoadAccel post-save checks")
    row["large_refs"] = loadaccel(la, "base")["counts"]
    timing = analyze(d)
    marks, threads = get_events(d, timing)
    expect(str(r["tid"]) == threads["cache_writer"], "Different loader thread")
    marks.update(
        {
            k: datetime.fromisoformat(timing["timestamps"][k])
            for k in ("mo", "kid_begin", "kid_end", "sky_end")
        }
    )
    start = stamp(child_log, "CHILD1 ", marks["game"])
    end = stamp(child_log, "CHILDEND1 ", marks["game"])
    expect(
        marks["input"] <= start <= marks["data"] <= end <= marks["menu"],
        "Registration window outside loading",
    )
    row["measurement_window"] = dict(start=start.isoformat(), end=end.isoformat())
    marks["files"] = stamp(la, "[info] first call +", marks["game"])
    marks["refs"] = stamp(la, "large refs: first call +", marks["game"])
    path = "mo game preload skse_fcl postpost d3d proxy pbr input files refs data kid_begin kid_end sky_end menu".split()
    for a, b in zip(path, path[1:]):
        expect(marks[a] <= marks[b], "Unordered interval " + a + " to " + b)
        row["seconds"][a + "_to_" + b] = round((marks[b] - marks[a]).total_seconds(), 3)
    row["seconds"]["mo_to_input"] = round((marks["input"] - marks["mo"]).total_seconds(), 3)
    row["discovery"] = discovery(read(d / "OpenAnimationReplacer.log"))
    row["after_data"] = late_phases(d, marks)
    row["listeners"] = data_listeners(read(d / "skse64.log"))
    row["children"] = r
    for k in ("engine", "search", "player", "total"):
        row["seconds"]["child_" + k] = round(r[k + "_ns"] / 1e9, 6)
    return row, mapping, spells


def compare():
    build = digest((TRIAL / "tested-child.dll").read_bytes())
    suite = json.loads(read(OUT.parent / "perf/package.json"))["suite"]
    rows, maps, spells = zip(*(run(TRIAL / n, build) for n in ["audit1", *LABELS]))
    dates = [r["session"]["game"] for r in rows]
    expect(len(set(dates)) == 5 and sorted(dates) == dates, "Invalid sessions")
    runs = rows[1:]
    first = runs[0]
    inv = json.loads(read(OUT.parent / "io/spell_inventory.json"))
    for r, table in zip(rows, spells):
        m = r["session"]
        expect(all(m[k] == v for k, v in suite.items()), "Suite changed")
        for k in (
            "oar_ini",
            "audit",
            "sky_dll",
            "modlist",
            "plugins_idle",
            "profile",
            "mo2",
            "compass_ini",
            "cs",
            "loadaccel",
            "loadaccel_ini",
            "decompress",
            "decompress_ini",
        ):
            expect(m[k] == first["session"][k], "Different " + k)
        for k in (
            "skse",
            "scanned",
            "kid_rows",
            "spells",
            "no_absorb",
            "ini_signature",
            "existing_oar_errors",
        ):
            expect(r[k] == first[k], "Different " + k)
        expect(r["listeners"] == first["listeners"], "Data listener routing changed")
        expect(r["large_refs"] == first["large_refs"], "LoadAccel checks changed")
        for k in ("calls", "player", "zero", "present", "added", "length"):
            expect(r["children"][k] == first["children"][k], "Registration changed: " + k)
        for k in ("directories", "files", "roots", "fingerprint"):
            expect(r["discovery"][k] == first["discovery"][k], "Different animation paths")
        for project in PROJECTS:
            for k, v in r["animations"][project].items():
                if k != "fingerprint":
                    expect(v == first["animations"][project][k], "Unexpected project " + k)
        changes = difference(spells[1], table)
        impact = variant_comparison(spells[1], table, inv)
        expect(
            not any(
                (
                    changes["flags"],
                    changes["keywords"],
                    impact["absorption_effect_changes"],
                    impact["other_changed_spells"],
                )
            ),
            "Effects changed outside known variants",
        )
        r.update(changed=changes, impact=impact)
    expect(
        runs[2]["hud"]["snapshot"]["visible"] and runs[2]["devbench"]["save"]["playerLoaded"],
        "Save test absent",
    )
    diffs = kid_diff(maps)
    expect(all((x["group"], x["keyword"]) == ("Armor", "HighHeel") for x in diffs), "Unexpected KID changes")
    prior = json.loads(read(OUT.parent / "joint/comparison.json"))
    expect({r["kid_totals"] for r in rows} <= {r["kid_totals"] for r in prior["runs"]}, "Unknown KID totals")
    stats = {k: summary([r["seconds"][k] for r in runs]) for k in first["seconds"]}
    late = {k: summary([r["after_data"][k] for r in runs]) for k in first["after_data"]}
    return dict(seconds=stats, after_data=late, kid_diff=diffs, build=build, runs=list(runs), audit=rows[0])


if __name__ == "__main__":
    data = compare()
    (OUT / "comparison.json").write_text(
        json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    for key in ("mo_to_menu", "mo_to_input", "input_to_data", "data_to_menu", "child_player", "child_total"):
        print(key, data["seconds"][key])
