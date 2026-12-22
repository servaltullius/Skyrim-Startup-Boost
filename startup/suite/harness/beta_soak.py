"""Replay the pre-Riverwood save/load sequence with the installed manager and isolated saves."""

import time

from . import installed as a, soak
from .installed_guard import exact, exact_warning, read, record, require, sha


def slot_present(response, name):
    return (response.get("truncated") is False and response.get("count") == response.get("returned") == 1
            and len(response["saves"]) == 1 and response["saves"][0]["name"] == name)


def play_names(slot):
    return {f"{slot}_Play_{i}" for i in (0, 3)}


class BetaTrial(a.Trial):
    def return_slot(self):
        if not self.return_to_new_save:
            return a.SLOT
        name = a.SLOT + "_Play_0"
        self.check_isolated_load()
        require(name in self.saved and self.check_save(name) == self.saved[name],
                "Indoor pair missing or changed")
        require(not a.missing_plugins(self.paths(name)[0], self.clone, self.root / "Stock Game"),
                "New indoor save has missing masters")
        return name

    def paths(self, name):
        require(name in play_names(a.SLOT), "Not a play slot")
        files = []
        for ext in (".ess", ".skse"):
            require(not (self.src / "saves" / (name + ext)).exists(), "Original slot collision")
            files.append(self.clone / "saves" / (name + ext))
        return files

    def check_save(self, name):
        files = self.paths(name)
        require(all(exact(p).stat().st_nlink == 1 for p in files), "Unexpected save link")
        require(slot_present(self.api("game", action="list", filter=name), name), "Wrong saved slot")
        return [sha(p) for p in files]

    def wait_save(self, name):
        start = time.monotonic()
        last = None
        files = self.paths(name)
        while time.monotonic() - start < 50:
            if all(p.is_file() for p in files):
                sizes = tuple(exact(p).stat().st_size for p in files)
                if sizes != last:
                    last, since = sizes, time.monotonic()
                if sizes[0] > 100000 and sizes[1] > 1000 and time.monotonic() - since >= 2.5:
                    self.saved[name] = self.check_save(name)
                    record(self.d / (name + ".json"), self.saved[name])
                    return dict(wait_sec=round(time.monotonic() - start, 3), ess_bytes=sizes[0], skse_bytes=sizes[1])
            time.sleep(.5)
        raise TimeoutError("Unstable play save")

    def play_call(self, /, tool, **body):
        if tool == "game":
            self.own(idle=False)
            self.check_isolated_load()
            name = body["name"]
            if body["action"] == "save":
                require(name == f"{a.SLOT}_Play_{self.phase}" and all(not p.exists() for p in self.paths(name)),
                        "Unapproved save")
                require(self.api("game", action="list", filter=name)["count"] == 0, "Existing play save")
            else:
                require(body["action"] == "load", "Unexpected game operation")
                if self.phase == 5:
                    require(name == self.return_slot(), "Wrong return save")
                else:
                    require(name == f"{a.SLOT}_Play_{self.phase}" and name in self.saved
                            and self.check_save(name) == self.saved[name], "Unverified load")
                self.loading = name
        if tool == "console":
            require(body["command"] == {1: "coc Whiterun", 4: "coc WhiterunDragonsreach",
                                        6: "coc Riverwood"}.get(self.phase), "Unexpected transition")
        return self.api(tool, **body)

    def wait_ready(self):
        deadline = time.monotonic() + 100
        while time.monotonic() < deadline:
            st, menu = self.poll_load(deadline)
            require(st["pid"] == self.pid, "Wrong game process")
            opened = menu["openMenus"]
            if menu["messageBoxOpen"]:
                require(self.phase == 5 and self.loading == a.SLOT and self.check_isolated_load() == a.MISSING
                        and "MessageBoxMenu" in opened and self.probe(True)["messageBoxOpen"]
                        and exact_warning(self.api("menu", action="describe")), "Unexpected in-game prompt")
                record(self.d / "reload-confirmation.json", dict(missing=sorted(a.MISSING), time=time.time(), button=0))
                self.loading = None
                self.api("menu", action="accept", index=0)
            elif (st["playerLoaded"] and "HUD Menu" in opened
                  and not {"Loading Menu", "Main Menu"}.intersection(opened)):
                self.loading = None
                return
            time.sleep(1)
        raise TimeoutError("In-game transition")

    def first_load(self):
        super().first_load()
        require(read(self.d / "world.json") == read(a.RUNS / "T367/world.json"), "World changed")
        self.pid = read(self.d / "session.json")["gameProcessId"]
        self.saved = {}
        self.loading = None
        for self.phase in range(7):
            self.own(idle=False)
            ready = self.probe(True)
            require(ready["controlsReady"] and ready["gameProcessId"] == self.pid, "Controls unavailable")
            slot = self.return_slot() if self.phase == 5 else a.SLOT
            soak.segment(self.pid, self.d, slot, self.phase, self.play_call, self.wait_ready,
                         self.clone / "saves", self.wait_save)

    def exercise(self, stress=False, *, return_to_new_save=False, manager=None):
        d = self.d
        require(not (d / "starting.json").exists(), "Already attempted")
        try:
            plan = read(d / "plan.json")
            prior = a.RUNS / "T367"
            require(read(d / "layout.json") == read(prior / "layout.json")
                    and plan["pair"] == read(prior / "plan.json")["pair"], "Different inputs")
            self.return_to_new_save = return_to_new_save
            record(d / "route.json", dict(return_to_new_save=return_to_new_save))
            if plan["mode"] == "image-trial":
                # Only the plugin may differ from T367. It keeps the same settings file.
                require(plan["suite"][a.PAIR[0]] in a.TEXT_BUILDS
                        and plan["suite"] == read(prior / "winner.json") | {a.PAIR[0]: plan["suite"][a.PAIR[0]]}
                        and plan["image_display"] == "3840x2160", "Expected a verified RC build in 4K")
                return self.run(diagnostic=stress, manager=manager)
            require(plan["mode"] == "release-off" and plan["suite"] == {} and manager is None, "Expected Boost disabled")
            game = self.start(diagnostic=stress)
            self.measure(game, diagnostic=stress)
            self.first_load()
            record(d / "checked.json", {"time": time.time(), "menu_only": False})
        finally:
            if not a.was_restored(d, self.comparison) and not (d / "manual-recovery.json").exists():
                try:
                    if (d / "session.json").exists() and a.busy():
                        self.quit()
                finally:
                    try:
                        if not a.busy():
                            self.recover()
                    finally:
                        # Keep the recovery command and lease even if file restoration raised.
                        if not a.was_restored(d, self.comparison):
                            self.preserve_recovery()
        from .series import display_mode
        require(display_mode(d) == "3840x2160" and not read(d / "crashes.json") and
                read(d / "exit.json") == {"pid": game.pid, "code": 0} and a.was_restored(d, self.comparison),
                "Unverified control")
        record(d / "control.json", {"off": True, "stress": stress})
