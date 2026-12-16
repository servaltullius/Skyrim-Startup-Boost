from pathlib import Path
import json
import hashlib
import re
from startup.suite.check_settings import GROUPS, MCM, cosave
from startup.usvfsOptional2p.compare import verify_indoor, load, require
from collections import Counter


def path(i):
    return Path(f".local/opt2p1B{i}")


def bank(raw):
    chunks = {}

    def add(uid, code, version, body):
        if uid == 0x424510A2:
            tag = code.to_bytes(4, "big").decode("ascii")
            require(tag not in chunks, "duplicate chunk")
            chunks[tag] = body

    cosave(raw, add)
    return chunks


def read_pair(i):
    slot = f"SPS_Settings_B{i}.skse"
    p = path(i) / ("B1" if i == 45 else "held/profile/saves")
    return bank((p / slot).read_bytes())


def slots(chunks):
    values = {}
    for kind in ("INTV", "STRV"):
        entries = re.findall(
            rb"(?:^| )(slarousedcreatures\.armorslots\.\w+) ([^ ]+)(?= |$)", chunks[kind]
        )
        require(len(entries) == (77 if kind == "INTV" else 32), "Wrong slot count")
        for name, value in entries:
            key = name.decode()
            require(key not in values, "Duplicate slot")
            v = int(value) if kind == "INTV" else value.decode()
            values[key] = hashlib.sha256(json.dumps(v).encode()).hexdigest()
    return values


def settings():
    a, b = map(read_pair, [45, 47])
    checks = load(path(45) / "B1/initial-checks.json")
    names = load(path(45) / "B1/initial-settings.json")
    baseline = slots(a)
    require(slots(b) == baseline, "Saved slot table mismatch")
    for group in ("globalInt", "globalString"):
        for n in names[group]["returned"]:
            if n.lower() in baseline:
                require(
                    checks[group]["expanded"][hashlib.sha256(json.dumps(n).encode()).hexdigest()]
                    == baseline[n.lower()],
                    "Slot value changed",
                )
    out = {}
    for i, label in [
        (45, "initial"),
        (45, "reloaded"),
        (46, "initial"),
        (47, "initial"),
        (47, "reloaded"),
        (48, "initial"),
        (54, "initial"),
        (54, "settled"),
        (55, "initial"),
        (55, "settled"),
    ]:
        d = path(i) / "B1"
        current = load(d / f"{label}-checks.json")
        require(
            all(current[k] == checks[k] == v and type(current[k]) is type(v) for k, v in MCM.items()),
            "MCM drift",
        )
        totals = dict(
            keys=0, expanded=0, case=0, lookup_missing=0, alias_mismatch=0, changed_available=0
        )
        missing = []
        for group in sorted(GROUPS):
            base = checks[group]
            row = current[group]
            require(
                row["keys"] == base["keys"]
                and row["count"] == base["count"]
                and row["expanded"].keys() == base["expanded"].keys(),
                "key drift",
            )
            totals["keys"] += row["count"]
            totals["case"] += row["case_aliases"]
            totals["expanded"] += len(row["expanded"])
            totals["lookup_missing"] += len(row["missing"])
            totals["alias_mismatch"] += len(row["alias_mismatch"])
            for k, val in row["expanded"].items():
                if base["expanded"][k] != val and val != hashlib.sha256(b"null").hexdigest():
                    totals["changed_available"] += 1
            for miss in row["missing"]:
                require(group in ("globalInt", "globalString"), "Unexpected missing group")
                (original,) = [
                    n
                    for n in names[group]["returned"]
                    if miss["name"]
                    in (
                        hashlib.sha256(n.encode()).hexdigest(),
                        hashlib.sha256(n.lower().encode()).hexdigest(),
                    )
                ]
                expected = base["expanded"][hashlib.sha256(json.dumps(original).encode()).hexdigest()]
                for c in a, b:
                    require(
                        original.lower() in slots(c) and slots(c)[original.lower()] == expected,
                        "Saved slot drift",
                    )
                missing.append(original)
        totals["disk_verified"] = len(set(missing))
        out[f"B{i}-{label}"] = totals
    return dict(
        checks=out,
        slot_values=len(baseline),
        chunk_equal={key: len(body) for key, body in a.items() if b.get(key) == body},
        different=[k for k in a.keys() | b.keys() if a.get(k) != b.get(k)],
    )


def play(p):
    rows = [json.loads(line) for line in (p / "B1/play.jsonl").read_text().splitlines()]

    def events(a):
        return [r for r in rows if r["action"] == a]

    worlds = events("world")
    counts = dict(Counter(r["action"] for r in rows))
    probes = [
        dict(
            phase=r["phase"],
            order=r["order"],
            keys=r["keys"],
            enumerated=r["enumerated"],
            misses=len(r["failures"]),
            retry_equal=sum(x["retry"] for x in r["failures"]),
            lower_misses=sum(x["lower"] for x in r["failures"]),
        )
        for r in events("lookup")
    ]
    for r in events("save"):
        for ext in ["ess", "skse"]:
            q = p / "held/profile/saves" / (r["slot"] + "." + ext)
            require(q.stat().st_size == r["sizes"][ext + "_bytes"] > 0, "Missing trial save")
            if ext == "skse":
                require(slots(bank(q.read_bytes())) == slots(read_pair(47)), "Play slot drift")
    return dict(
        seconds=round(rows[-1]["time"] - rows[0]["time"], 1),
        counts=counts,
        cells=sorted(set(r["cell"] for r in worlds)),
        combat_samples=sum(r["combat"] for r in worlds),
        dead=any(r["observed"] for r in events("death")),
        verified_travel=sum(
            r["called"] and r["before"] != r["after"] and r["distance"] > 0 for r in events("travel")
        ),
        journal_cycles=sum(r["opened"] and r["closed"] for r in events("journal")),
        displacement_samples=sum(r["distance"] > 0 for r in events("move")),
        vm_overstress=sum(bool(r["overstressed"]) for r in worlds),
        max_frozen=max(r["frozen"] for r in worlds),
        probes=probes,
    )


