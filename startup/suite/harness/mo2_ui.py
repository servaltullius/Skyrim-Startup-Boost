"""Start MO2 with its main window and press Run there, as most players do.

The Run button, a shortcut and a message from a second MO2 all reach
OrganizerCore::beforeRun. Only the window path saves its own state to
ModOrganizer.ini on exit. The trial restores the original file, so that state
is excluded from the edit check; any other edit still stops the recovery.
"""
import contextlib
import json
import math
import os
from pathlib import Path
import re
import subprocess
import time

from .installed_guard import read, record, require, sha

MARK = "ui.json"
PRESS = "ui-press.json"
IED_INTRO = "mods/TAKEALOOK - MCM and INI/SKSE/Plugins/ImmersiveEquipmentDisplays_ImGui.ini"


def intro_moved(before, after):
    """IED repositions its intro on a different display. Accept only that one coordinate pair."""
    pos = re.compile(rb"(?m)(^\[Window\]\[###ied_intro\]\r?\nPos=)-?\d+,-?\d+(?=\r?$)")
    old, n_old = pos.subn(rb"\g<1>", before)
    new, n_new = pos.subn(rb"\g<1>", after)
    return n_old == n_new == 1 and old == new and before != after


SECTIONS = (b"Geometry", b"Widgets")
KEYS = {b"Settings": (b"filter_regex", b"regex_case_sensitive", b"regex_extended", b"filter_scroll_to_selection"),
        b"PluginPersistance": (b"Bethesda%20Plugin%20Manager\\plugin_list_scroll",
                               b"Bethesda%20Plugin%20Manager\\pluginList_expanded")}
HEADER = re.compile(rb"\[([^\]\r\n]*)\]\r?\n?")


def sections(data):
    """[(name or None, header line, body lines)] in file order, line endings kept."""
    out = [(None, b"", [])]
    for line in data.splitlines(keepends=True):
        m = HEADER.fullmatch(line)
        if m:
            out.append((m[1], line, []))
        else:
            out[-1][2].append(line)
    return out


def key(line):
    return line.split(b"=", 1)[0] if b"=" in line else None


def without_ui_state(before, after):
    """`after` with the window state written on exit taken back from `before`. Nothing else changes."""
    old = {name: body for name, _, body in sections(before) if name is not None}
    result = []
    for name, header, body in sections(after):
        if name in SECTIONS or name in KEYS:
            prior = {key(line): line for line in old.get(name, ())}
            body = [prior[k] if (k := key(line)) is not None and k in prior
                    and (name in SECTIONS or k in KEYS[name]) else line for line in body]
        result.append(header + b"".join(body))
    return b"".join(result)


def changed_ui_keys(before, after):
    """Section/key names of the window state that differ. Values are layout bytes, not evidence."""
    def lines(data):
        out = {}
        for name, _, body in sections(data):
            if name in SECTIONS or name in KEYS:
                for line in body:
                    k = key(line)
                    if k is not None and (name in SECTIONS or k in KEYS[name]):
                        out[(name + b"/" + k).decode("utf-8", "replace")] = line.rstrip(b"\r\n")
        return out
    a, b = lines(before), lines(after)
    return sorted(k for k in a.keys() | b.keys() if a.get(k) != b.get(k))


def windows(pid):
    """Visible top-level windows of the process: [(hwnd, class, title)]."""
    import win32gui
    import win32process
    found = []

    def visit(hwnd, _):
        if win32gui.IsWindowVisible(hwnd) and win32process.GetWindowThreadProcessId(hwnd)[1] == pid:
            found.append((hwnd, win32gui.GetClassName(hwnd), win32gui.GetWindowText(hwnd)))
    win32gui.EnumWindows(visit, None)
    return found


def main_window(pid):
    for hwnd, cls, title in windows(pid):
        if cls.startswith("Qt") and "Mod Organizer v" in title:
            return hwnd
    return None


def devbench_providers(root, profile):
    """Enabled mods that carry the DevBench plugin, read like the devbench Start action does."""
    names = [line[1:] for line in (root / "profiles" / profile / "modlist.txt").read_text(
        encoding="utf-8-sig").splitlines() if line.startswith("+") and len(line) > 1]
    return [root / "mods" / n / "SKSE/Plugins/devbench.dll" for n in names
            if (root / "mods" / n / "SKSE/Plugins/devbench.dll").is_file()]


