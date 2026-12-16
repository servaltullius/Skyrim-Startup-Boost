"""Compare all native KID predicates and per-rule membership independent of rule position."""

import hashlib
import json
import re
from collections import Counter
from pathlib import Path

from startup.usvfsOptional2p.compare import require, log, distribution, KID, kid_input_order

ROW = re.compile(
    r"KID_RULE kind=(\d+) at=(\d+) initial=(\d+) tested=(\d+) final=(\d+) "
    r"passed=(\d+) selectedIds=(\d+) acceptedIds=(\d+) keyword=([^\r\n]*)"
)
MASK = (1 << 64) - 1


def recover_id(delta):
    # Invert the additive fingerprint only for a single changed member.
    x = delta & MASK
    x ^= x >> 31 ^ x >> 62
    x = x * pow(0x94D049BB133111EB, -1, 1 << 64) & MASK
    x ^= x >> 27 ^ x >> 54
    x = x * pow(0xBF58476D1CE4E5B9, -1, 1 << 64) & MASK
    x ^= x >> 30 ^ x >> 60
    require(0 < x <= 1 << 32, "Not a single FormID")
    return f"{x - 1:08X}"


def read(folder):
    data = log(folder, "ActiveStartupSuite")
    rows = [(int(m[1]), m[9], *map(int, m.groups()[1:8])) for m in ROW.finditer(data)]
    (summary,) = re.findall(r"KID_DONE (.*)", data)
    stats = {k: int(v) for k, v in re.findall(r"(\w+)=(\d+)", summary)}
    require(
        "KID_INDEX installed=true audit=true" in data
        and len(rows) == 18399
        and len({(r[0], r[2]) for r in rows}) == len(rows)
        and all(r[3] <= r[4] <= r[5] and r[6] <= r[4] for r in rows)
        and stats["total"] == 271716103
        and stats["items"] == 91436
        and sum(r[4] for r in rows) == stats["candidates"]
        and sum(r[6] for r in rows) == stats["accepted"]
        and not any(stats[k] for k in ("fallback", "missed", "disable")),
        "Incomplete audit",
    )
    keys = log(folder, KID)
    members = sorted((r[0], r[1], r[6], r[8]) for r in rows)
    fingerprint = hashlib.sha256(json.dumps(members).encode()).hexdigest()
    result = dict(
        **stats,
        initial=sum(r[3] for r in rows),
        final=sum(r[5] for r in rows),
        members=fingerprint,
        producer=[
            r[2] for r in rows if r[0] == 41 and r[1] == "OCF_WeapTypeQuarterstaff1H" and r[6] == 1
        ],
        consumers=[r[2:7] for r in rows if r[0] == 41 and r[1] == "OCF_WeapTypeQuarterstaff2H" and r[6]],
    )
    return result, Counter(r[:2] + r[3:] for r in rows), distribution(keys), kid_input_order(keys)


def compare(root=Path(".local"), extra=()):
    trials = {t: read(root / ("opt2p1" + t) / "B1") for t in ("B13", "B14", "B16", *extra)}
    a, b, c, *others = trials.values()
    require(a[2:] == b[2:] and a[0]["members"] == b[0]["members"], "Original output changed")
    more, less = sorted((a[1] - b[1]).elements()), sorted((b[1] - a[1]).elements())
    require(
        len(more) == len(less) == 2
        and all(
            x[:2] == y[:2] == (41, "OCF_WeapTypeQuarterstaff2H")
            and x[3] == y[3] + 1
            and x[2] == y[2]
            and x[4:6] == y[4:6]
            and x[7] == y[7]
            for x, y in zip(more, less)
        ),
        "Unexpected rule delta",
    )
    ids = {recover_id(x[6] - y[6]) for x, y in zip(more, less)}
    require(ids == {"1B0088CA"}, "Unexpected form")

    def accepted(results):
        return Counter(
            (k, name, passed, accepted_id)
            for (k, name, _, _, _, passed, _, accepted_id), n in results.items()
            for _ in range(n)
        )

    old, new = accepted(a[1]), accepted(c[1])
    require(
        a[3] == c[3]
        and all(r[1:4] == (2469, 2469, 2469) for r in c[0]["consumers"])
        and sorted(r[-1] for r in c[0]["consumers"]) == [4, 22],
        "Direct keyword preselection",
    )
    require(
        (old == new and a[2] == c[2])
        or (
            old - new == Counter({(26, "HighHeel", 499, 4636978465070045478): 1})
            and new - old == Counter({(26, "HighHeel", 503, 9316463557720083602): 1})
            and any(c[2] == distribution(log(root / f"suiteQueryRef{i}/B1", KID)) for i in (1, 2))
        ),
        "Keyword membership drift",
    )
    for row in others:
        r = row[0]
        original = a if r["accepted"] == 853169 else c
        require(
            row[2:] == original[2:] and accepted(row[1]) == accepted(original[1]),
            "Native outcome or input changed",
        )
        require(
            r["initial"] == c[0]["initial"]
            and r["candidates"] - r["accepted"] == c[0]["candidates"] - c[0]["accepted"]
            and r["consumers"]
            and sorted(x[1:] for x in r["consumers"]) == sorted(x[1:] for x in c[0]["consumers"]),
            "Candidate or rejected count drift",
        )
    return dict(
        form=ids.pop(),
        changed_output_rules=(old - new).total(),
        runs={k: v[0] for k, v in trials.items()},
        matches_before_same_distribution={
            k: [
                ref
                for ref in ("B13", "B14")
                if trials[ref][2:] == v[2:] and trials[ref][0]["members"] == v[0]["members"]
            ]
            for k, v in trials.items()
            if k not in ("B13", "B14")
        },
    )


if __name__ == "__main__":
    import sys

    print(json.dumps(compare(extra=sys.argv[1:]), indent=2))
