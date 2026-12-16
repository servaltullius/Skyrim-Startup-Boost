"""Rebuild the private G2 handover from local, unpublished run evidence."""

import json
import re
from pathlib import Path
from statistics import mean

from startup.suite.check_settings import GROUPS, compare_values, roundtrip, external, actor_nodes
from startup.suite.compare_nexus import verify_ordered_index
from startup.usvfsOptional2p.compare import (
    KID,
    OAR,
    distribution,
    kid_input_order,
    kid_precedence,
    load,
    log,
    require,
    restored,
    verify_indoor,
)
from .pair import verify
from .review_scene import guard, low_load

ROOT = Path(".local")


def ordered(p):
    text = log(p, KID)
    counts = distribution(text)
    refs = [log(ROOT / f"suiteQueryRef{i}/B1", KID) for i in (1, 2)]
    require(
        counts.total() == 5786 and all(kid_input_order(text) == kid_input_order(r) for r in refs),
        "KID input",
    )
    (ref,) = [i for i, r in enumerate(refs, 1) if distribution(r) == counts]
    (high,) = [n for key, n, total in counts if key.startswith("HighHeel [") and total == 24607]
    kid_precedence(text, high)
    (line,) = re.findall(r"KID_DONE (.*)", log(p, "ActiveStartupSuite"))
    index = {k: int(v) for k, v in re.findall(r"(\w+)=(\d+)", line)}
    verify_ordered_index(index, high)
    return dict(reference=ref, high=high, **index)


def collect():
    runs = {}
    for i in [*range(26, 33), 34]:
        d = ROOT / f"opt2p1B{i}"
        p = d / "B1"
        restored(d)
        require(
            load(d / "saves-restored.json")["files"] == load(d / "saves-before.json")["files"],
            "Save drift",
        )
        timing = load(p / "timing.json")
        row = dict(
            head=(d / "head.txt").read_text("utf-8-sig").strip(),
            menu=timing["mo_to_ready_sec"],
            mo=timing["mo_to_game_sec"],
            cpu=[load(p / f"bgload-{k}.json")["background_cores"] for k in ("launch", "ready")],
            registry=guard(log(p, "ActiveStartupSuite"), True),
            kid=ordered(p),
        )
        row["low_load"] = low_load(load(p / "bgload-launch.json"), load(p / "bgload-ready.json"))
        require(row["low_load"] == (i != 34), "Historical CPU classification changed")
        if i != 34:
            world = load(p / "world.json")
            verify_indoor(world)
            row["load"] = world["load_s"]
        else:
            require(load(p / "shutdown.json")["failed"], "B34 unexpectedly passed")
            (row["oar"],) = re.findall(r"OARA1 (.+)", log(p, OAR))
        runs[f"B{i}"] = row
    a, b = [ROOT / f"opt2p1B{i}/B1" for i in (31, 32)]
    verify(a.parent, "SPS_Settings_B31")
    require(
        load(b / "world.json")["save"] == "SPS_Settings_B31"
        and load(b.parent / "restart-input.json") == load(a / "shutdown.json")["saves_archived"],
        "Restart input",
    )
    case = {}
    for k in sorted(GROUPS):
        l, r = [load(p / "initial-settings.json")[k]["returned"] or [] for p in (a, b)]
        require(sorted(x.lower() for x in l) == sorted(x.lower() for x in r), "Unmatched key")
        case[k] = len(set(l) - set(r))
    raw = compare_values(load(a / "initial-checks.json"), load(b / "initial-checks.json"))
    actors = {
        tag: actor_nodes((ROOT / f"opt2p1{tag}/B1/SPS_Settings_{tag}.skse").read_bytes())
        for tag in ("A7", "A8", "A9", "B31")
    }
    times = [runs[f"B{i}"]["menu"] for i in range(27, 32)]
    return dict(
        runs=runs,
        mean=round(mean(times), 4),
        under=sum(x < 60 for x in times),
        same_process=roundtrip(a),
        restart_raw=raw,
        case_only=case,
        actors=actors,
        external=[external(p.parent) for p in (a, b)],
    )


if __name__ == "__main__":
    print(json.dumps(collect(), indent=2))
