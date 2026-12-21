"""Check consecutive real launches without discarding failures or switching inputs."""
from argparse import ArgumentParser
from datetime import datetime
from pathlib import Path
import gzip
import hashlib
import json
import math
import re

from . import mo2_ui
from .installed_guard import fingerprint, read, require
from .support.pg_cache import classification

# The isolated candidate and the live installation never share one streak.
FORMAL = ("rdf-full", "installed")


def assets(d):
    """Use the pre-launch inventory, without warming hundreds of GB of assets before launch."""
    with gzip.open(d / "before.gz", "rt", encoding="utf-8") as stream:
        inventory = json.load(stream)
    # Include every extension, even previously unknown plugin configuration
    # formats. Use the already recorded hashes where available.
    assets = {key: row for key, row in inventory.items()
              if key.startswith(("mods/", "overwrite/"))}
    require(assets, "Missing asset inventory")
    archive = d / "diagnostic-backup.json"
    if archive.is_file():
        assets.update({key: row for key, row in read(archive).items() if key.startswith("cache/")})
    return assets


def asset_signature(d, *, legacy_rdf=False):
    items = assets(d)
    if legacy_rdf:
        # Old stock RDF decision logs predate classification backups. Never
        # apply this to the timed pair, the formal group or a new launch.
        items = {k: v for k, v in items.items() if not classification(k)}
    return fingerprint(items)


def changes(previous, current):
    """Explain an inventory mismatch without exposing paths or accepting changed assets."""
    from collections import Counter
    old, new = assets(previous), assets(current)
    result = Counter()
    for name in old.keys() | new.keys():
        if name not in old:
            action = "added"
        elif name not in new:
            action = "removed"
        elif old[name] == new[name]:
            continue
        elif old[name][0] != new[name][0]:
            action = "size"
        else:
            action = "metadata"
        result[(action, Path(name).suffix.lower() or "<other>")] += 1
    return [dict(action=action, extension=ext, count=count) for (action, ext), count in sorted(result.items())]


def read_ahead(suite, loader, inventory):
    """Check the work reported by Full 1.2.3.1, including files never queued."""
    hkx = re.findall(r"\] HKX_READ queued=(\d+) done=(\d+) bytes=(\d+) ms=(\d+) pending=(\d+)$",
                     suite, re.MULTILINE)
    require(len(hkx) == 1, "Missing or duplicate HKX evidence")
    queued, done, size, ms, pending = map(int, hkx[0])
    files, total = inventory["files"], inventory["bytes"]
    require(inventory["count_matches"] and files == queued == done and total == size and not pending,
            f"HKX inventory difference: unqueued={files-queued}, unfinished={queued-done}, "
            f"unread_bytes={total-size}, pending={pending}")
    clock = r"^\[(\d\d:\d\d:\d\d\.\d{3})\]"
    start = re.findall(clock + r".* Schedule0 pid=", suite, re.MULTILINE)
    finish = re.findall(clock + r" \[FullPrefetch\] complete files=(\d+)$", loader, re.MULTILINE)
    summary = re.findall(r"\[EsmBgPrefetch\] SUMMARY at kDataLoaded: files (\d+), "
                         r"([\d.]+) MiB warmed in ([\d.]+) s \(budget (\d+) MiB\)$", loader, re.MULTILINE)
    require(len(start) == len(finish) == len(summary) == 1, "Missing or duplicate prefetch evidence")
    opened, mib, seconds, budget = summary[0]
    def millis(stamp):
        h, m, s, ms = map(int, re.split("[:.]", stamp))
        return ((h*60+m)*60+s)*1000+ms
    delta = (millis(start[0]) - millis(finish[0][0])) % 86400000
    require(0 < delta < 600000 and opened == finish[0][1] and int(opened) > 0
            and 0 < float(mib) < int(budget) and float(seconds) >= 0,
            "Late, inconsistent or budget-limited prefetch")
    return dict(hkx_ms=ms, opened=int(opened), mib=float(mib), seconds=float(seconds), budget=int(budget))


