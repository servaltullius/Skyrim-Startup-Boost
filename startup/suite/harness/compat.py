"""Read per-feature decisions from ActiveStartupSuite.log. No MO2 access."""
import argparse
from pathlib import Path
import re

ROUTES = dict(PGLite="PathMatchSpecW", CRDW="FindFirstFileA", Modex="cell_stream", Wheeler="svg",
              PhotoMode="wic", MenuFonts="swf", OARNames="first_match", OARRefresh="sort")
# Core 1.2.3.13 and later report these four on every launch. They serve the game itself, not one mod.
COMMON = dict(MissingFiles="GetFileAttributesExA", SteamInput="SteamInput006", AddressLists="versiondb", PluginMemory="small_blocks")
# Core 1.2.3.15 and later also read the folders for the game itself, not only for CRDW.
FOLDERS = dict(FolderLists="FindFirstFileA")
ROW = re.compile(r"feature=(\w+) route=(\w+) image=([0-9a-f]{8}-[0-9a-f]{8}) "
                 r"state=(active|verified|native|mismatch|error) reason=(\w+) checked=(\d+) used=(\d+) different=(\d+)")


def require(value, message):
    if not value:
        raise ValueError(message)


def decisions(log):
    rows = {}
    for line in log.splitlines():
        if "] SUITE_COMPAT " not in line:
            continue
        row = ROW.fullmatch(line.split("] SUITE_COMPAT ", 1)[1])
        require(row, "Malformed SUITE_COMPAT row")
        name, route, image, state, reason, *counts = row.groups()
        require(name not in rows and ((ROUTES | COMMON | FOLDERS).get(name) == route or
                (name, route) in {("PhotoMode", "wic_icons"), ("KID", "plugin_filter")}), "Unexpected or duplicate decision")
        checked, used, different = map(int, counts)
        expected = "mismatch" if different else "active" if used else "verified" if checked else "native"
        require(state in ("error", expected), "Inconsistent compatibility counters")
        rows[name] = dict(route=route, image=image, state=state, reason=reason,
                          checked=checked, used=used, different=different)
    return rows


TEXT_ROW = re.compile(r"feature=(Modex|PhotoMode|KID) state=(active|verified|unused|unavailable|mismatch|error) "
                      r"checked=(\d+) used=(\d+) different=(\d+) restored=([01])")


def text_decisions(log):
    """Read the optional Windows conversion path separately from specialized work."""
    rows = {}
    for line in log.splitlines():
        if "] SUITE_TEXT " not in line:
            continue
        row = TEXT_ROW.fullmatch(line.split("] SUITE_TEXT ", 1)[1])
        require(row, "Malformed SUITE_TEXT row")
        name, state, *counts = row.groups()
        checked, used, different, restored = map(int, counts)
        require(name not in rows and different <= checked and (not used or checked),
                "Duplicate or unverified conversion")
        expected = ({"error"} if not restored else {"mismatch"} if different else {"active"} if used
                    else {"verified"} if checked else {"unused", "unavailable"})
        require(state in expected, "Inconsistent conversion counters")
        rows[name] = dict(state=state, checked=checked, used=used, different=different, restored=restored)
    return rows


def check_full(log, mode):
    """A local release measurement must actually exercise all eight routes."""
    rows = decisions(log)
    require(not text_decisions(log), "Unexpected alternative path in the specialized Full fixture")
    require(mode in ("audit", "on") and rows.keys() == ROUTES.keys(), "Incomplete compatibility evidence")
    target = ("verified", "audit") if mode == "audit" else ("active", "applied")
    for name, row in rows.items():
        require((row["state"], row["reason"]) == target and row["checked"] and
                not row["image"].endswith("-00000000"), f"Inactive or unverified feature {name}")
    return rows


def describe(log, previous=""):
    current, prior = decisions(log), decisions(previous)
    for name in dict.fromkeys((*ROUTES, *current, *prior)):
        row = current.get(name)
        before = prior.get(name, {}).get("state")
        transition = f" was={before}" if before and (not row or before != row["state"]) else ""
        if not row:
            yield f"{name:12} unreported{transition}"
            continue
        change = " image changed" if name in prior and prior[name]["image"] != row["image"] else ""
        yield (f"{name:12} {row['state']:9} {row['reason']} checked={row['checked']} "
               f"used={row['used']} different={row['different']} image={row['image']} route={row['route']}{change}{transition}")


