"""Verify accelerated MO2 and loader runs, without starting the game or changing MO2."""
import sys
import re
from pathlib import Path
from statistics import mean, median

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "startup"))
from combo.full import suite, verify_restore, delivery, save_json
from combo.compare import read, load, check, required
from combo.disk_report import report as disk_report
from children.compare import parse as children
from data.compare import parse as large


def mo_accel(text):
    rows = {}
    fields = (
        ("poll", r"Mo2PollYield active on ModOrganizer\.exe 2\.5\.2 .*?: (\d+) 1ms-poll yields "
         r"\(preScan hit=(\d+)/miss=(\d+), bg=(\d+) ms\)", ("yields", "prescan_hits", "prescan_misses", "bg_ms")),
        ("meta", r"Mo2FastMeta .*?: skipped=(\d+), real=(\d+), checks=(\d+), MISMATCHES=(\d+), noTweaksSet=(\d+)",
         ("skipped", "real", "checks", "mismatch", "no_tweaks")),
        ("dir", r"Mo2FastDirRefresh .*?: hits=(\d+), misses=(\d+), checks=(\d+), MISMATCHES=(\d+)",
         ("hits", "misses", "checks", "mismatch")),
    )
    for name, regex, keys in fields:
        check(len(re.findall(regex, text)) == 1, "missing or repeated MO2 counter")
        rows[name] = dict(zip(keys, map(int, required(regex, text).groups()), strict=True))
    check(all(rows[s]["checks"] > 0 and rows[s]["mismatch"] == 0 for s in ("meta", "dir")),
          "MO2 sampling missing or mismatched")
    check(rows["poll"]["prescan_hits"] == rows["dir"]["hits"] > 0, "prescan drift")
    return rows


def combined_run(trial, tag, *, filling=False, modules=(), audit_shaders=False, expected_vfs=None):
    ref = load(ROOT / "verification/dispatch/comparison.json")["diagnostic"]
    run = suite(trial, tag, ref, ROOT / ".local/comboTrial/A1", fill=filling, audit_shaders=audit_shaders,
                extra_modules=("SkyrimChildWalk.dll", *modules), expected_vfs=expected_vfs)
    path = trial / tag
    meta = load(path / "session.json")
    run["children"] = children(read(path / "SkyrimChildWalk.log"), meta["game_pid"], "fast", "save" in run)
    run["large"] = large(read(path / "LoadAccel.log"), "fast")
    run["vfs_checks"] = mo_accel(read(path / "usvfs.log"))
    check("Enabled=0 in INI: nothing installed" in required(
        r"^.*\[EnableParentIndex\].*$", read(path / "FasterSaveAndStartupLoading.log"))[0],
        "unexpected second index")
    check(run["children"]["tid"] == load(path / "arrival.json")["tid"], "loader thread changed")
    return run


def check_runs(runs, reference):
    for a, b in zip(runs, runs[1:]):
        check(a["timestamps"].get("save_post", a["timestamps"]["loading_closed"]) < b["timestamps"]["mo"],
              "overlapping sessions")
    for r in runs:
        check(r["shader_cache"]["signature"] == reference["shader_cache"]["signature"], "shader drift")
        check(r["common"] == runs[0]["common"], "common input or plugin drift")
        check(r["copy"] == reference["copy"], "unexpected change in staging")
        for key in ("calls", "player", "zero", "checks", "present", "added", "direct", "length"):
            check(r["children"][key] == runs[0]["children"][key], "registration drift")
        check(r["large"]["counts"] == runs[0]["large"]["counts"], "reference counts drift")


def summary(rows):
    keys = ("mo_to_game", "game_to_input", "input_to_data", "data_to_menu", "mo_to_menu",
            "mo_to_ready", "d3d_to_input", "game_to_skse_fcl", "postpost_to_d3d", "root_build")
    return {k: {name: round(fn([r["seconds"][k] for r in rows]), 6)
                for name, fn in (("mean", mean), ("min", min), ("max", max), ("median", median))}
            for k in keys}


def report(trial):
    tags = ("B1", "B2", "B3")
    rows = [combined_run(trial, tag, filling=tag == "B1") for tag in tags]
    check_runs(rows, load(ROOT / "verification/all/comparison.json")["runs"][1])
    check("navigation" in rows[-1] and "save" in rows[-1], "missing live checks")
    files = load(trial / "before.json")
    return dict(runs=rows, warm=summary(rows[1:]), all=summary(rows),
                restoration=verify_restore(trial), plugins=files["plugins"],
                vfs={k: v["sha"] for k, v in files["B"].items()})


if __name__ == "__main__":
    trial = ROOT / ".local/boostTrial"
    out = ROOT / "verification/boost"
    values = report(trial)
    arrivals = [delivery(trial / r["label"]) for r in values["runs"]]
    save_json(out / "comparison.json", values)
    save_json(out / "drives.json", disk_report(trial))
    save_json(out / "dispatch.json", dict(runs=arrivals))
    print(values["warm"]["mo_to_ready"])
