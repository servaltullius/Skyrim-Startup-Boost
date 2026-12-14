"""Compare timed FSSAL test launches. Uses archived logs only."""
from hashlib import sha256
from pathlib import Path
from statistics import mean
import sys
import json
import re

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "startup"))
from profile_start import read, required, analyze
from parallel.compare import check, digest, load, kid_summary

TRIAL = ROOT / ".local" / "engineTrial"
OUTPUT = ROOT / "verification" / "engine"
PLUGIN = "FasterSaveAndStartupLoading"


def load_accel(log):
    summaries = [s for s in log.splitlines() if "SUMMARY at kDataLoaded" in s]
    check(len(summaries) == 2 and log.count(": CLEAN") >= 2, "LoadAccel audit incomplete")
    out = {}
    for s in summaries:
        name = "large_refs" if "LARGE REFS" in s else "source_lists"
        matched = required(r"calls (\d+), .*?MISMATCHES (\d+), time spent ([\d.]+) s \(engine ([\d.]+) s", s)
        out[name] = dict(calls=int(matched[1]), mismatches=int(matched[2]),
                         total_s=float(matched[3]), engine_s=float(matched[4]))
    check(len(out) == 2 and not any(r["mismatches"] for r in out.values()), "LoadAccel mismatch")
    return out


def features(log):
    check(f"{PLUGIN} 2.0.1 " in log, "FSSAL version")
    check("[EnableParentIndex] Enabled=0 in INI: nothing installed" in log,
          "unexpected EnableParentIndex state")
    summaries = dict(re.findall(r"\[(\w+)\] SUMMARY at kDataLoaded: (.+)", log))
    names = {"PluginFileMap", "DynamicCastCache", "ModListIndex", "SourceListFastMiss",
             "LargeRefErase", "AudioFileFoundFast", "IniSettingGetFast",
             "EsmBgPrefetch", "BSStringPoolFast"}
    check(set(summaries) == names, "missing or extra feature summary")
    for key in names - {"EsmBgPrefetch"}:
        check(f"[{key}] installed:" in log, f"not installed: {key}")
        summary = summaries[key]
        if key == "ModListIndex":
            check(summary.count("(on:") == 3, "partial ModListIndex")
        else:
            check(summary.startswith("on,"), f"disabled: {key}")
        checks = [int(x) for x in re.findall(r"checks (\d+)", summary)]
        mismatches = [int(x) for x in re.findall(r"MISMATCHES (\d+)", summary)]
        check(checks and min(checks) and len(checks) == len(mismatches) and not sum(mismatches),
              f"comparison failed: {key}")
    check(not re.search(r"\[error\]|\bMISMATCH\b|\bMISMATCHES [1-9]", log), "module error")
    pfm = summaries["PluginFileMap"]
    for key in ("failed", "pageErrors", "iatTamper"):
        check(int(required(key + r" (\d+)", pfm)[1]) == 0, "file map error")
    return dict(summaries=summaries,
                checks=sum(int(n) for v in summaries.values() for n in re.findall(r"checks (\d+)", v)),
                mismatches=0, mapped=int(required(r"files mapped (\d+)", pfm)[1]),
                dynamic_cast_hit_rate=float(required(r"hitRate ([\d.]+)%", summaries["DynamicCastCache"])[1]),
                prefetch_mib=float(required(r"([\d.]+) MiB warmed", summaries["EsmBgPrefetch"])[1]),
                string_lookups=sum(int(n) for n in re.findall(r"(?:CI|CS) (\d+)", summaries["BSStringPoolFast"])))


