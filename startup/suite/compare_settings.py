import json
import hashlib
from pathlib import Path
from startup.suite.check_settings import (
    load,
    require,
    external,
    roundtrip,
    compare_values,
    cosave_delta,
    actor_nodes,
)
from startup.usvfsOptional2p.compare import restored, INDOOR, verify_indoor


def config(p):
    rows = load(p / "natural.json")["changed"]
    result = external(p)
    ini = {}
    for k in rows:
        h = hashlib.sha256(k.encode()).hexdigest()
        file = p / "held" / h
        if not k.endswith(".ini") or not file.exists():
            continue

        def values(source):
            lines = source.read_bytes().splitlines()
            return {
                x.partition(b"=")[0].strip(): x.partition(b"=")[-1].strip() for x in lines if b"=" in x
            }

        left, right = values(p / "backup/extra" / h), values(file)
        changed = [
            n.decode("utf8", "replace") for n in set(left) | set(right) if left.get(n) != right.get(n)
        ]
        ini[Path(k).name] = sorted(changed)
        if b"mMipLodBias" in right:
            result["mip_bias"] = [float(d[b"mMipLodBias"]) for d in (left, right)]
    result["ini"] = ini
    return result


def get_file(t):
    return Path(".local/opt2p1" + t + "/B1")


def save(t):
    return (get_file(t) / ("SPS_Settings_" + t + ".skse")).read_bytes()


def summary(saves):
    out = {}
    original = saves / (INDOOR + ".skse")
    for t in ("B16", "B17", "B18", "B19", "A7", "A8"):
        d = get_file(t)
        require(not load(d.parent / "session-after.json")["locked"], "Unreleased game")
        verify_indoor(load(d / "world.json"))
        info = out[t] = dict(
            settings=compare_values(
                load(get_file("B16") / "initial-checks.json"), load(d / "initial-checks.json")
            )
        )
        launch = load(d / "bgload-launch.json")
        ready = load(d / "bgload-ready.json")
        require(launch["within_two_cores"] and ready["background_cores"] <= 2, "Background load")
        info["timings"] = dict(
            launch_cores=round(launch["background_cores"], 3),
            ready_cores=ready["background_cores"],
            menu_s=load(d / "timing.json")["mo_to_ready_sec"],
            load_s=load(d / "world.json")["load_s"],
        )
        if t in ("B16", "B19", "A7", "A8"):
            info["reload"] = roundtrip(d)
            info["actor_nodes"] = actor_nodes(save(t))
            info["cosave"] = cosave_delta(original.read_bytes(), save(t))
        if t == "B16":
            # This run predated YAML protection and identified the filename/hash mismatch.
            # Retain the failed snapshot. Do not count it as a fully restored trial.
            diff = load(d.parent / "restored.json")
            require(
                not diff["added"]
                and len(diff["changed"]) == 43
                and all(k.endswith(".yaml") and a[0] == b[0] for k, (a, b) in diff["changed"].items()),
                "Unexpected residual files",
            )
            require(
                set(load(d / "shutdown.json")["unexpected_save_changes"])
                == {
                    hashlib.sha256(("SPS_Settings_B16." + ext).encode()).hexdigest().upper()
                    for ext in ("ess", "skse")
                },
                "Unexplained save change",
            )
            info["yaml_without_original"] = 43
        else:
            restored(d.parent)
            info["external"] = config(d.parent)
        if t in ("A7", "A8"):
            deployment = load(d / "deployment.json")
            require(
                deployment["stock_usvfs"]
                and not deployment["payload"]
                and not (d.parent / "launcher").exists(),
                "Not the unmodified baseline",
            )
            info["stock_to_full"] = cosave_delta(save(t), save("B19"))
            info["world_delta"] = [
                k
                for k, v in load(d / "world.json")["fingerprints"].items()
                if v != load(get_file("B19") / "world.json")["fingerprints"][k]
            ]
    out["A8"]["stock_repeat"] = cosave_delta(save("A7"), save("A8"))
    return out


if __name__ == "__main__":
    import sys

    print(json.dumps(summary(Path(sys.argv[1])), indent=2))
