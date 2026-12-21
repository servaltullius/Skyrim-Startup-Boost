"""Read per-feature decisions from ActiveStartupSuite.log. No MO2 access."""
import argparse
from pathlib import Path
import re

from .installed_guard import require

ROUTES = dict(PGLite="PathMatchSpecW", CRDW="FindFirstFileA", Modex="cell_stream", Wheeler="svg",
              PhotoMode="wic", MenuFonts="swf", OARNames="first_match", OARRefresh="sort")
ROW = re.compile(r"feature=(\w+) route=(\w+) image=([0-9a-f]{8}-[0-9a-f]{8}) "
                 r"state=(active|verified|native|mismatch|error) reason=(\w+) checked=(\d+) used=(\d+) different=(\d+)")


def decisions(log):
    rows = {}
    for line in log.splitlines():
        if "] SUITE_COMPAT " not in line:
            continue
        row = ROW.fullmatch(line.split("] SUITE_COMPAT ", 1)[1])
        require(row, "Malformed SUITE_COMPAT row")
        name, route, image, state, reason, *counts = row.groups()
        require(name not in rows and ROUTES.get(name) == route, "Unexpected or duplicate decision")
        checked, used, different = map(int, counts)
        expected = "mismatch" if different else "active" if used else "verified" if checked else "native"
        require(state in ("error", expected), "Inconsistent compatibility counters")
        rows[name] = dict(route=route, image=image, state=state, reason=reason,
                          checked=checked, used=used, different=different)
    return rows


def check_full(log, mode):
    """A local release measurement must actually exercise all eight routes."""
    rows = decisions(log)
    require(mode in ("audit", "on") and rows.keys() == ROUTES.keys(), "Incomplete compatibility evidence")
    target = ("verified", "audit") if mode == "audit" else ("active", "applied")
    for name, row in rows.items():
        require((row["state"], row["reason"]) == target and row["checked"] and
                not row["image"].endswith("-00000000"), f"Inactive or unverified feature {name}")
    return rows


def describe(log, previous=""):
    current, prior = decisions(log), decisions(previous)
    for name in ROUTES:
        row = current.get(name)
        before = prior.get(name, {}).get("state")
        transition = f" was={before}" if before and (not row or before != row["state"]) else ""
        if not row:
            yield f"{name:12} unreported{transition}"
            continue
        change = " image changed" if name in prior and prior[name]["image"] != row["image"] else ""
        yield (f"{name:12} {row['state']:9} {row['reason']} checked={row['checked']} "
               f"used={row['used']} different={row['different']} image={row['image']}{change}{transition}")


EXTRA = {
    "KID": r"KID_INDEX |KID_DONE ",
    "RDF": r"RDF_PROBE |RDF_RESULT |SUITE_MODULE1 module=RaceModelProbe native=",
    "OARProjects": r"OAR_PROJECTS |OAR_DONE |OAR_DISCOVERY ",
    "OARBatch": r"OAR_BATCH_START |OAR_BATCH ",
    "OARExit": r"OAR_EXIT ",
    "FCL": r"FCL_COMPLETION |FCL_DONE ",
    "CNO": r"CNO_WAIT |CNO_DONE |CNO_EXIT ",
    "SkyPatcher": r"StartupForms |FORM1 |FORMEND1 ",
}


def extra_evidence(log):
    """Show separate installation and outcome messages without inferring actual use."""
    for name, pattern in EXTRA.items():
        lines = re.findall(r"\] ((?:" + pattern + r")[^\r\n]*)", log)
        yield name, " / ".join(lines) or "unreported"


def update_report(log, previous=""):
    yield from describe(log, previous)
    prior = dict(extra_evidence(previous))
    for name, value in extra_evidence(log):
        yield f"{name:12} {value}"
        if previous and prior[name] != value:
            yield f"{'previous':12} {prior[name]}"


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("log", type=Path)
    parser.add_argument("--previous", type=Path)
    args = parser.parse_args()
    print(*update_report(args.log.read_text(encoding="utf-8-sig"),
                         args.previous.read_text(encoding="utf-8-sig") if args.previous else ""), sep="\n")