def stock_result(d, layout):
    """Recheck the provider and actual accelerated calls for a formal stock launch."""
    from .installed import check_probe
    pid = read(d / "session.json")["gameProcessId"]
    digest = read(d / "stock.json")["hash"]
    reference = read(d / "rdf-reference.json")
    prior = read(d / "stock-menu.json")["prior"]
    suite = (d / "logs/ActiveStartupSuite.log").read_text(encoding="utf-8-sig")
    require(re.fullmatch(r"T[0-9]{3}", prior) and re.fullmatch(r"T[0-9]{3}", reference["reference"])
            and prior != reference["reference"] and digest == layout["plugins"]["raceswapper.dll"]
            and read(d / "race-winner.json") == {"pid": pid, "sha256": digest}
            and read(d / "exit.json") == {"pid": pid, "code": 0}
            and check_probe(suite, "rdf-full") == read(d / "rdf-result.json") == reference["expected"],
            "Stock RDF integration not verified")
    plan = read(d / "plan.json")
    if plan.get("archive_scan") is not None or "BSA_READ " in suite or "BSA_EMBEDDED " in suite:
        from .installed import ARCHIVE_SCANS, PAIR, check_archives, name_signature, verify_archive_coverage, verify_full_menu
        require(plan.get("archive_scan") in ARCHIVE_SCANS and
                plan["suite"][PAIR[1]] == name_signature(plan.get("name_scan"), plan["archive_scan"], plan.get("cell_scan"), plan.get("pg_rules"), plan.get("image_prep"), plan.get("menu_faces"), plan.get("live_walk")) and
                check_archives(suite, True, plan["archive_scan"]) == read(d / "archive-result.json"),
                "BSA read evidence has changed")
        control = d.parent / reference["reference"]
        verify_full_menu(d, control, "rdf-full-audit")
        verify_archive_coverage(read(d / "archive-result.json"), read(control / "archive-result.json"))
        verify_full_menu(d, d.parent / prior, "rdf-full")
    if plan.get("live_walk") or "LIVE_WALK " in suite or "LIVE_WALK_RESULT " in suite:
        require(plan.get("live_walk") is True and plan.get("menu_faces") is True, "Unverified directory settings")
        from .installed import FULL1231, FULL_PAIRS
        if plan["suite"] == FULL_PAIRS[FULL1231]:
            from startup.oar.hash_inputs import replay
            loader = (d / "logs/ActiveStartupSuite.Loader.log").read_text(encoding="utf-8-sig")
            read_ahead(suite, loader, replay(d.parent, d.name))
    if plan.get("menu_faces") or "MENU_FACES " in suite or "MENU_FACE_RESULT " in suite:
        require(plan.get("menu_faces") is True and plan.get("image_prep") is True, "Unverified menu font settings")
    if plan.get("image_prep") or "IMAGES " in suite or "IMAGE_RESULT " in suite:
        require(plan.get("image_prep") is True and plan.get("pg_rules") is True, "Unverified image settings")
    if plan.get("pg_rules") or "PG_RULES " in suite or "PG_RULE_RESULT " in suite:
        require(plan.get("pg_rules") is True and plan.get("cell_scan") is True, "Unverified PGLite settings")
    if plan.get("cell_scan") or "MODEX_CELLS " in suite or "MODEX_CELL_RESULT " in suite:
        require(plan.get("cell_scan") is True and plan.get("name_scan") == "on",
                "Unverified Modex settings")
    if plan.get("name_scan"):
        from . import oar_names
        from .installed import verify_full_menu
        require(plan["name_scan"] == "on" and re.fullmatch(r"T[0-9]{3}", plan["name_reference"]),
                "Invalid formal OAR trial")
        audit = d.parent / plan["name_reference"]
        verify_full_menu(d, audit, "rdf-full", name_audit=True)
        result, outcome = oar_names.check(d, "on", audit)
        require(result == read(d / "name-result.json") and outcome == read(d / "name-outcome.json"),
                "OAR trial evidence has changed")


def same_launch(suite, loader, pid, start, ready):
    """Reject logs of another launch, even when their contents are complete."""
    require(re.findall(r"\] SUITE_(?:INIT1 disabled=0|MENU1) pid=(\d+)\b", suite) == [str(pid)] * 2,
            "Suite log of another game")
    began = datetime.fromtimestamp(start)
    began = ((began.hour * 60 + began.minute) * 60 + began.second) * 1000 + began.microsecond // 1000
    for log in (suite, loader):
        stamp = re.match(r"\[(\d\d):(\d\d):(\d\d)\.(\d{3})\]", log)
        require(stamp, "Missing log start")
        h, m, s, ms = map(int, stamp.groups())
        require((((h * 60 + m) * 60 + s) * 1000 + ms - began) % 86400000 <= (ready - start) * 1000,
                "Log starts outside this launch")


