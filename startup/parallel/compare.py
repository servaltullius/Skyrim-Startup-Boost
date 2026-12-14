"""Re-evaluate a real MO2 startup crossover from retained local evidence."""
from collections import Counter
from datetime import datetime
from hashlib import sha256
import json
from pathlib import Path
import re
from statistics import mean, median
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "startup"))
from profile_start import analyze, read, required

TRIAL = ROOT / ".local" / "parallelTrial"
OUTPUT = ROOT / "verification" / "parallel"


def check(ok, why):
    if not ok:
        raise ValueError(why)


def load(path):
    return json.loads(read(path))


def digest(lines):
    return sha256("\n".join(lines).encode()).hexdigest()


def kid_summary(folder, record):
    # Keep the complete distribution fingerprint and report every difference.
    group, entries = None, []
    for line in read(folder / "po3_KeywordItemDistributor.log").split("*RESULT*")[-1].splitlines()[1:]:
        text = line.split("] ", 1)[-1]
        if text.startswith("*STATS"):
            break
        if not text.startswith("\t"):
            group = text
        elif " added to " in text:
            entries.append((group, text.split(" [0x")[0].strip(), text.split(" added to ")[-1]))
    fingerprint = sha256(json.dumps(sorted(entries)).encode()).hexdigest()
    check(fingerprint == record["kid_totals_sha256"], "KID parse mismatch")
    return dict(sha256=fingerprint, order=record["kid_order"]), Counter(entries)


def measure(folder, baseline):
    record = analyze(folder)
    session = record["session"]
    label, variant = session["label"], session["variant"]
    check(folder.name == label and variant == label[0], "run label")
    check(load(folder / "control.json") == baseline["control"], label + " control changed")
    for key in ("modlist", "plugins", "loadorder"):
        check(session[key] == baseline["control"][key + ".txt"], label + " profile changed")
    check(session["usvfs_hash"] == baseline[variant]["usvfs_x64.dll"]["sha"], "wrong DLL")
    check("[RootBuilder] Clear complete!" in read(folder / "mo_interface.log"), "cleanup")
    menu = record["devbench"]["menu"]
    check(menu["inputReady"] and menu["frame"] > 0 and menu["main"], "input/menu")
    timestamp = datetime.fromisoformat
    times = record["seconds"]
    stamps = record["timestamps"]
    check(timestamp(menu["checked"]) >= timestamp(stamps["loading_closed"]), "menu order")
    times["mo_to_loading_closed"] = round(
        (timestamp(stamps["loading_closed"]) - timestamp(stamps["mo"])).total_seconds(), 3)
    vfs = read(folder / "usvfs.log")
    # A child process may add nodes later. Compare the table at game attachment.
    game_line = required(r"^.*SkyrimSE\.exe:" + str(session["game_pid"]) + r"\b.*", vfs)
    attached = required(r"^attached to mod_organizer_instance_\d+ with (\d+) nodes, size ([,\d]+) B",
                        vfs[game_line.end():])
    bulk = re.findall(
        r"parallel bulk link: (\d+) dirs \((\d+) total ops, (\d+) scanned nodes\): "
        r"scan=(\d+) ms, insert=(\d+) ms", vfs)
    check(bool(bulk) == (variant == "B"), "wrong link mode")
    stats = [dict(zip(("directories", "operations", "scanned_nodes", "scan_ms", "insert_ms"),
                      map(int, row))) for row in bulk]
    skse = [s for s in read(folder / "skse64.log").splitlines() if "loaded correctly (handle " in s]
    check(skse and len(set(skse)) == len(skse), "SKSE inventory")
    la = [s for s in read(folder / "LoadAccel.log").splitlines() if "SUMMARY at kDataLoaded" in s]
    check(len(la) == 2 and all("MISMATCHES 0," in s for s in la), "LoadAccel check")
    fcl = required(r"Generator: done in \d+ ms .*?files=(.*)", read(folder / "FasterCellLookup.log"))[1]
    evidence = dict(nodes_at_attach=int(attached[1]), skse_plugins=len(skse),
                    skse_order_sha256=digest(skse), kid_rows=record["kid_rows"],
                    kid_ini=record["kid_ini"], fcl_summary=fcl,
                    load_accel_calls=[int(required(r"calls (\d+),", s)[1]) for s in la])
    summary, entries = kid_summary(folder, record)
    return dict(label=label, variant=variant, usvfs=session["usvfs"], seconds=times,
                kid=summary, entries=entries,
                vfs_allocated_bytes=int(attached[2].replace(",", "")), bulk=stats,
                controls_ready=menu["controlsReady"], frame=menu["frame"], evidence=evidence,
                timestamps=stamps, system_cpu=record["system_cpu"])


