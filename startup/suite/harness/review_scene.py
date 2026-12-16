"""Validate each game run against the stock A9 registry and the staged build."""

import json
import re
import hashlib
import sys
from pathlib import Path
from startup.suite.check_settings import compare_values
from startup.usvfsOptional2p.compare import load, require, verify_indoor, restored


def scene(text):
    files = re.findall(r"InitializeScenes: Finished parsing file ([^\r\n]+)", text)
    slr = sorted(n for n in files if n.endswith(".slr"))
    yaml = sorted(n for n in files if n.endswith((".yaml", ".yml")))
    require(
        len(slr) == len(yaml) == 37 and len(files) == 74 and "InitializeScenes: Failed" not in text,
        "Missing or failed package",
    )
    (counts,) = re.findall(r"Loaded (\d+) Packages \((\d+) scenes \| (\d+) categories\)", text)
    require(counts == ("37", "1472", "147916"), "Scene output drift")
    (elapsed,) = re.findall(r"Library loaded in ([\d.]+)ms", text)
    return sorted(files), float(elapsed)


def guard(log, enabled):
    if not enabled:
        require("SCENE_REGISTRY" not in log, "Unexpected trial activation")
        return {}
    require(
        log.count("SCENE_REGISTRY") == 2 and "SCENE_REGISTRY enabled NG 2.17.1" in log,
        "Missing activation",
    )
    (line,) = re.findall(r"SCENE_REGISTRY (packages=.*)", log)
    counts = {k: int(v) for k, v in re.findall(r"(\w+)=(\d+)", line)}
    require(
        "restored=true" in line
        and counts == dict(packages=37, inserted=1472, existing=0, invalid=0, outside=0),
        f"Review registry results: {line}",
    )
    return counts


def low_load(launch, ready):
    samples = (launch, ready)
    require(all(s["seconds"] >= 3 and 0 <= s["background_cores"] <= s["logical_cores"] for s in samples),
            "Incomplete CPU sample")
    require(launch["within_two_cores"] is (launch["background_cores"] <= 2), "Launch gate drift")
    return all(s["background_cores"] <= 2 for s in samples)


def replay(tag, folder):
    d = Path(".local/opt2p1" + tag)
    p = d / "B1"
    expected = {
        f.name: hashlib.sha256(f.read_bytes()).hexdigest().upper()
        for f in folder.glob("ActiveStartupSuite.*")
        if f.suffix in (".dll", ".ini")
    }
    require(len(expected) == 2, "Missing Suite pair")
    if (folder / "Modex.dll").is_file():
        from .overlay import payload

        expected.update(payload(folder))
        winners = load(p / "winners.json")
        require(
            {k: v["sha256"] for k, v in winners.items()}
            == {k: v for k, v in expected.items() if k.endswith(".dll")},
            "Loaded module drift",
        )
    require(load(p / "deployment.json")["payload"] == expected, "Deployment drift")
    original = (Path(__file__).parents[1] / "NexusTrial.ini").read_bytes()
    data = (folder / "ActiveStartupSuite.ini").read_bytes()
    ahead = "OpenAnimationReplacer.dll" in expected
    if ahead:
        from startup.mo2native.hybrid_inputs import disable_oar

        original = disable_oar(original)
    enabled = data == original.replace(b"[General]", b"[General]\r\nSceneRegistry=1", 1)
    require(enabled or data == original, "Unrecognized INI")
    restored(d)
    status = load(d / "session-after.json")
    require(not status["locked"] and not status["running"], "Unreleased session")
    require(
        low_load(load(p / "bgload-launch.json"), load(p / "bgload-ready.json")),
        "Load gate",
    )
    world = load(p / "world.json")
    verify_indoor(world)
    settings = compare_values(
        load(Path(".local/opt2p1A9/B1/initial-checks.json")), load(p / "initial-checks.json")
    )
    require(not settings["changed_keys"] and not settings["changed_values"], "Settings changed")
    source, stock_ms = scene(Path(".local/opt2p1A9/B1/scene.log").read_text("utf8"))
    files, ms = scene((p / "ready/SexLabUtil.log").read_text("utf8"))
    require(files == source, "Scene file set changed")
    log = (p / "logs/ActiveStartupSuite.log").read_text("utf8")
    counts = guard(log, enabled)
    require(
        ("modules=17" if ahead else "modules=19") in log
        and "SUITE_MENU1" in log
        and "callback_failed" not in log
        and "missed=0 fallback=0 disable=0" in log,
        "Suite runtime",
    )
    return dict(
        trial=tag,
        payload=expected,
        registry=counts,
        library_ms=ms,
        stock_ms=stock_ms,
        menu_s=load(p / "timing.json")["mo_to_ready_sec"],
        load_s=world["load_s"],
        settings=settings,
    )


if __name__ == "__main__":
    print(json.dumps(replay(sys.argv[1], Path(sys.argv[2])), indent=2))