def launch(trial):
    """The checks of the devbench Start action, then MO2 without a shortcut argument."""
    require(len(devbench_providers(trial.root, trial.profile)) == 1, "Expected one enabled DevBench")
    require((trial.root / "TOOLS/devbench-bridge/devbench-bridge.exe").is_file(), "DevBench bridge missing")
    mo = trial.root / "ModOrganizer.exe"
    line = f'"{mo}" -p "{trial.profile}"'
    script = ("$ErrorActionPreference='Stop'; "
              "if (Get-Process ModOrganizer,SkyrimSE,skse64_loader -ErrorAction SilentlyContinue) {throw 'Busy'}; "
              "$r = Invoke-CimMethod -ClassName Win32_Process -MethodName Create "
              "-Arguments @{CommandLine=$env:SPS_UI_LINE; CurrentDirectory=$env:SPS_UI_ROOT}; "
              "@{code=[int]$r.ReturnValue; pid=[int]$r.ProcessId} | ConvertTo-Json -Compress")
    env = dict(os.environ, SPS_UI_LINE=line, SPS_UI_ROOT=str(trial.root))
    trial.own()
    out = json.loads(subprocess.check_output(["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", script],
                                             env=env, timeout=60))
    require(out["code"] == 0 and out["pid"] > 0, "MO2 creation failed")
    return {"profile": trial.profile, "mo2ProcessId": out["pid"], "status": "launched"}


def check_target(ini, root):
    """Validate the actual SKSE entry before launching. Check the live selection again at Invoke."""
    data = [lines for name, _, lines in sections(ini) if name == b"customExecutables"]
    require(len(data) == 1, "Missing MO2 executable list")
    rows = {}
    for raw in data[0]:
        match = re.fullmatch(rb"(\d+)\\(\w+)=(.*)", raw.rstrip(b"\r\n"))
        if match:
            row = rows.setdefault(match[1], {})
            require(match[2] not in row, "Duplicate executable field")
            row[match[2]] = match[3]
    matches = [v for v in rows.values() if v.get(b"title", b"").lower() == b"skse"]
    require(len(matches) == 1 and matches[0][b"title"] == b"SKSE", "Expected one SKSE entry")
    entry = matches[0]
    binary = Path(entry[b"binary"].decode("utf-8"))
    require(binary.is_absolute() and binary.name.lower() == "skse64_loader.exe" and binary.is_file()
            and binary.resolve().is_relative_to(root.resolve()) and not entry.get(b"arguments")
            and entry.get(b"hide", b"false") == b"false"
            and Path(entry[b"workingDirectory"].decode("utf-8")) == root / "Stock Game",
            "Unexpected SKSE launch configuration")
    return sha(binary)


def validate_delay(delay):
    require(math.isfinite(delay) and 0 <= delay <= 120, "UI delay must be 0 to 120 seconds")


def controls(uia, api, hwnd):
    """Walk containers only. Enumerating thousands of mod and plugin rows distorts the timing."""
    pending = [uia.ElementFromHandle(hwnd)]
    found = {}
    wanted = {"profileBox": api.UIA_ComboBoxControlTypeId, "executablesListBox": api.UIA_ComboBoxControlTypeId,
              "startButton": api.UIA_ButtonControlTypeId}
    containers = {api.UIA_PaneControlTypeId, api.UIA_GroupControlTypeId, api.UIA_CustomControlTypeId,
                  api.UIA_WindowControlTypeId, api.UIA_SplitButtonControlTypeId, api.UIA_SeparatorControlTypeId}
    condition = uia.CreateTrueCondition()
    for parent in pending:
        children = parent.FindAll(api.TreeScope_Children, condition)
        for i in range(children.Length):
            item = children.GetElement(i)
            kind = item.CurrentControlType
            key = (item.CurrentAutomationId or "").split(".")[-1]
            if key in wanted and kind == wanted[key]:
                require(key not in found, "Duplicate MO2 control")
                found[key] = item
            elif kind in containers:
                pending.append(item)
    return found


def selected(box, api):
    text = box.GetCurrentPropertyValue(api.UIA_ValueValuePropertyId)
    if isinstance(text, str) and text:
        return text
    selection = box.GetCurrentPattern(api.UIA_SelectionPatternId)
    if selection:
        items = selection.QueryInterface(api.IUIAutomationSelectionPattern).GetCurrentSelection()
        if items.Length == 1:
            return items.GetElement(0).CurrentName
    return box.CurrentName


def invoke(found, api, profile, pid, alive, delay, evidence):
    button = found["startButton"]
    enabled = time.time()
    if delay:
        time.sleep(delay)
    require(all(item.CurrentProcessId == pid and item.CurrentIsEnabled and not item.CurrentIsOffscreen
                for item in found.values()), "Inactive MO2 controls")
    require(selected(found["profileBox"], api) == profile, "Different MO2 profile selected")
    require(selected(found["executablesListBox"], api) == "SKSE", "SKSE is not selected")
    pattern = button.GetCurrentPattern(api.UIA_InvokePatternId).QueryInterface(api.IUIAutomationInvokePattern)
    require(alive(), "MO2 instance changed")
    # A COM error can arrive after Qt has already accepted the press.
    evidence.update(method="uia", profile=profile, target="SKSE", control="startButton",
                    enabled=enabled, pressed=time.time())
    pattern.Invoke()
    evidence["returned"] = time.time()


