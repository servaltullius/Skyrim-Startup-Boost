"""Evidence checks for the isolated OAR string length comparison."""
import re
from .installed_guard import fingerprint, read, require

MODES = ("length-off", "length-audit", "length-on")


def options(mode):
    require(mode in MODES, "Unknown length trial")
    enabled = int(mode != "length-off")
    audit = int(mode == "length-audit")
    return f"\r\n[OarStringLength]\r\nEnabled={enabled}\r\nAudit={audit}\r\n".encode("ascii")


def outcome(log, metrics):
    # Compare content, not the interleaving of OAR's parser threads.
    messages = sorted(m[1] for line in log.splitlines()
                      if (m := re.match(r"^\[[^\]]+\] \[\s*\d+\s*\] (\[[WEC]\] .*)$", line)))
    projects = re.findall(r"Filtered out (\d+) duplicate animations in project (\w+)", log)
    require(metrics["hashes"] > 0 and len(metrics["total_ms"]) >= 3 and
            len(projects) == 2 and {p for _, p in projects} == {"DefaultMale", "DefaultFemale"},
            "Incomplete OAR projects")
    return dict(hashes=metrics["hashes"], projects={p: int(n) for n, p in projects},
                messages=len(messages), digest=fingerprint(messages))


def check_outcome(trial, baseline):
    def collect(path):
        log = (path / "logs/OpenAnimationReplacer.log").read_text(encoding="utf-8-sig", errors="replace")
        return outcome(log, read(path / "metrics.json")["oar"])
    current = collect(trial)
    require(current == collect(baseline), "OAR hashes, duplicates or diagnostics changed")
    return current


def evidence(mode, suite, rows):
    require(mode in MODES, "Unknown length trial")
    listeners = [[i for i, row in enumerate(rows) if row["plugin"].lower() == name]
                 for name in ("activestartupsuite.dll", "openanimationreplacer.dll")]
    require(all(len(hits) == 1 for hits in listeners), "Missing or repeated OAR delivery")
    first, last = (hits[0] for hits in listeners)
    native = rows[last]
    require(first < last and rows[first]["utc_ns"] < native["utc_ns"] and not native["same_read"]
            and 0 < native["min_ms"] <= native["observed_ms"] <= native["max_ms"],
            "OAR delivery timing or order")
    enabled = mode != "length-off"
    require(re.findall(r"SUITE_INIT1 disabled=0 pid=\d+ modules=(\d+)\b", suite) ==
            [str(19 + enabled)] and not re.search(r"\] OAR_(?!LENGTH)", suite)
            and "module=OarStringLength" not in suite, "OAR module selection")
    marks = re.findall(r"\bOAR_LENGTH[^\r\n]*", suite)
    if not enabled:
        require(not marks, "OAR length trial was not disabled")
        return {"enabled": False}
    audit = mode == "length-audit"
    require(len(marks) == 2, "OAR length markers")
    install = re.fullmatch(r"OAR_LENGTH installed=1 audit=(true|false) import=(api-set|ucrtbase) avx2=(true|false)", marks[0])
    finish = re.fullmatch(r"OAR_LENGTH_RESULT seen=true checked=(\d+) different=0 pending=0 restored=true", marks[1])
    require(install and finish and (install[1] == "true") == audit and (int(finish[1]) > 0) == audit
            and suite.find(marks[0]) < suite.find("SUITE_DATA1 ") < suite.find(marks[1]) < suite.find("SUITE_MENU1 "),
            "OAR length comparison or restoration failed")
    return dict(enabled=True, audit=audit, checked=int(finish[1]), avx2=install[3] == "true",
                source=install[2])


def check_audit(prior, dll, layout, pair, crt):
    plan = read(prior / "plan.json")
    require(read(prior / "length-runtime.json")["sha256"] == crt, "Runtime changed since length audit")
    require(plan["mode"] == "length-audit" and plan["suite"]["ActiveStartupSuite.dll"] == dll
            and plan["pair"] == pair and read(prior / "layout.json") == layout
            and read(prior / "winner.json") == plan["suite"] and read(prior / "checked.json")["menu_only"]
            and (prior / "diagnostic.json").is_file() and (prior / "released.json").is_file()
            and (prior / "saves-restored.json").is_file() and not read(prior / "crashes.json")
            and read(prior / "exit.json") == {"pid": read(prior / "session.json")["gameProcessId"], "code": 0},
            "Unverified length audit or inputs changed")
    suite = (prior / "logs/ActiveStartupSuite.log").read_text(encoding="utf-8-sig")
    result = evidence(plan["mode"], suite, read(prior / "dispatch.json"))
    require(read(prior / "length-result.json") == result, "Length audit mismatch")
