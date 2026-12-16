"""Verify the Save120 test profile without exporting key names or saved values."""

import json
from startup.usvfsOptional2p.compare import load, require

MCM = {
    "BerserkerFrenzy/iX:HUD": 640,
    "BerserkerFrenzy/iMode:HUD": 1,
    "CalamityAffixes/iUiLanguage:General": 1,
    "CalamityAffixes/bEnabled:General": False,
}
GROUPS = {a + b for a in ("player", "global") for b in ("Int", "String", "Float")}


def compare_values(before, after):
    require(set(before) == set(after) == set(MCM) | GROUPS, "Setting coverage drift")
    for k, v in MCM.items():
        require(
            type(before[k]) is type(after[k]) is type(v) and before[k] == after[k] == v,
            "Live MCM setting drift",
        )
    changed_keys = []
    changed_values = {}
    for group in sorted(GROUPS):
        a, b = before[group], after[group]
        for g in (a, b):
            require(not g.get("missing") and not g.get("alias_mismatch"), "StorageUtil lookup or case mismatch")
            require(
                len(g["values"]) == min(12, g["count"]) and len(g["keys"]) == 64,
                "Incomplete StorageUtil sample",
            )
        if (a["keys"], a["count"]) != (b["keys"], b["count"]):
            changed_keys.append(group)
        changed = sum(
            a["values"].get(k) != b["values"].get(k) for k in set(a["values"]) | set(b["values"])
        )
        if changed:
            changed_values[group] = changed
    total = sum(before[g]["count"] for g in GROUPS)
    require(total > 0, "No live keys")
    return dict(
        mcm=len(MCM),
        key_count=total,
        sampled=sum(len(before[g]["values"]) for g in GROUPS),
        changed_keys=changed_keys,
        changed_values=changed_values,
    )


def roundtrip(p):
    from datetime import datetime
    from startup.usvfsOptional2p.compare import archive

    raw, _ = archive(p, datetime.fromisoformat(load(p / "session.json")["game"]).timestamp(), ["skse64"])
    name = "SPS_Settings_" + p.parent.name.removeprefix("opt2p1")
    require(
        raw.count(("save name is " + name).encode()) == 2 and raw.count((name + ".skse").encode()) == 2,
        "Missing save/reload markers",
    )
    a = load(p / "initial-checks.json")
    b = load(p / "reloaded-checks.json")
    report = compare_values(a, b)
    saved = load(p / "resave.json")
    before = load(p / "world.json")["fingerprints"]
    after = saved["fingerprints"]
    require(
        set(before) == set(after)
        and before["mcm"] == after["mcm"]
        and before["skyui"] == after["skyui"],
        "Menu scripts changed",
    )
    require(
        "Loading Menu" not in saved["menus"]
        and "HUD Menu" in saved["menus"]
        and "MessageBoxMenu" not in saved["menus"],
        "Reload incomplete",
    )
    import hashlib

    names = {name + suffix for suffix in (".ess", ".skse")}
    copies = load(p / "shutdown.json")["saves_archived"]
    recycled = load(p / "restore.json")["saves"]
    require(
        set(copies) == names
        and len(recycled) == 2
        and all(r["in_recycle_bin"] for r in recycled)
        and {r["sha256"] for r in recycled}
        == {hashlib.sha256((p / x).read_bytes()).hexdigest().upper() for x in names},
        "Temporary save recovery incomplete",
    )
    report.update(
        reload_s=round(saved["reload"], 3),
        sizes=saved["sizes"],
        changed_world=sorted(k for k in before if before[k] != after[k]),
    )
    return report


def cosave(raw, inspect_chunk=None):
    """Read complete SKSE plugin/chunk framing. Preserve duplicate records."""
    import struct
    import hashlib

    require(raw[:4] == b"SKSE", "Wrong co-save")
    fmt, skse, runtime, n = struct.unpack_from("<4I", raw, 4)
    pos = 20
    providers = {}
    for _ in range(n):
        uid, count, size = struct.unpack_from("<3I", raw, pos)
        pos += 12
        end = pos + size
        require(end <= len(raw) and uid not in providers, "Invalid provider record")
        records = []
        for _ in range(count):
            code, version, length = struct.unpack_from("<3I", raw, pos)
            pos += 12
            require(pos + length <= end, "Chunk overrun")
            records.append((code, version, length, hashlib.sha256(raw[pos : pos + length]).digest()))
            if inspect_chunk is not None:
                inspect_chunk(uid, code, version, raw[pos : pos + length])
            pos += length
        require(pos == end, "Provider length mismatch")
        providers[uid] = records
    require(pos == len(raw) and n > 0, "Incomplete co-save")
    return (fmt, skse, runtime), providers


