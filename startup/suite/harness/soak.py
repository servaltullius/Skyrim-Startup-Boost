"""Run one bounded active-play segment inside a verified, disposable MO2 profile."""

import json
import math
from pathlib import Path
import sys
import time


def run(port, pid, out, slot, phase, journey=False, probe=False):
    sys.path.insert(0, str(out.parent.resolve()))
    from integrity import api, unwrap, wait_world_ready, SAVES_DIR

    if SAVES_DIR.parent.name != "SPS Suite QA " + slot.removeprefix("SPS_Isolated_"):
        raise RuntimeError("Not an isolated session")

    def wait_save(name):
        from integrity import wait_save_files_stable

        return wait_save_files_stable(name)

    def call(tool, **body):
        reply = api(port, tool, body, timeout=20)
        if not reply.get("ok"):
            log_event(
                out, phase, "failed",
                tool=tool,
                operation=body.get("function", body.get("action")),
                status=reply.get("status"),
            )
            raise RuntimeError((tool, body.get("action"), reply.get("status")))
        return unwrap(reply)

    segment(pid, out, slot, phase, call, lambda: wait_world_ready(port, 90), SAVES_DIR,
            wait_save, journey=journey, probe=probe)


def log_event(out, phase, action, **data):
    with (out / "play.jsonl").open("a", encoding="utf8") as f:
        f.write(json.dumps(dict(time=time.time(), phase=phase, action=action, **data)) + "\n")