def compare(runs):
    check([row["variant"] for row in runs] == list("ABBA"), "expected ABBA")
    check(len({row["label"] for row in runs}) == len(runs), "duplicate run")
    for left, right in zip(runs, runs[1:]):
        check(left["timestamps"]["loading_closed"] < right["timestamps"]["mo"], "overlap")
        check(left["evidence"] == right["evidence"], "check content or VFS counters")
    keys = ("mo_before_root", "root_build", "mappings_to_game", "mo_to_game", "game_to_input",
            "input_to_data", "game_to_data", "data_to_menu", "game_to_menu", "mo_to_menu",
            "mo_to_loading_closed")
    result = {}
    for key in keys:
        a, b, c, d = [r["seconds"][key] for r in runs]
        base, candidate = mean((a, d)), mean((b, c))
        result[key] = dict(original_s=round(base, 4), parallel_s=round(candidate, 4),
                           saved_s=round(base - candidate, 4),
                           saved_percent=round(100 * (base - candidate) / base, 2) if base else None,
                           paired_savings_s=[round(a - b, 3), round(d - c, 3)])
    return result


def report():
    before = load(TRIAL / "before.json")
    packages = load(TRIAL / "packages.json")
    check(len(packages) == 4, "missing component")
    for name, item in packages.items():
        check(item["missing"] == 0 and item["original"].upper() == before["A"][name]["sha"]
              and item["parallel"].upper() == before["B"][name]["sha"], "package identity")
    labels = ["A1", "B1", "B2", "A2"]
    if (TRIAL / "A3" / "result.json").is_file():
        labels.append("A3")
    rows = [measure(TRIAL / label, before) for label in labels]
    reference = rows[0]["entries"]
    historical = {f.stem: load(f)["kid_totals_sha256"]
                  for f in (ROOT / "verification" / "startup").glob("stock*.json")}
    for row in rows:
        entries = row.pop("entries")
        row["kid"].update(
            removed_vs_first=[list(row) for row in sorted((reference - entries).elements())],
            added_vs_first=[list(row) for row in sorted((entries - reference).elements())],
            previous_matches=[name for name, h in sorted(historical.items()) if h == row["kid"]["sha256"]])
    result = dict(profile=load(TRIAL / "A1" / "session.json")["profile"], packages=packages,
                  comparison=compare(rows[:4]), runs=rows)
    if len(rows) == 5:
        # Preserve the planned ABBA set. A3 is an extra baseline after A2's CPU spike.
        check(rows[3]["timestamps"]["loading_closed"] < rows[4]["timestamps"]["mo"], "overlap")
        result["repeat_baseline"] = compare(rows[:3] + rows[4:])
    medians = {}
    for k in result["comparison"]:
        a, b = [median(r["seconds"][k] for r in rows if r["variant"] == mode) for mode in "AB"]
        medians[k] = dict(original_s=round(a, 4), parallel_s=round(b, 4),
                          saved_s=round(a - b, 4), saved_percent=round(100 * (a-b) / a, 2) if a else None)
    result["all_medians"] = medians
    proof = TRIAL / "verified.json"
    if proof.exists():
        final = load(proof)
        check(final["lease_released"] and final["rootbuilder"] and not final["running"], "cleanup")
        check(final["file_states"] == before["A"] and final["control"] == before["control"],
              "originals not restored")
        result["restoration"] = dict(files=len(before["A"]), controls=len(before["control"]),
                                     root_builder_clear=True, lease_released=True, checked=final["checked"])
    return result


if __name__ == "__main__":
    data = report()
    OUTPUT.mkdir(exist_ok=True)
    (OUTPUT / "comparison.json").write_text(
        json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf8")
    print(json.dumps(data["comparison"], indent=2))