def display_mode(d):
    """Use the game's own render log, bound to the same trial as the timing."""
    name = "skse/SSEDisplayTweaks.log"
    size, modified, digest, _ = read(d / "diagnostic-changes.json")[name]
    data = (d / "held" / hashlib.sha256(name.encode()).hexdigest()).read_bytes()
    require(len(data) == size and hashlib.sha256(data).hexdigest() == digest
            and read(d / "game.json")["time"] <= modified / 1e9 <= read(d / "timing.json")["ready_at"],
            "Missing or stale display log")
    log = data.decode("utf-8-sig", errors="replace")
    sizes = re.findall(r"\[Render\] Resolution override: \((\d+x\d+)\)", log)
    requested = re.findall(r"\[Render\] \[D3D\] Requesting mode: (\d+x\d+)@", log)
    require(len(sizes) == 1 and sizes == requested, "Ambiguous display mode")
    return sizes[0]


def workload_result(samples, begin, ready, display):
    """Replay the optional 1 Hz launch samples. A process burst can end before the menu CPU check."""
    launch = [sample for sample in samples if begin <= sample[0] <= ready]
    times = [begin, *(s[0] for s in launch), ready]
    require(launch and all(0 <= b - a <= 2.0 for a, b in zip(times, times[1:])),
            "Incomplete launch monitoring")
    width, height, hz = launch[0][1]
    require(f"{width}x{height}" == display and hz > 0 and all(s[1] == launch[0][1] for s in launch),
            "Display changed during launch")
    peak = max((s[5]["vmmemWSL"] for s in launch if len(s) > 5 and "vmmemWSL" in s[5]), default=None)
    return dict(refresh=hz, samples=len(launch), compiler_samples=sum(bool(s[2]) for s in launch),
                wsl_peak_percent=peak)


def installed_result(d):
    """The live package has no separate audit run. Require all of its accelerations in this launch."""
    from startup.oar.hash_inputs import replay
    from .compat import check_full
    from .installed import (check_probe, image_result, menu_route_result, supported_install, full_profile_result,
                            PRIVATE_BUILDS, QHD_FONTS_DLL, RELAY_BUILDS, PAIR, FULL1232, FULL_PAIRS)
    suite = (d / "logs/ActiveStartupSuite.log").read_text(encoding="utf-8-sig")
    loader = (d / "logs/ActiveStartupSuite.Loader.log").read_text(encoding="utf-8-sig")
    pair = read(d / "plan.json")["suite"]
    require(pair == read(d / "layout.json")["suite"], "Not the live installation")
    same_launch(suite, loader, read(d / "session.json")["gameProcessId"], read(d / "game.json")["time"],
                read(d / "timing.json")["ready_at"])
    check_full(suite, "on")
    private = pair[PAIR[0]] in PRIVATE_BUILDS
    display = None
    if private or pair[PAIR[0]] == FULL_PAIRS[FULL1232][PAIR[0]]:
        require(supported_install(FULL1232, pair), "Unexpected Test 7 build or INI")
        full_profile_result(suite, loader, dll=pair[PAIR[0]])
        display = display_mode(d)
    if private:
        if display == "2560x1440":
            image_result(suite, False, dll=pair[PAIR[0]])
        else:
            if pair[PAIR[0]] in (QHD_FONTS_DLL, *RELAY_BUILDS):
                menu_route_result(suite, relay_build=pair[PAIR[0]] in RELAY_BUILDS)
            require(suite.count("] PHOTO_RESIZE ") == 1 and
                    "] PHOTO_RESIZE installed=0 native=0 checked=0 used=0 different=0 disable=0" in suite,
                    "Unexpected QHD processing")
    check_probe(suite, "rdf-full")
    read_ahead(suite, loader, replay(d.parent, d.name))
    return display