def segment(pid, out, slot, phase, call, wait_ready, saves, wait_save, *, journey=False, probe=False):
    """Share the original sequence between the historical and installed profile drivers."""
    started = time.monotonic()

    def record(action, **data):
        log_event(out, phase, action, **data)

    def state():
        info = call("inspect", kind="state")
        if info["pid"] != pid:
            raise RuntimeError("Wrong process")
        return info

    def ready():
        wait_ready()
        st = state()
        menus = call("menu", action="list")
        if (
            menus["messageBoxOpen"]
            or "Loading Menu" in menus["openMenus"]
            or "HUD Menu" not in menus["openMenus"]
        ):
            raise RuntimeError("Player unavailable")
        return st

    def actor(fn):
        return call(
            "papyrus", action="call", script="Actor", function=fn, self={"form": "0x14"}, timeoutMs=9000
        )["returned"]

    def details():
        st = ready()
        sc = call("inspect", kind="scene")
        vm = call("inspect", kind="vm")
        hp = call("inspect", kind="player")["actorValues"]["health"]["current"]
        record(
            "world",
            frame=st["frame"],
            cell=sc["cell"]["formId"],
            exterior=bool(sc.get("worldspace")),
            health=hp,
            combat=actor("IsInCombat"),
            overstressed=vm.get("overstressed"),
            frozen=vm.get("frozenStacks"),
            stacks=vm.get("runningStacks"),
        )
        return sc

    def reload(name):
        if not name.startswith("SPS_"):
            raise RuntimeError("Non-test save")
        state()
        call("game", action="load", name=name)
        time.sleep(5)
        ready()
        record("reload", slot=name, cell=details()["cell"]["formId"])

    def move():
        ready()
        a = call("inspect", kind="scene")
        settings = call("sps_input", action="capabilities")
        if not settings["ready"] or settings["busy"] or settings["pid"] != pid:
            raise RuntimeError("Input busy")
        key = ("w", "s", "a", "d")[phase % 4]
        call(
            "sps_input",
            action="sequence",
            events=[
                dict(action="look", dx=85, durationMs=250),
                dict(action="down", key=key),
                dict(action="wait", durationMs=700),
                dict(action="up", key=key),
            ],
        )
        time.sleep(2)
        if call("sps_input", action="status")["held"]:
            raise RuntimeError("Input still held")
        b = call("inspect", kind="scene")
        record("move", distance=round(math.dist(a["position"], b["position"]), 2))

    def console(command):
        ready()
        record("console_request", command=command)
        call("console", command=command)
        record("console_response", command=command)

    def journal():
        ready()
        call("menu", action="open", name="Journal Menu")
        time.sleep(2)
        opened = "Journal Menu" in call("menu", action="list")["openMenus"]
        if opened:
            call("menu", action="close", name="Journal Menu")
        time.sleep(1)
        record(
            "journal",
            opened=opened,
            closed="Journal Menu" not in call("menu", action="list")["openMenus"],
        )

    def save():
        name = f"{slot}_Play_{phase}"
        ready()
        if any((saves / (name + ext)).exists() for ext in (".ess", ".skse")):
            raise RuntimeError("Slot collision")
        call("game", action="save", name=name)
        sizes = wait_save(name)
        record("save", slot=name, sizes=sizes)
        reload(name)

    kind = phase % 10
    initial = details()
    if probe:
        from .recheck import recheck

        recheck(call, record)
        details()
        return
    if kind == 0:
        move()
        journal()
        save()
    elif journey and kind == 1 and phase > 1:
        reload(slot + "_Play_1")
    elif kind == 1:
        console("coc Whiterun")
        time.sleep(7)
        record("outside", cell=details()["cell"]["formId"])
        move()
        if journey:
            save()
    elif kind == 2:
        before = details()
        result = call(
            "papyrus",
            action="call",
            script="Game",
            function="FastTravel",
            args=[{"form": "0x000162A4"}],
            timeoutMs=10000,
        )
        time.sleep(10)
        after = details()
        record(
            "travel",
            called=result["called"],
            before=before["cell"]["formId"],
            after=after["cell"]["formId"],
            distance=round(math.dist(before["position"], after["position"])),
            days=[before.get("daysPassed"), after.get("daysPassed")],
        )
    elif kind == 3:
        move()
        journal()
        if not actor("IsInCombat"):
            save()
    elif journey and kind == 4:
        reload(slot)
    elif kind == 4:
        console("coc WhiterunDragonsreach")
        time.sleep(8)
        record("inside", cell=details()["cell"]["formId"])
    elif kind == 5:
        reload(slot)
        move()
    elif journey and kind == 6:
        move()
        journal()
    elif kind == 6:
        console("coc Riverwood")
        time.sleep(30)
        dest = details()
        record("arrived", cell=dest["cell"]["formId"])
        if dest["cell"]["formId"] == initial["cell"]["formId"]:
            raise RuntimeError("Transition not confirmed")
    elif kind == 7:
        if phase == 7 and not journey:
            console("player.placeatme 00023ABE 1")
            for _ in range(8):
                time.sleep(2)
                if actor("IsDead"):
                    break
                details()
                if actor("IsInCombat"):
                    move()
        reload(slot)
    elif journey and kind == 9:
        from .recheck import recheck

        reload(slot)
        time.sleep(35)
        recheck(call, record)
    elif kind == 8 and phase == 8:
        save()
        console("player.kill")
        death = False
        for _ in range(16):
            time.sleep(0.4)
            if actor("IsDead"):
                death = True
                break
        record("death", observed=death)
        time.sleep(14)
        ready()
        reload(slot)
    else:
        move()
        journal()
    last = state()["frame"]
    while time.monotonic() - started < 96:
        time.sleep(10)
        now = ready()["frame"]
        if now <= last:
            raise RuntimeError("Frame stall")
        last = now
        details()
        if kind != 6 and time.monotonic() - started > 45 and not (out / f"move-{phase}.ok").exists():
            move()
            (out / f"move-{phase}.ok").touch()
    record("segment", elapsed=round(time.monotonic() - started, 2), frame=last)
    print("PLAY", phase, last, flush=True)


if __name__ == "__main__":
    run(
        int(sys.argv[1]),
        int(sys.argv[2]),
        Path(sys.argv[3]),
        sys.argv[4],
        int(sys.argv[5]),
        sys.argv[6:] == ["journey"],
        sys.argv[6:] == ["probe"],
    )