def measure(label, base):
    folder = TRIAL / label
    result = analyze(folder)
    session = result["session"]
    check(session["label"] == label and session["variant"] == label[0], "wrong trial")
    check(base["control"] == load(folder / "control.json"), "control changed")
    check(base["profile"] == session["profile"], "profile changed")
    for key in ("plugins", "modlist", "loadorder"):
        check(session[key] == base["control"][key + ".txt"], key + " changed")
    check(session["usvfs_hash"] == base["control"]["usvfs_x64.dll"], "USVFS changed")
    check("[RootBuilder] Clear complete!" in read(folder / "mo_interface.log"), "root cleanup")
    menu = result["devbench"]["menu"]
    check(menu["controlsReady"] and menu["inputReady"] and menu["main"] and menu["frame"] > 0, "menu")
    skse = [s.split(" loaded correctly (handle ")[0] for s in read(folder / "skse64.log").splitlines()
            if " loaded correctly (handle " in s]
    regular = [s for s in skse if not s.startswith("plugin " + PLUGIN + ".dll ")]
    path = folder / (PLUGIN + ".log")
    expect = label.startswith("B")
    check(len(skse) - len(regular) == int(expect) and path.is_file() == expect, "deployment mismatch")
    check(len(set(regular)) == len(regular) and regular, "invalid DLL list")
    modules = features(read(path)) if expect else None
    la = load_accel(read(folder / "LoadAccel.log"))
    fcl = required(r"Generator: done in \d+ ms .*?files=(.*)", read(folder / "FasterCellLookup.log"))[1]
    common = dict(skse_count=len(regular), skse_order_sha=digest(regular), fcl=fcl,
                  kid_rows=result["kid_rows"], kid_ini=result["kid_ini"],
                  load_accel_calls={k: v["calls"] for k, v in la.items()})
    kid, rows = kid_summary(folder, result)
    sec = result["seconds"]
    for k, v in la.items():
        sec[k + "_engine"] = v["engine_s"]
        sec[k + "_total"] = v["total_s"]
    return dict(label=label, variant=label[0], seconds=sec, common=common, loaded=len(skse),
                fssal=modules, load_accel=la, kid=kid, entries=rows, timestamps=result["timestamps"],
                devbench=dict(input_ready=menu["inputReady"], main=menu["main"],
                              message_box=menu["messageBoxOpen"], frame=menu["frame"]),
                system_cpu=result["system_cpu"])


def report():
    base = load(TRIAL / "before.json")
    runs = [measure(label, base) for label in ("A1", "B1", "B2", "A2")]
    check(all(r["common"] == runs[0]["common"] for r in runs), "control data changed")
    for earlier, later in zip(runs, runs[1:]):
        check(earlier["timestamps"]["loading_closed"] < later["timestamps"]["mo"], "overlap")
    ref = runs[0]["entries"]
    historical = {p.stem: load(p)["kid_totals_sha256"]
                  for p in (ROOT / "verification" / "startup").glob("stock*.json")}
    for r in runs:
        entries = r.pop("entries")
        r["kid"].update(removed_vs_first=[list(v) for v in sorted((ref - entries).elements())],
                        added_vs_first=[list(v) for v in sorted((entries - ref).elements())],
                        previous_matches=sorted(k for k, v in historical.items() if v == r["kid"]["sha256"]))
        x = r["seconds"]
        check(abs(x["mo_to_menu"] - x["mo_to_game"] - x["game_to_input"] -
                  x["input_to_data"] - x["data_to_menu"]) < .003, "phase sum")
    keys = ("mo_to_game", "game_to_input", "input_to_data", "game_to_data", "data_to_menu",
            "game_to_menu", "mo_to_menu", "source_lists_engine", "large_refs_engine",
            "source_lists_total", "large_refs_total")
    comparison = {}
    for key in keys:
        a, b, c, d = [r["seconds"][key] for r in runs]
        original, trial = mean((a, d)), mean((b, c))
        comparison[key] = dict(original_s=round(original, 4), trial_s=round(trial, 4),
                               saved_s=round(original-trial, 4),
                               saved_percent=round(100*(original-trial)/original, 2) if original else None,
                               paired_savings_s=[round(a-b, 3), round(d-c, 3)])
    final = load(TRIAL / "verified.json")
    check(final["lease_released"] and final["rootbuilder"] and not final["running"], "cleanup")
    check(final["control"] == base["control"] and final["test_files_absent"] == 3, "restore")
    for name, sha in base["B"].items():
        check(sha256((TRIAL / "held" / name).read_bytes()).hexdigest().upper() == sha,
              "test file changed")
    return dict(profile=base["profile"], usvfs=base["control"]["usvfs_x64.dll"], package=base["B"],
                comparison=comparison, runs=runs,
                restoration=dict(controls=len(base["control"]), files_absent=final["test_files_absent"],
                                 root_builder_clear=True, lease_released=True, checked=final["checked"]))


if __name__ == "__main__":
    data = report()
    OUTPUT.mkdir(exist_ok=True)
    (OUTPUT / "comparison.json").write_text(
        json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf8")
    print(json.dumps(data["comparison"], indent=2))