EXTRA = {
    "KID": r"KID_INDEX |KID_DONE |KID_FILTER ",
    "RDF": r"RDF_PROBE |RDF_RESULT |SUITE_MODULE1 module=RaceModelProbe native=",
    "OARProjects": r"OAR_PROJECTS |OAR_DONE |OAR_DISCOVERY ",
    "OARBatch": r"OAR_BATCH_START |OAR_BATCH ",
    "OARExit": r"OAR_EXIT ",
    "FCL": r"FCL_COMPLETION |FCL_DONE ",
    "CNO": r"CNO_WAIT |CNO_DONE |CNO_EXIT |SUITE_MODULE1 module=CompassWait native=",
    "SkyPatcher": r"StartupForms |FORM1 |FORMEND1 ",
}


def extra_evidence(log):
    """Show separate installation and outcome messages without inferring actual use."""
    for name, pattern in EXTRA.items():
        lines = re.findall(r"\] ((?:" + pattern + r")[^\r\n]*)", log)
        yield name, " / ".join(lines) or "unreported"


# The older modules of the loader print "MISMATCHES 1". Those since 2.1.0 print "mismatches=1" or "anomalies=1".
LOADER_ERROR = re.compile(r"\b(?:MISMATCHES |pageErrors |iatTamper |mismatches=|anomalies=)[1-9]")


def loader_errors(log):
    """Every line of the whole session in which a module of the loader reports a difference."""
    return [line for line in log.splitlines() if LOADER_ERROR.search(line)]


def loader_decisions(log):
    """Use the startup snapshot. A later save may already have retired the cache."""
    rows = {}
    for name, metric in (("PluginFileMap", "reads"), ("BSStringPoolFast", "hits"),
                         ("DynamicCastCache", "hits")):
        lines = re.findall(rf"\[{name}\] SUMMARY at kDataLoaded: ([^\r\n]+)", log)
        if not lines:
            rows[name] = "unreported"
            continue
        require(len(lines) == 1, f"Duplicate startup summary for {name}")
        line = lines[0]
        counts = re.findall(rf"\b{metric} ~?(\d+)\b", line)
        checks = re.search(r"\bchecks (\d+), MISMATCHES (\d+)\b", line)
        pages = re.search(r"\bpageErrors (\d+), iatTamper (\d+)\b", line)
        if LOADER_ERROR.search(line):
            rows[name] = "error " + line
        elif not line.startswith("on,"):
            rows[name] = "inactive " + line
        elif not counts or not checks or (name == "PluginFileMap" and not pages):
            rows[name] = "incomplete"
        else:
            # The string pool reports case-sensitive and insensitive hits separately.
            used, checked = sum(map(int, counts)), int(checks[1])
            state = "active" if used and checked else "unverified" if used else "unused"
            rows[name] = f"{state} {metric}={used} checked={checked} different=0"
    return rows


def update_report(log, previous="", *, loader=None, previous_loader=None):
    yield from describe(log, previous)
    prior = dict(extra_evidence(previous))
    for name, value in extra_evidence(log):
        yield f"{name:12} {value}"
        if previous and prior[name] != value:
            yield f"{'previous':12} {prior[name]}"
    current, before = text_decisions(log), text_decisions(previous)
    for name in sorted(current.keys() | before.keys()):
        row = current.get(name)
        state = (" ".join(f"{k}={v}" for k, v in row.items()) if row else "unreported")
        old = f" was={before[name]['state']}" if name in before else ""
        yield f"{name:12} text {state}{old}"
    if loader is not None:
        prior = loader_decisions(previous_loader) if previous_loader is not None else {}
        for name, status in loader_decisions(loader).items():
            yield f"{name:16} {status}"
            if name in prior:
                yield f"{'previous':16} {prior[name]}"
        for line in loader_errors(loader):
            yield f"{'loader error':16} {line}"


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("log", type=Path)
    parser.add_argument("--previous", type=Path)
    parser.add_argument("--loader", type=Path, help="ActiveStartupSuite.Loader.log from the same run")
    parser.add_argument("--previous-loader", type=Path, help="Loader log from the previous run")
    args = parser.parse_args()
    if args.previous_loader and not (args.loader and args.previous):
        parser.error("--previous-loader requires --loader and --previous")
    print(*update_report(args.log.read_text(encoding="utf-8-sig"),
                         args.previous.read_text(encoding="utf-8-sig") if args.previous else "",
                         loader=args.loader.read_text(encoding="utf-8-sig") if args.loader else None,
                         previous_loader=args.previous_loader.read_text(encoding="utf-8-sig")
                         if args.previous_loader else None), sep="\n")
