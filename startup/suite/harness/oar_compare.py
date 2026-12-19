"""Run one checked profile, then prepare (never launch) the next comparison.

python -B -u -m startup.suite.harness.oar_compare T046 T046 prepare BUILD SHA256
After inspecting each prepared profile with houseCARL, replace prepare with run
and advance the second ID. Use installed TAG recover for an unused preparation.
--audit T048 starts a new name comparison against an existing stock audit.
"""
from argparse import ArgumentParser
from pathlib import Path
import re
import shutil

from .installed import PAIR, RUNS, Trial, sha
from .installed_guard import read, require
from .oar_length import check_outcome
from .oar_pairs import projects


def sequence(first, audit=None):
    require(re.fullmatch("T[0-9]{3}", first) and 1 <= int(first[1:]) <= 994, "Invalid comparison ID")
    if audit is None:
        audit = f"T{int(first[1:]) + 1:03}"
    require(re.fullmatch("T[0-9]{3}", audit) and first < audit <= "T995", "Invalid name audit ID")
    ids = [first, *(f"T{i:03}" for i in range(int(audit[1:]), int(audit[1:]) + 5))]
    return dict(zip(ids, [
        ("rdf-full-audit", None, None, None),
        ("rdf-full", first, "audit", None),
        *(("rdf-full", first, mode, ids[1]) for mode in ("on", "off", "off", "on"))
    ]))


def check_plan(d, settings, dll):
    plan = read(d / "plan.json")
    reference = d / "rdf-reference.json"
    actual = (plan["mode"], read(reference)["reference"] if reference.is_file() else None,
              plan["name_scan"], plan["name_reference"])
    require(actual == settings and plan["archive_scan"] is None and plan["suite"][PAIR[0]] == dll,
            "Wrong comparison settings or build")


def result(d, stock):
    require((d / "released.json").is_file() and (d / "diagnostic.json").is_file()
            and read(d / "checked.json")["menu_only"] and not read(d / "crashes.json")
            and read(d / "exit.json") == {"pid": read(d / "session.json")["gameProcessId"], "code": 0},
            "Incomplete or invalid run")
    outcome = check_outcome(d, stock)
    if d != stock:
        require(read(d / "name-outcome.json") == outcome, "Changed name outcome")
    log = (d / "logs/OpenAnimationReplacer.log").read_text(encoding="utf-8-sig", errors="replace")
    metrics = read(d / "metrics.json")
    timer = projects(log, metrics["oar"]["total_ms"])
    return dict(**timer, launch_cpu=read(d / "starting.json")["cpu"], menu_cpu=metrics["cpu"])


def step(first, tag, action, candidate, dll, audit=None):
    plan = sequence(first, audit)
    require(tag in plan and action in ("prepare", "run") and re.fullmatch("[a-f0-9]{64}", dll)
            and sha(candidate / PAIR[0]) == dll, "Check trial ID and build")
    index = list(plan).index(tag)
    for prior in list(plan)[:index]:
        check_plan(RUNS / prior, plan[prior], dll)
        result(RUNS / prior, RUNS / first)
    require(shutil.disk_usage(RUNS).free >= (len(plan) - index) * 8 * 1024**3, "Check QA space")
    current = Trial(tag)
    if action == "prepare":
        mode, reference, scan, audit = plan[tag]
        current.prepare(mode, candidate, reference, scan, audit)
        return
    check_plan(current.d, plan[tag], dll)
    following = Trial(list(plan)[index + 1]) if index + 1 < len(plan) else None
    current.run(menu_only=True, diagnostic=True)
    row = result(current.d, RUNS / first)
    print("PROJECT", tag, row, flush=True)
    if index == 3:
        on = result(RUNS / list(plan)[2], RUNS / first)
        if (all(0 <= r[k] <= 2 for r in (row, on) for k in ("launch_cpu", "menu_cpu"))
                and row["project_ms"] - on["project_ms"] < 1000):
            print("STOP first low-load pair below 1000ms", flush=True)
            return
    if following:
        mode, reference, scan, audit = plan[following.tag]
        following.prepare(mode, candidate, reference, scan, audit)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("first")
    parser.add_argument("tag")
    parser.add_argument("action", choices=("prepare", "run"))
    parser.add_argument("candidate", type=Path)
    parser.add_argument("sha256", type=str.lower)
    parser.add_argument("--audit", help="Independent name audit ID after the stock run")
    args = parser.parse_args()
    step(args.first, args.tag, args.action, args.candidate, args.sha256, args.audit)
