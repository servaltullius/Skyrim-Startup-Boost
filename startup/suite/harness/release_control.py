"""Measure the release pair and an empty overlay on verified MO2 binaries only."""
import argparse
import os
import time
from . import installed as live
from .installed_guard import read, record, require, exact, sha, copy_file
from .compat import ROUTES, check_full, decisions

OFFICIAL = "mo2-2.5.2-official"


def pins():
    installed = live.release_trials()
    originals = read(live.HERE.parent / "options/originals.json")["files"]
    require(set(installed) == set(originals) and len(installed) == 5, "Option manifest drift")
    return {n: (v.lower(), originals[n][OFFICIAL].lower()) for n, v in installed.items()}


def earlier():
    """The hashes that earlier releases installed under the same names."""
    known = read(live.HERE.parent / "options/originals.json").get("earlier", {})
    return {n: {h.lower() for h in hashes} for n, hashes in known.items()}


def recorded(trial):
    """The files that this trial exchanged. It may be older than the present release, but only known files may come back."""
    pairs, current, older = read(trial.d / "switch.json"), pins(), earlier()
    require(pairs.keys() == current.keys() and all(
        stock == current[n][1] and installed in {current[n][0], *older.get(n, ())}
        for n, (installed, stock) in pairs.items()), "Unknown manager files in the record")
    return {n: tuple(pairs[n]) for n in current}


def check_absent(log):
    rows = decisions(log)
    require(rows.keys() == ROUTES.keys(), "Missing decisions")
    for name, row in rows.items():
        if name == "Modex":
            require((row["state"], row["reason"], row["image"], row["used"]) ==
                    ("native", "missing", "00000000-00000000", 0),
                    "Unexpected Modex activation")
        else:
            require(row["state"] == "active" and row["reason"] == "applied" and
                    row["checked"] and not row["different"] and not row["image"].endswith("-00000000"),
                    "Lost other path")
    return rows


def checked(path, digest):
    require(exact(path).is_file() and path.stat().st_nlink == 1 and sha(path) == digest,
            "Unknown or linked manager file " + path.name)


def restore(trial):
    trial.own()
    store = exact(trial.d / "manager")
    for name, (installed, stock) in reversed(list(recorded(trial).items())):
        target = exact(trial.root / name)
        held = exact(store / "saved" / name)
        if held.exists():
            checked(held, installed)
            if target.exists():
                checked(target, stock)
                stage = exact(store / "official" / name)
                require(not stage.exists(), "Occupied staging path")
                target.rename(stage)
            require(not target.exists(), "Occupied restore path")
            held.rename(target)
        checked(target, installed)


def switch(trial):
    trial.own()
    store = exact(trial.d / "manager")
    require(os.name == 'nt' and not store.exists(), "Needs fresh Windows staging")
    store.mkdir()
    for part in ("official", "saved", "recovery"):
        (store / part).mkdir()
    for name, (installed, stock) in pins().items():
        source = live.BUILD / "manager5/originals" / OFFICIAL / name
        target = trial.root / name
        checked(source, stock)
        checked(target, installed)
        copy_file(source, store / "official" / name)
        backup = store / "recovery" / name
        copy_file(target, backup)
        trial.register((target, backup))
    trial.own()
    record(trial.d / "switch.json", pins())
    for name, (installed, stock) in pins().items():
        target = trial.root / name
        held = store / "saved" / name
        stage = store / "official" / name
        checked(target, installed)
        checked(stage, stock)
        target.rename(held)
        checked(held, installed)
        stage.rename(target)
        checked(target, stock)


