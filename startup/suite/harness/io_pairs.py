"""Replay two restored Full menu diagnostics with a shared build and stock audit."""
from argparse import ArgumentParser
import json
import math
from pathlib import Path
import re

from . import menu_metrics, oar_length, oar_wait
from .installed import PAIR, name_signature, verify_archive_coverage, verify_full_menu
from .installed_guard import read, require
from ...bsaindex import latency
from ...oar import hash_inputs


def hkx_result(info, counts, pid, game, cache):
    mode = info["mode"]
    require(mode in ("open", "data") and info["pid"] == pid and info["exit"] == "complete"
            and game <= info["start"] < info["end"] <= game + cache / 1000
            and info["end"] - info["start"] <= 15, "Incomplete or overlapping HKX probe")
    require(info["counts"] == counts and info["completed"] == counts["files"] > 0
            and info["bytes"] == (counts["bytes"] if mode == "data" else 0)
            and re.fullmatch("[0-9a-f]{64}", info["identities"]), "HKX input coverage")
    return dict(mode=mode, elapsed_s=round(info["end"] - info["start"], 3),
                before_cache_s=round(game + cache / 1000 - info["end"], 3),
                identities=info["identities"], signature=counts["signature"])


def trial(d, device):
    plan = read(d / "plan.json")
    ref = read(d / "rdf-reference.json")["reference"]
    scan = plan.get("archive_scan")
    require(re.fullmatch("T[0-9]{3}", ref) and plan["mode"] == "rdf-full"
            and not plan.get("name_scan") and plan["suite"][PAIR[1]] == name_signature(None, scan)
            and read(d / "starting.json")["diagnostic"] and plan["classification"]
            and plan["classification"] == read(d / "classification.json"), "Unexpected trial plan")
    verify_full_menu(d, d.parent / ref, "rdf-full-audit")
    verify_full_menu(d, d, "rdf-full")
    verify_archive_coverage(read(d / "archive-result.json"), read(d.parent / ref / "archive-result.json"))
    oar_length.check_outcome(d, d.parent / ref)
    pid = read(d / "session.json")["gameProcessId"]
    m = read(d / "metrics.json")
    observed = menu_metrics.extract(d / "logs", pid)
    require(all(m[k] == observed[k] for k in ("oar", "pglite", "suite_init", "suite_menu")),
            "Changed menu evidence")
    timing = read(d / "timing.json")
    menu = timing["mo_to_ready_sec"]
    start, consume, wait, done = oar_wait.recorded_window(m)
    game = read(d / "game.json")["time"]
    require(math.isfinite(menu) and 0 < m["mo_to_event_sec"] <= menu + .002
            and abs(timing["ready_at"] - read(d / "launch.json")["mo"] - menu) < .002,
            "Inconsistent menu timing")
    row = dict(tag=d.name, menu_s=round(menu, 3), cache_s=(done-start)/1000,
               wait_s=None if wait is None else (done-wait)/1000,
               file_map_s=m["pglite"]["file_map_ms"]/1000, stages=m["stages"],
               cpu=[read(d / "starting.json")["cpu"], m["cpu"]])
    hkx = (d / "hkx-study.json").exists()
    require(hkx != (d / "archive-latency.json").exists(), "Mixed or missing sampler")
    if hkx:
        require(scan is None, "Changed archive mode during HKX probe")
        totals = hash_inputs.replay(d.parent, d.name)
        require(totals["count_matches"], "Unexpected HKX hash count")
        for key in ("tag", "reported", "count_matches"):
            del totals[key]
        row.update(hkx_result(read(d / "hkx-study.json"), totals, pid, game, start))
    else:
        result = latency.replay(d.parent, d.name, device)
        require(result["early_after_prefetch"], "Sampler started before prefetch completed")
        row.update(mode=scan or "default", slow=[x["slow"] for x in result["windows"]],
                   repeat_slow=[x["repeat_slow"] for x in result["windows"]],
                   late_pass=result["at_most_five_per_late_window"])
    return row


def compare(a, b):
    require({a["mode"], b["mode"]} in ({"open", "data"}, {"default", "read"},
            {"read", "both"}, {"default", "embedded"}), "Expected one controlled change")
    if a["mode"] in ("open", "data"):
        require(a["identities"] == b["identities"] and a["signature"] == b["signature"],
                "Different HKX candidates")
        low = all(len(row.get("cpu", ())) == 2 and all(0 <= v <= 2 for v in row["cpu"]) for row in (a, b))
        return dict(first=a, second=b, low_load=low, order=[a["mode"], b["mode"]],
                    timing_controlled=False, reason="single order" if low else "background load")
    return dict(first=a, second=b)


def pair(root, tags, device):
    from .series import asset_signature
    require(len(set(tags)) == 2 and all(re.fullmatch("T[0-9]{3}", t) for t in tags), "Invalid tags")
    a, b = [root / t for t in tags]
    require(read(a / "starting.json")["requested"] < read(b / "starting.json")["requested"],
            "List trials in launch order")
    plans = [read(d / "plan.json") for d in (a, b)]
    require(read(a / "rdf-reference.json") == read(b / "rdf-reference.json")
            and plans[0]["classification"] == plans[1]["classification"]
            and asset_signature(a) == asset_signature(b)
            and plans[0]["suite"][PAIR[0]] == plans[1]["suite"][PAIR[0]],
            "Different stock audit, cache or DLL")
    return compare(trial(a, device), trial(b, device))


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("tags", nargs=2)
    parser.add_argument("--disk")
    args = parser.parse_args()
    print(json.dumps(pair(args.root, args.tags, args.disk)))