def attempt(d, *, button=False):
    """An incomplete attempt stays in the sequence even if the next run succeeds."""
    row = {"id": d.name, "valid": False, "under60": False}
    for file in ("timing", "load"):
        p = d / (file + ".json")
        if p.exists():
            row.update(read(p))
    launch = read(d / "starting.json")
    if launch.get("diagnostic"):
        row["mode"] = "diagnostic"
        return row
    if (d / "launcher.json").is_file():
        # The layout still names the installed manager. This launch used another one.
        row["mode"] = "launcher-trial"
        return row
    if (d / "plan.json").is_file() and read(d / "plan.json").get("mode") in ("image-trial", "image-audit"):
        row["mode"] = "image-experiment"
        return row
    window = (launch.get("ui") or (d / mo2_ui.MARK).is_file() or (d / mo2_ui.PRESS).is_file()
              or "press_to_ready_sec" in row)
    if window and not button:
        # Started from the MO2 window, so the time includes the window and the press.
        row["mode"] = "ui-trial"
        return row
    if button:
        require(launch.get("ui") is True, "Not a window run")
    if not (d / "complete.json").is_file():
        if (d / "menu-only.json").is_file():
            row["mode"] = "menu-only"
        return row
    plan = read(d / "plan.json")
    measurements = read(d / "metrics.json")
    complete = read(d / "complete.json")
    layout = read(d / "layout.json")
    restoration = read(d / "restored.json")
    require(not restoration["changed"] and not restoration["added"] and not read(d / "crashes.json") and
            (d / "released.json").is_file() and (d / "saves-restored.json").is_file() and
            read(d / "winner.json") == plan["suite"] and fingerprint(layout) == plan["fingerprint"],
            "Incomplete restoration or changed inputs")
    display = None
    if plan["mode"] == "rdf-full":
        stock_result(d, layout)
    elif plan["mode"] == "installed":
        display = installed_result(d)
    seconds = row["mo_to_ready_sec"]
    require(math.isfinite(seconds) and 0 < measurements["mo_to_event_sec"] <= seconds + 0.002 and
            complete["under60"] == (seconds < 60) and row["first_load_sec"] > 0, "Timing mismatch")
    require(complete["low_load"] == (measurements["cpu"] <= 2), "Load classification mismatch")
    world = read(d / "world.json")
    group = fingerprint([plan["mode"], layout, plan["suite"], plan["pair"], row["plugins"], row["light"],
                         asset_signature(d), plan.get("classification"), measurements["oar_skipped"],
                         (d / "confirmation.json").exists()])
    if plan.get("direct_diagnostics"):
        require(plan["direct_diagnostics"] is True and plan["mode"] == "installed", "Unknown diagnostic mode")
        group = fingerprint([group, "direct-diagnostics"])
    if display:
        row["display"] = display
        group = fingerprint([group, display])
        if (d / "workload.json").is_file():
            load = workload_result(read(d / "workload.json"), read(d / "launch.json")["mo"],
                                   row["ready_at"], display)
            row["workload"] = load
            group = fingerprint([group, load["refresh"]])
    if button:
        require(plan["mode"] == "installed", "Not the installed Full configuration")
        mark = read(d / mo2_ui.MARK)
        times = mo2_ui.timing(d, read(d / "game.json")["time"])
        require(all(abs(row[k] - v) <= .002 for k, v in times.items()) and
                abs(row["press_to_ready_sec"] + times["mo_to_press_sec"] - seconds) <= .002
                and read(d / "clear.json")["clear"] >= read(d / "quit.json")["time"]
                and read(d / "ui-exit.json") == {"pid": read(d / "launch.json")["pid"], "code": 0}
                and re.fullmatch("[0-9a-f]{64}", mark["loader"]), "Invalid UI timing or cleanup")
        group = fingerprint(["button", group, mark["delay"], mark["loader"]])
    row.update(group=group, mode=plan["mode"], under60=seconds < 60, valid=True,
               world=fingerprint(world), kid=measurements["kid"]["digest"],
               event_sec=measurements["mo_to_event_sec"], low_load=launch["cpu"] <= 2 and complete["low_load"])
    if "workload" in row:
        load = row["workload"]
        if load["compiler_samples"] or (load["wsl_peak_percent"] or 0) > 200:
            row["low_load"] = False
    return row


def button_report(root, first, last, reference):
    """Replay a contiguous range, counting only verified presses against the original MO2 clock."""
    require(all(re.fullmatch(r"T[0-9]{3}", tag) for tag in (first, last, reference))
            and reference < first <= last, "Invalid UI range")
    baseline = root / reference
    base = attempt(baseline)
    require(base["valid"] and base["mode"] == "rdf-full" and unaccelerated_oar(baseline), "Missing Full reference")
    expected = playthrough(baseline)
    rows = []
    for n in range(int(first[1:]), int(last[1:]) + 1):
        d = root / f"T{n:03}"
        try:
            row = attempt(d, button=True)
            require(row["valid"] and playthrough(d) == expected, "Incomplete UI trial or world mismatch")
        except EVIDENCE_ERRORS:
            row = dict(id=d.name, valid=False, under60=False)
        rows.append(row)
    return rows