class Control(live.Trial):
    def validate(self):
        plan = super().validate()
        if getattr(self, "stock", False):
            switch(self)
        return plan

    def repeat_saves(self):
        from ..compare_trials import snapshot
        for index in (1, 2):
            self.check_isolated_load()
            name = f"SPS_Boost_{self.tag}_Round{index}"
            ready = self.probe(True)
            require("HUD Menu" in ready["openMenus"] and ready["controlsReady"] and
                    ready["messageBoxOpen"] is False, "Not in world")
            files = [exact(self.clone / "saves" / (name + ext)) for ext in (".ess", ".skse")]
            require(all(not p.exists() and not (self.src / "saves" / p.name).exists() for p in files)
                    and self.api("game", action="list", filter=name)["count"] == 0, "Save collision")
            self.api("game", action="save", name=name)
            deadline = time.monotonic() + 50
            while time.monotonic() < deadline:
                time.sleep(1)
                if not all(p.is_file() and p.stat().st_nlink == 1 and p.stat().st_size > 1000 for p in files):
                    continue
                sig = [sha(p) for p in files]
                time.sleep(3)
                if sig == [sha(p) for p in files]:
                    break
            else:
                raise TimeoutError("Save pair did not settle")
            listing = self.api("game", action="list", filter=name)
            require(listing["count"] == 1 and listing["saves"][0]["name"] == name, "Test slot missing")
            require(all(not (self.src / "saves" / p.name).exists() for p in files), "Save escaped clone")
            self.probe(True)
            started = time.monotonic()
            self.api("game", action="load", name=name)
            time.sleep(2)
            while time.monotonic() - started < 80:
                state, menu = self.poll_load(started + 80)
                require(not menu["messageBoxOpen"], "Unexpected reload prompt")
                if state["playerLoaded"] and "HUD Menu" in menu["openMenus"] and "Loading Menu" not in menu["openMenus"]:
                    break
                time.sleep(1)
            else:
                raise TimeoutError("Reload timeout")
            time.sleep(12)
            check = self.probe(True)
            require("HUD Menu" in check["openMenus"] and check["controlsReady"] and
                    check["messageBoxOpen"] is False and
                    int(self.api("inspect", kind="scene")["cell"]["formId"], 16) == 0x165A3, "Unexpected reload world")
            world = {k:self.api("inspect", kind=k, **({"limit":cap} if cap else {}))
                     for k, cap in (("inventory", 5000), ("quests", 2000), ("player", None))}
            for k, match in (("papyrus_mcm", "MCM"), ("papyrus_ski", "SKI_")):
                world[k] = self.api("papyrus", action="list", filter=match, limit=500)
            world["difficulty"] = self.api("game", action="getDifficulty")
            values = snapshot({k:{"ok":True, "data":v} for k,v in world.items()})
            digests = {k:[sum(v.values()), live.fingerprint(sorted(v.items()))] for k, v in values.items()}
            record(self.d / f"reload-{index}.json", {"pair":sig, "world":digests})
            require(digests == read(self.d / "world.json"), "Reload world drift")
            print("Verified isolated reload", index, flush=True)

    def compare(self, kind, repeat=False):
        d = self.d
        self.stock = kind in ("off", "core")
        require(not (d / "starting.json").exists(), "Already started")
        try:
            plan = read(d / "plan.json")
            expected = {"off":"release-off", "absent":"release-no-modex", "core":"installed", "full":"installed"}
            require(plan["mode"] == expected[kind] and not (kind == "absent" and repeat), "Wrong control")
            require(plan["suite"] == ({} if kind == "off" else live.FULL_PAIRS[live.FULL1231]), "Wrong pair")
            require(read(d / "layout.json")["suite"] == live.FULL_PAIRS[live.FULL1231], "Source changed")
            require(plan["pair"] == read(live.RUNS / "T041/plan.json")["pair"], "Save changed")
            record(d / "control.json", {"kind":kind})
            game = self.start()
            self.measure(game)
            if kind != "off":
                log = (d / "logs/ActiveStartupSuite.log").read_text(encoding="utf-8-sig")
                if kind == "absent":
                    require(not (d / "logs/Modex.log").exists(), "Fresh Modex log in absence test")
                    record(d / "compatibility.json", check_absent(log))
                else:
                    record(d / "compatibility.json", check_full(log, "on"))
            if kind != "absent":
                self.first_load()
                require(read(d / "world.json") == read(live.RUNS / "T041/world.json"), "Different world")
            if repeat:
                self.repeat_saves()
            record(d / "checked.json", {"control":kind, "repeat":repeat})
        finally:
            try:
                if (d / "session.json").exists() and live.busy():
                    self.quit()
                if not live.busy():
                    self.recover()
            finally:
                if not (d / "released.json").exists():
                    self.preserve_recovery()
        require(not read(d / "crashes.json") and read(d / "exit.json") == {"pid":game.pid,"code":0},
                "Unclean exit")
        record(d / "control-passed.json", {"kind":kind})
        print("Control passed", self.tag, kind)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("tag")
    parser.add_argument("kind", choices=("off", "core", "full", "absent"))
    parser.add_argument("--repeat", action="store_true", help="Two fresh paired slots in the isolated clone only")
    args = parser.parse_args()
    Control(args.tag).compare(args.kind, args.repeat)
