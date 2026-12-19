"""Replay a restored OAR audit or a planned symmetric comparison.

python -B -X utf8 -m startup.suite.harness.oar_pairs ROOT T043
python -B -X utf8 -m startup.suite.harness.oar_pairs ROOT T048 T049 T050 T051 --abba
"""
from argparse import ArgumentParser
from pathlib import Path
import json
import math
import re

from . import oar_names
from .installed_guard import read, require
from .menu_metrics import extract


def projects(log, totals):
    """Count the two project lines only. The first total also includes cache waits."""
    parsing = [int(x) for x in re.findall(r"\] +Parsing: (\d+)ms\s*$", log, re.M)]
    update = [int(x) for x in re.findall(r"\] +Updating animations in submods: (\d+)ms\s*$", log, re.M)]
    require(totals and len(totals) == len(parsing) == 3 and len(update) == 2,
            "Missing or duplicate OAR project timers")
    remaining = [t - p - u for t, p, u in zip(totals[1:], parsing[1:], update)]
    require(all(-1 <= v <= 40 for v in remaining), "OAR timers do not agree")
    return dict(project_ms=sum(totals[1:]), parsing_ms=sum(parsing[1:]), update_ms=sum(update))


def trial(root, tag):
    from .installed import verify_full_menu, verify_archive_coverage
    require(re.fullmatch(r"T[0-9]{3}", tag), "Invalid tag")
    d = root / tag
    plan = read(d / "plan.json")
    mode = plan.get("name_scan")
    stock = read(d / "rdf-reference.json")["reference"]
    require(mode in oar_names.MODES and re.fullmatch(r"T[0-9]{3}", stock), "Expected an OAR name trial")
    audit = plan.get("name_reference")
    if mode != "audit":
        require(audit and re.fullmatch(r"T[0-9]{3}", audit), "Invalid name audit")
        verify_full_menu(d, root / audit, "rdf-full", name_audit=True)
    else:
        require(audit is None, "Unexpected name reference")
    verify_full_menu(d, root / stock, "rdf-full-audit")
    verify_full_menu(d, d, "rdf-full")
    verify_archive_coverage(read(d / "archive-result.json"), read(root / stock / "archive-result.json"))
    observed = oar_names.check(d, mode, root / audit if audit else None)
    require(observed == (read(d / "name-result.json"), read(d / "name-outcome.json")),
            "OAR replay differs from stored outcome")
    launch = read(d / "starting.json")
    m = read(d / "metrics.json")
    pid = read(d / "session.json")["gameProcessId"]
    raw = extract(d / "logs", pid)
    require(raw["oar"] == m["oar"] and raw["pglite"] == m["pglite"] and launch["diagnostic"],
            "Mismatched menu diagnostics")
    log = (d / "logs/OpenAnimationReplacer.log").read_text(encoding="utf-8-sig", errors="replace")
    sec = read(d / "timing.json")["mo_to_ready_sec"]
    require(math.isfinite(sec) and 0 < m["mo_to_event_sec"] <= sec + .002, "Invalid menu timing")
    return dict(tag=tag, mode=mode, audit=audit, stock=stock, start=launch["requested"],
                launch_cpu=launch["cpu"], menu_cpu=m["cpu"], menu_sec=round(sec, 3),
                wait_ms=m["oar"]["cache_wait_to_done_ms"], file_map_ms=m["pglite"]["file_map_ms"],
                **projects(log, m["oar"]["total_ms"]))


def compare(rows):
    modes = tuple(row["mode"] for row in rows)
    require(modes in (("off", "on", "on", "off"), ("on", "off", "off", "on"))
            and len({row["tag"] for row in rows}) == 4
            and len({(row["stock"], row["audit"]) for row in rows}) == 1
            and all(a["start"] < b["start"] for a, b in zip(rows, rows[1:])),
            "Expected four distinct symmetric same-audit trials in launch order")
    pairs = []
    for a, b in ((rows[0], rows[1]), (rows[2], rows[3])):
        off, on = (a, b) if a["mode"] == "off" else (b, a)
        low = all(0 <= r[k] <= 2 for r in (off, on) for k in ("launch_cpu", "menu_cpu"))
        diffs = {k: round(off[k] - on[k], 3) for k in ("project_ms", "parsing_ms", "update_ms", "menu_sec")}
        pairs.append(dict(off=off["tag"], on=on["tag"], low_load=low, improvement=diffs))
    controls = [r["project_ms"] for r in rows if r["mode"] == "off"]
    spread = abs(controls[0] - controls[1])
    # A separate sensitivity check. Never reclassify a noisy launch or a formal result.
    stable = spread <= 200 and all(0 <= r["launch_cpu"] <= 2 for r in rows)
    gain = all(p["improvement"]["project_ms"] >= 1000 for p in pairs)
    return dict(pairs=pairs, control_spread_ms=spread, stable_control_gain=stable and gain,
                both_at_least_1s=gain and all(p["low_load"] for p in pairs))


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("tags", nargs="+")
    parser.add_argument("--abba", action="store_true")
    args = parser.parse_args()
    rows = [trial(args.root, tag) for tag in args.tags]
    print(json.dumps(rows))
    if args.abba:
        print(json.dumps(compare(rows)))