def press(mo, trial, delay, limit=60):
    """Only invoke the real Run button. Never retry an ambiguous click or substitute a shortcut."""
    import comtypes.client
    api = comtypes.client.GetModule("UIAutomationCore.dll")
    uia = comtypes.client.CreateObject(api.CUIAutomation, interface=api.IUIAutomation)
    evidence = dict(pid=mo.pid, delay=delay)
    end = time.monotonic() + limit
    try:
        require(Path(mo.exe()) == trial.root / "ModOrganizer.exe" and mo.cmdline()[1:] == ["-p", trial.profile],
                "Unexpected MO2 process")
        while mo.is_running() and time.monotonic() < end:
            hwnd = main_window(mo.pid)
            if hwnd is not None:
                evidence.setdefault("shown", time.time())
                found = controls(uia, api, hwnd)
                evidence["controls"] = sorted(found)
                if len(found) == 3 and all(c.CurrentIsEnabled for c in found.values()):
                    invoke(found, api, trial.profile, mo.pid, mo.is_running, delay, evidence)
                    return
            time.sleep(.1)
        raise TimeoutError(f"MO2 controls unavailable: {evidence.get('controls', [])}")
    except Exception as exc:
        evidence["error"] = type(exc).__name__
        raise
    finally:
        record(trial.d / PRESS, evidence)


def timing(folder, game):
    """Derive both user-facing intervals from the same verified launch."""
    mark, press, launch = (read(folder / name) for name in (MARK, PRESS, "launch.json"))
    validate_delay(mark["delay"])
    require(press["method"] == "uia" and press["control"] == "startButton" and press["target"] == "SKSE"
            and press["profile"] == "Boost QA " + folder.name and press["pid"] == launch["pid"]
            and press["controls"] == ["executablesListBox", "profileBox", "startButton"]
            and "error" not in press and mark["delay"] == press["delay"]
            and launch["mo"] <= press["shown"] <= press["enabled"] <= press["pressed"] < game
            and press["pressed"] <= press["returned"] <= game
            and press["pressed"] - press["enabled"] >= press["delay"] - .002, "Unverified Run button")
    return dict(mo_to_press_sec=press["pressed"] - launch["mo"], press_to_game_sec=game - press["pressed"])


def close(pid):
    """Close MO2 like its window's X button. MO2 saves its window state and exits."""
    import win32con
    import win32gui
    hwnd = main_window(pid)
    if hwnd is not None:
        win32gui.PostMessage(hwnd, win32con.WM_CLOSE, 0, 0)
    return hwnd is not None


def cleared_since(log_text, since):
    """True once RootBuilder logged its clear after `since` (epoch seconds). MO2 logs in UTC."""
    from datetime import datetime, timezone
    for m in re.finditer(r"(?m)^\[([\d\- :.]+) .*?\[RootBuilder\] Clear complete!", log_text):
        at = datetime.strptime(m[1], "%Y-%m-%d %H:%M:%S.%f").replace(tzinfo=timezone.utc).timestamp()
        if at >= since:
            return True
    return False


def built_since(log_text, since):
    from datetime import datetime, timezone
    for m in re.finditer(r"(?m)^\[([\d\- :.]+) .*?\[RootBuilder\] Build complete!", log_text):
        if datetime.strptime(m[1], "%Y-%m-%d %H:%M:%S.%f").replace(tzinfo=timezone.utc).timestamp() >= since:
            return True
    return False


def close_after_game(root, folder, game_pid, since, limit=150):
    """After the game exits MO2 runs afterRun, where RootBuilder clears. Then close the window."""
    import psutil
    end = time.monotonic() + limit
    log = root / "logs/mo_interface.log"
    import win32api
    import win32con
    import win32event
    import win32process
    launch = read(folder / "launch.json")
    mo_pid = launch["pid"]
    mo = psutil.Process(mo_pid)
    require(mo.create_time() == launch["mo"], "MO2 PID reused")
    with contextlib.suppress(psutil.NoSuchProcess):
        psutil.Process(game_pid).wait(timeout=limit)
    while time.monotonic() < end and mo.is_running():
        if cleared_since(log.read_text(encoding="utf-8-sig", errors="replace"), since):
            time.sleep(2)
            rights = win32con.PROCESS_QUERY_LIMITED_INFORMATION | win32con.SYNCHRONIZE
            with contextlib.closing(win32api.OpenProcess(rights, False, mo_pid)) as handle:
                require(mo.is_running() and close(mo_pid), "MO2 window unavailable after clear")
                require(win32event.WaitForSingleObject(handle, int(limit * 1000)) == win32event.WAIT_OBJECT_0,
                        "MO2 did not exit")
                code = win32process.GetExitCodeProcess(handle)
                record(folder / "ui-exit.json", dict(pid=mo_pid, code=code))
                return True
        time.sleep(.5)
    require(not mo.is_running(), "RootBuilder did not finish after game exit")
    return False