def evaluate(rows, *, low_load=False):
    consecutive = best = 0
    prior = None
    for row in rows:
        if row["valid"] and row["under60"] and (not low_load or row["low_load"]):
            current = row["group"], row["world"]
            consecutive = consecutive + 1 if current == prior else 1
            best = max(best, consecutive)
            prior = current
        else:
            consecutive = 0
            prior = None
    return best, consecutive


def formal_profile(d):
    if not (d / "comparison.json").is_file():
        return "Boost QA " + d.name
    comparison = read(d / "comparison.json")
    last = comparison["last"]
    if "first" in comparison:
        first = comparison["first"]
        control = comparison.get("control", first)
        require(all(re.fullmatch(r"T[0-9]{3}", t) for t in (first, d.name, last, control)),
                "Invalid profile tag")
        if control != first:
            require(int(control[1:])+2 < int(first[1:]) and
                    read(d / "rdf-reference.json")["reference"] == control and
                    read(d / "plan.json")["name_reference"] == f"T{int(control[1:])+1:03}" and
                    read(d / "stock-menu.json")["prior"] == f"T{int(control[1:])+2:03}",
                    "Different controls on resumed comparison")
        start = int(first[1:]) + (3 if control == first else 0)
        require(start <= int(d.name[1:]) <= int(last[1:]) <= start+9,
                "Invalid comparison range")
    else:
        require(last == d.name, "Foreign comparison")
    restored = read(d / "comparison-restored.json")
    released = read(d / "released.json")
    require(restored["last"] == released["comparison"] == last and
            restored["time"] <= released["time"], "Unreleased comparison")
    return "Boost QA " + last


def playthrough(d):
    """Recheck the menu boundary, save, and recovery before comparing Full results."""
    from .installed import MISSING, menu_signals
    plan = read(d / "plan.json")
    session = read(d / "session.json")
    launch = read(d / "launch.json")
    game = read(d / "game.json")["time"]
    timing = read(d / "timing.json")
    checked = read(d / "checked.json")
    load = read(d / "load.json")
    requested = read(d / "loading.json")["at"]
    require(plan["mode"] in (*FORMAL, "image-trial") and not checked["menu_only"]
            and session["profile"] == formal_profile(d) and session["mo2ProcessId"] == launch["pid"]
            and read(d / "exit.json") == {"pid": session["gameProcessId"], "code": 0}
            and not any((d / f).exists() for f in ("hkx-study.json", "archive-latency.json", "diagnostic.json")),
            "Not an isolated Full playthrough")
    ready = timing["ready_at"]
    require(menu_signals(read(d / "readiness.json"))
            and launch["mo"] < game < ready <= requested < checked["time"]
            and abs(ready - launch["mo"] - timing["mo_to_ready_sec"]) <= .002
            and abs(game - launch["mo"] - timing["mo_to_game_sec"]) <= .002
            and abs(ready - game - timing["game_to_ready_sec"]) <= .002, "Unverified menu timing")
    require(0 < load["first_load_sec"] <= checked["time"] - requested
            and int(load["cell"], 16) == 0x165A3, "Incomplete first load")
    if (d / "confirmation.json").is_file():
        notice = read(d / "confirmation.json")
        require(notice["missing"] == sorted(MISSING) and notice["button"] == 0
                and requested <= notice["time"] <= requested + load["first_load_sec"]
                and 0 < load["after_confirmation"] <= load["first_load_sec"], "Unexpected warning")
    else:
        require(load["after_confirmation"] is None, "Missing warning evidence")
    before = read(d / "saves-before.json")["files"]
    require(before and before == read(d / "saves-restored.json")["files"]
            and read(d / "released.json")["time"] >= checked["time"], "Failed save restoration")
    world = read(d / "world.json")
    require(set(world) == {"inventory", "quests", "player", "mcm", "skyui", "difficulty"}
            and all(type(n) is int and n >= 0 and re.fullmatch("[0-9a-f]{64}", digest)
                    for n, digest in world.values()), "Missing world evidence")
    return plan["pair"], world