def trial(i):
    p = path(i)

    def read(label):
        return load(p / (label + ".json"))

    w = read("B1/world")
    verify_indoor(w)
    require(w["journal_open"] and w["journal_close"] and not w["messages"], "Failed load")
    deploy = read("B1/deployment")
    winners = read("B1/winners")
    require(deploy["stock_usvfs"] and deploy["stock_rootbuilder"], "Unexpected root")
    on = i in (47, 48, 50, 53, 55, 56)
    require(deploy["payload"] == (PAYLOAD if on else {}), "Deployment mismatch")
    if on:
        name = "ActiveStartupSuite.dll"
        require(
            winners[name]["sha256"] == PAYLOAD[name]
            and f"ActiveStartupSuite QA B{i}\\" in winners[name]["path"],
            "Wrong provider",
        )
    else:
        require(not winners, "Unexpected DLL")
    after = read("session-after")
    s = read("saves-restored")
    require(
        not after["locked"]
        and not after["running"]
        and len(s["files"]) == 355
        and not s["added"]
        and read("saves-before")["files"] == s["files"],
        "Restore mismatch",
    )
    if i >= 47:
        clone = read("clone")
        require(
            clone["profile"] == f"SPS Suite QA B{i}"
            and clone["mod"] == f"ActiveStartupSuite QA B{i}"
            and (p / "held/profile").is_dir(),
            "Temporary profile not archived",
        )
        require(read("global-before") == read("global-after"), "Profile changed")
    snap = read("restored")
    require(
        not snap["added"]
        and (
            not snap["changed"]
            or i == 50
            and set(snap["changed"]) == set(read("recovery-exception")["missing_tullius"])
        ),
        "Unexpected change",
    )
    incident = (p / "recovery-exception.json").exists() or (p / "recovery.json").exists()
    require(incident == (i in (50, 51)), "Unexpected incident record")
    lost = 0
    if i == 50:
        exception = read("recovery-exception")
        require(
            exception["user_accepted_diagnostic_rotation"] and exception["crashed"], "Missing exception"
        )
        lost = len(exception["missing_tullius"]) + int(bool(exception["missing_skse"]))
    elif incident:
        require(read("recovery")["exit"] == "unexpected", "Unexpected incident type")
    if incident:
        ini = read("recovery-exception")["mo_ini"] if i == 50 else read("recovery")["ini"]
        require(
            ini["only_counter"]
            and ini["delta"] == 0
            and read("invariants-before") == read("invariants-after"),
            "Incident configuration drift",
        )
        removed = read("B1/restore")["deployment"]
        if on:
            require(
                len(removed) == 2
                and all(x["in_recycle_bin"] for x in removed)
                and {x["sha256"] for x in removed} == set(PAYLOAD.values())
                and (p / "held/installed-mod").is_dir(),
                "Missing removal evidence",
            )
        else:
            archive = p / "held/removed-mod/SKSE/Plugins"
            require(
                not removed
                and all(
                    hashlib.sha256((archive / n).read_bytes()).hexdigest().upper() == sha
                    for n, sha in PAYLOAD.items()
                ),
                "Missing removed package",
            )
    if not incident:
        f = read("final")
        require(
            not f["aborted"]
            and f["deployment_absent"]
            and f["snapshot_unchanged"]
            and not f["new_crashes"]
            and not f["save_drift"]
            and f["ini"]["only_counter"],
            "Trial incomplete",
        )
    data = dict(
        commit=(p / "head.txt").read_text().strip(),
        installed=on,
        menu=read("B1/timing")["mo_to_ready_sec"],
        load=w["load_s"],
        fingerprints=len(w["fingerprints"]),
        original_files=len(s["files"]),
        ctd=incident,
        missing_diagnostics=lost,
    )
    if i in (54, 55):
        require(
            read("restart-pair") == load(path(48) / "restart-pair.json")
            and w["save"] == "SPS_Settings_B47",
            "Wrong resave",
        )
        counts = p / "B1/slot-counts.jsonl"
        data["live_slot_counts"] = (
            [json.loads(line)["count"] for line in counts.read_text().splitlines()]
            if counts.exists()
            else []
        )
    if i >= 51:
        index = read("diagnostic-backup")
        data.update(backed_up=len(index), recovered=len(read("diagnostics-restored")))
    if (p / "B1/play.jsonl").exists():
        data["play"] = play(p)
    return data


PAYLOAD = {
    "ActiveStartupSuite.dll": "5A714A4E33A947BFACB4FA367BF071CA6C632FACF40E8471DEAFB960C565EA2A",
    "ActiveStartupSuite.ini": "33D143D7422203973E3948CAD8BD0569EF831AB8B543BC8F5DD0CDBD38D5A493",
}
if __name__ == "__main__":
    print(
        json.dumps(
            dict(
                payload=PAYLOAD,
                settings=settings(),
                runs={f"B{i}": trial(i) for i in [45, 46, 47, 48, 50, 51, 52, 53, 54, 55, 56]},
            ),
            indent=2,
        )
    )
