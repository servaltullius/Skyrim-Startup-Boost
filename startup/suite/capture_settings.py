"""Read-only test-profile capture, called from the leased DevBench load probe."""

import hashlib
import json


def capture(port, api, unwrap, out_dir, label):
    def digest(v):
        return hashlib.sha256(json.dumps(v).encode()).hexdigest()

    out = {}

    def pap(key, **body):
        r = api(port, "papyrus", body, timeout=6)
        out[key] = unwrap(r)
        if not r["ok"] or (body["action"] == "call" and not out[key].get("called")):
            raise ValueError("Missing Papyrus response")

    for script in ["MCM", "SKI_ConfigManager", "StorageUtil", "SKI_ConfigBase"]:
        pap(script, action="describe", script=script)
    for mod, key in [
        ("BerserkerFrenzy", "iX:HUD"),
        ("BerserkerFrenzy", "iMode:HUD"),
        ("CalamityAffixes", "iUiLanguage:General"),
        ("CalamityAffixes", "bEnabled:General"),
    ]:
        pap(
            mod + "/" + key,
            action="call",
            script="MCM",
            function="GetModSetting" + ("Bool" if key.startswith("b") else "Int"),
            args=[mod, key],
        )
    for kind in ["Int", "Float", "String"]:
        for owner, who in [("global", None), ("player", {"form": "0x14"})]:
            pap(
                owner + kind,
                action="call",
                script="StorageUtil",
                function="debug_AllObj" + kind + "Keys",
                args=[who],
            )
    checks = {}
    for kind, missing in [("Int", -2147483647), ("Float", -99999.0), ("String", "__absent__")]:
        for owner, who in [("global", None), ("player", {"form": "0x14"})]:
            names = out[owner + kind]["returned"]
            group = owner + kind
            ordered = sorted(names or [])
            checks[group] = dict(
                count=len(ordered),
                keys=hashlib.sha256(json.dumps(ordered).encode()).hexdigest(),
                values={},
            )
            sample = (
                ordered
                if len(ordered) < 12
                else [ordered[i * (len(ordered) - 1) // 11] for i in range(12)]
            )
            for name in sample:
                pap(
                    "sample",
                    action="call",
                    script="StorageUtil",
                    function="Get" + kind + "Value",
                    args=[who, name, missing],
                )
                value = out.pop("sample")["returned"]
                if value == missing:
                    raise ValueError("Missing key")
                checks[group]["values"][digest(name)] = digest(value)
    for key, result in out.items():
        if "/" in key:
            checks[key] = result["returned"]
    (out_dir / (label + "-checks.json")).write_text(json.dumps(checks))
