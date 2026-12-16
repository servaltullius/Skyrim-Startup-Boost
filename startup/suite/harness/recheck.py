"""Recheck mixed-case integer lookups without modifying the game or save."""

import hashlib
import json
import time
from pathlib import Path


def fingerprint(value):
    return hashlib.sha256(json.dumps(value).encode()).hexdigest()


def recheck(call, record, reference=Path(".local/opt2p1B47/B1")):
    def lookup(fn, *args):
        return call(
            "papyrus",
            action="call",
            script="StorageUtil",
            function=fn,
            args=[None, *args],
            timeoutMs=6000,
        )["returned"]

    names = json.loads((reference / "initial-settings.json").read_bytes())["globalInt"]["returned"]
    expected = json.loads((reference / "initial-checks.json").read_bytes())["globalInt"]["expanded"]
    mixed = sorted(k for k in names if k != k.lower())
    if not mixed or any(not k.isascii() or fingerprint(k) not in expected for k in mixed):
        raise ValueError("Missing reference key")
    for order, keys in enumerate((mixed, list(reversed(mixed)))):
        if order:
            time.sleep(12)
        raw = lookup("debug_AllObjIntKeys")
        failures = []
        for k in keys:
            for q in (k, k.lower()) if not order else (k.lower(), k):
                value = lookup("GetIntValue", q, -2147483647)
                if fingerprint(value) != expected[fingerprint(k)]:
                    failures.append(
                        dict(
                            key=fingerprint(k),
                            lower=q == k.lower(),
                            has=lookup("HasIntValue", q),
                            retry=fingerprint(lookup("GetIntValue", q, -2147483646))
                            == expected[fingerprint(k)],
                        )
                    )
        record(
            "lookup",
            order=order,
            keys=len(keys),
            enumerated=sum(k.lower() in {x.lower() for x in raw} for k in keys),
            failures=failures,
        )
