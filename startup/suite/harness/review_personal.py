"""Check every personal run in order, including the cold start."""

import json
import re
import sys
from pathlib import Path

from startup.mo2native.compare_hybrid import log, load, parse_log, pglite, proof, require
from .review_scene import replay


def review(folder, tags):
    prior = None
    reference = Path(".local/opt2p1C14")
    stock = parse_log(log(reference / "B1", "Modex"))
    heads, pids = set(), set()
    results = []
    for tag in tags:
        d = Path(".local/opt2p1" + tag)
        p = d / "B1"
        heads.add((d / "head.txt").read_text("utf-8-sig").strip())
        pid = load(p / "session.json")["game_pid"]
        require(len(heads) == 1 and pid not in pids, "Check trial provenance")
        pids.add(pid)
        result = replay(tag, folder)
        (tid,) = re.findall(
            r"\[(\d+)\] \[I\] SUITE_DATA1 pid=" + str(pid) + r"\b", log(p, "ActiveStartupSuite")
        )
        mx = log(p, "Modex")
        require("Cached 9809 cells from 1926 mods. Raw records 134529" in mx, "Modex output")
        result["modex"] = proof(mx, pid, prior)
        prior = parse_log(mx)
        require(all(prior[k] == stock[k] for k in ("sequence", "map")), "Modex result changed")
        result["pglite"] = pglite(p, pid, original_path=reference / "backup/PGLite.log", thread=int(tid))
        if "OpenAnimationReplacer.dll" in result["payload"]:
            from startup.mo2native.compare_hybrid import animations, OAR

            result["oar"] = animations(log(p, OAR), log(Path(".local/opt2p1C11/B1"), OAR))
        before, closed, restored = [
            load(d / f"saves-{stage}.json") for stage in ("before", "closed", "restored")
        ]
        require(
            before["files"] == restored["files"] and len(before["files"]) == 355, "Original save drift"
        )
        result["added"] = len(closed["added"])
        result["cpu"] = [
            load(p / f"bgload-{phase}.json")["background_cores"] for phase in ("launch", "ready")
        ]
        results.append(result)
    return results


def restart(saved, restarted):
    from datetime import datetime
    from startup.suite.check_settings import (
        actor_nodes,
        compare_values,
        cosave_delta,
        external,
        roundtrip,
    )
    from startup.usvfsOptional2p.compare import archive
    from .pair import verify

    a, b = (Path(".local/opt2p1" + tag) / "B1" for tag in (saved, restarted))
    slot = "SPS_Settings_" + saved
    verify(a.parent, slot)
    from startup.suite.check_settings import GROUPS

    samples = [
        load(path)
        for path in (a / "initial-checks.json", a / "reloaded-checks.json", b / "initial-checks.json")
    ]
    expanded = [{k: r[k]["expanded"] for k in GROUPS} for r in samples]
    require(expanded[0] == expanded[1] == expanded[2], "Expanded StorageUtil sample drift")
    aliases = [sum(r[k]["case_aliases"] for k in GROUPS) for r in samples]
    live = roundtrip(a)
    fresh = compare_values(load(a / "initial-checks.json"), load(b / "initial-checks.json"))
    for check in [live, fresh]:
        require(not check["changed_keys"] and not check["changed_values"], "Setting drift")
    require(
        load(a / "resave.json")["fingerprints"]
        == load(b / "world.json")["fingerprints"]
        == load(a / "world.json")["fingerprints"],
        "World changed across restart",
    )
    require(
        load(b / "world.json")["save"] == slot
        and load(b.parent / "restart-input.json") == load(a / "shutdown.json")["saves_archived"],
        "Restart pair mismatch",
    )
    raw, _ = archive(b, datetime.fromisoformat(load(b / "session.json")["game"]).timestamp(), ["skse64"])
    require(
        ("save name is " + slot).encode() in raw and (slot + ".skse").encode() in raw,
        "Restart load not recorded",
    )
    co = (a / (slot + ".skse")).read_bytes()
    controls = {}
    for tag in ("A7", "A8", "A9"):
        original = Path(f".local/opt2p1{tag}/B1/SPS_Settings_{tag}.skse").read_bytes()
        controls[tag] = dict(delta=cosave_delta(original, co), actors=actor_nodes(original))
    return dict(
        live=live,
        fresh=fresh,
        aliases=aliases,
        expanded=sum(map(len, expanded[0].values())),
        controls=controls,
        actors=actor_nodes(co),
        external=[external(x.parent) for x in (a, b)],
    )


if __name__ == "__main__":
    print(json.dumps(review(Path(sys.argv[1]), sys.argv[2:]), indent=2))