def cosave_delta(before, after):
    from collections import Counter

    left, a = cosave(before)
    right, b = cosave(after)
    require(left == right and a.keys() == b.keys(), "Runtime or provider drift")

    def label(i):
        text = i.to_bytes(4, "big")
        return text.decode("ascii") if all(32 <= x < 127 for x in text) else f"{i:08X}"

    def counts(rows):
        return Counter((code, version) for code, version, _, _ in rows)

    return dict(
        providers=len(a),
        same_bytes=sum(a[k] == b[k] for k in a),
        same_unordered=sum(Counter(a[k]) == Counter(b[k]) for k in a),
        chunks_before=sum(map(len, a.values())),
        chunks_after=sum(map(len, b.values())),
        schema_delta={label(k): [len(a[k]), len(b[k])] for k in a if counts(a[k]) != counts(b[k])},
        changed=[label(k) for k in sorted(a) if a[k] != b[k]],
    )


def external(folder):
    import hashlib
    import gzip

    with gzip.open(folder / "before.gz", "rt", encoding="utf8") as f:
        baseline = json.load(f)
    modified = load(folder / "natural.json")["changed"]
    keys = [
        k
        for k in baseline
        if k.lower().endswith((".yml", ".yaml", ".ini", ".json", ".toml", ".xml", ".cfg"))
        and k.startswith(("mods/", "overwrite/"))
        and len(baseline[k]) == 3
    ]
    touched = [k for k in keys if k in modified]
    changed = []
    for k in touched:
        name = hashlib.sha256(k.encode()).hexdigest()
        old = folder / "backup/extra" / name
        new = folder / "held" / name
        require(
            hashlib.sha256(old.read_bytes()).hexdigest().lower() == baseline[k][2].lower(),
            "Missing backup",
        )
        if new.exists():
            changed.append(k)
    return dict(
        protected=len(keys),
        touched=len(touched),
        content_changed=len(changed),
        yaml_touched=sum(k.endswith(".yaml") for k in touched),
        yaml_changed=sum(k.endswith(".yaml") for k in changed),
    )


def actor_nodes(raw):
    # Only the observed SKEE v3 records. Never include unrelated string table entries.
    import struct
    from collections import Counter

    table = []
    actor = None
    node = None
    owner = None
    remaining = 0
    result = Counter()

    def visit(uid, code, version, body):
        nonlocal actor, node, owner, remaining
        if uid != int.from_bytes(b"SKEE", "big"):
            return
        tag = code.to_bytes(4, "big")
        require(not remaining or tag == b"OVRV", "Truncated transform list")
        if tag not in (b"STTB", b"ACTM", b"NOTM", b"NOEN", b"OVST", b"OVRV"):
            actor = node = owner = None
            return
        if version != 3:
            raise ValueError("Unknown transform layout")
        if tag == b"STTB":
            pos = 4
            for _ in range(struct.unpack_from("<I", body)[0]):
                length = struct.unpack_from("<H", body, pos)[0]
                pos += 2
                table.append(body[pos : pos + length])
                pos += length
            require(pos == len(body), "String table framing")
        elif tag == b"ACTM":
            actor = struct.unpack_from("<Q", body)[0]
            node = owner = None
        elif tag == b"NOTM":
            node = struct.unpack_from("<I", body)[0]
            owner = None
        elif tag == b"NOEN" and actor is not None and node is not None:
            owner = table[struct.unpack("<I", body)[0]]
        if owner in (b"HeelsFix.esp", b"HeightSizeFix.esp"):
            key = f"{actor:08X}/" + owner.decode()
            if tag == b"OVST":
                remaining = struct.unpack("<I", body)[0]
            if tag == b"OVRV":
                remaining -= 1
                require(remaining >= 0, "Transform count underrun")
            result[key] += 1

    cosave(raw, visit)
    require(result and remaining == 0, "Incomplete node data")
    return dict(sorted(result.items()))