def unaccelerated_oar(d):
    plan = read(d / "plan.json")
    log = (d / "logs/ActiveStartupSuite.log").read_text(encoding="utf-8-sig")
    return (plan.get("name_scan") in (None, "off") and "OAR_PROJECTS skipped=" in log
            and not any(marker in log for marker in ("OAR_NAMES_SCAN installed=", "OAR_REFRESH installed=",
                "OAR_PROJECTS installed=", "OAR_BATCH_START installed=", "OAR_LENGTH installed=")))


EVIDENCE_ERRORS = (OSError, ValueError, KeyError, TypeError, IndexError, OverflowError, EOFError)


def qualify(trials, rows, reference, mode="rdf-full"):
    """Keep failed and incomparable starts in launch order, including changed worlds."""
    require(mode in FORMAL, "Unknown formal configuration")
    require(re.fullmatch("T[0-9]{3}", reference), "Invalid world reference")
    baseline = next((d for d, row in zip(trials, rows, strict=True)
                     if d.name == reference and row["valid"] and row["mode"] == "rdf-full"), None)
    require(baseline is not None and unaccelerated_oar(baseline),
            "Expected a completed Full reference without OAR acceleration")
    expected = playthrough(baseline)
    for d, row in zip(trials, rows, strict=True):
        if not row["valid"] or d == baseline:
            continue
        if row["mode"] != mode:
            row.update(valid=False, mode="other-configuration")
        else:
            try:
                if playthrough(d) != expected:
                    row.update(valid=False, mode="save-or-world-mismatch")
            except EVIDENCE_ERRORS:
                row.update(valid=False, mode="invalid-playthrough")


def replay_attempt(d):
    try:
        return attempt(d)
    except EVIDENCE_ERRORS:
        # Keep the failed start in sequence, never join its neighbours.
        return dict(id=d.name, mode="invalid-evidence", valid=False, under60=False)


def report(root, world_reference=None, mode="rdf-full"):
    trials = sorted((p for p in root.iterdir() if p.is_dir() and re.fullmatch(r"T[0-9]{3}", p.name)
                     and (p / "starting.json").is_file()), key=lambda p: read(p / "starting.json")["requested"])
    rows = [replay_attempt(d) for d in trials]
    if world_reference:
        qualify(trials, rows, world_reference, mode)
        print("Full save and world reference (original OAR)", world_reference, "configuration", mode)
    for r in rows:
        print(r["id"], r.get("mode", "incomplete"), r.get("mo_to_ready_sec"), r.get("first_load_sec"),
              "low load" if r.get("low_load") else "check load", r.get("group", "")[:12],
              r.get("world", "")[:12], r.get("kid", "")[:12])
    if not world_reference:
        print("Inventory only. Supply --world-reference for verified streaks.")
        return
    best, latest = evaluate(rows)
    print("Total attempts", len(rows), "best streak", best, "current streak", latest)
    best, latest = evaluate(rows, low_load=True)
    print("Low-load verification, best streak", best, "current streak", latest)


if __name__ == "__main__":
    parser = ArgumentParser()
    parser.add_argument("root", type=Path)
    parser.add_argument("--mode", choices=FORMAL, default="rdf-full",
                        help="Count the isolated candidate or the live installation")
    action = parser.add_mutually_exclusive_group()
    action.add_argument("--changes", nargs=2, metavar=("PREVIOUS", "CURRENT"),
                      help="Count asset differences by extension across two pre-launch snapshots")
    action.add_argument("--buttons", nargs=2, metavar=("FIRST", "LAST"),
                        help="Replay the installed MO2 button trials separately, with T041 as reference")
    action.add_argument("--world-reference", help="Require the same Full save pair and six world digests")
    args = parser.parse_args()
    if args.buttons:
        rows = button_report(args.root, *args.buttons, "T041")
        for row in rows:
            print(row["id"], "MO2", row.get("mo_to_ready_sec"), "Run", row.get("press_to_ready_sec"),
                  "load", row.get("first_load_sec"), "valid", row["valid"], "low load", row.get("low_load"))
        print("Button trials (MO2 to ready), low-load best/current", *evaluate(rows, low_load=True))
        if not all(row["valid"] for row in rows):
            raise SystemExit(1)
    elif args.changes:
        require(all(re.fullmatch(r"T[0-9]{3}", t) for t in args.changes), "Invalid trial ID")
        print(json.dumps(changes(*(args.root / t for t in args.changes))))
    else:
        report(args.root, args.world_reference, args.mode)
