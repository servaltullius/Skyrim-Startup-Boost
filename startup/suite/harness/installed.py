"""Benchmark an already-installed Full instance without switching its root files.

Run prepare -> check the isolated profile with houseCARL -> run. recover is
also usable after interruption. Evidence and secrets stay outside the checkout.
"""
import argparse
import contextlib
from concurrent.futures import ThreadPoolExecutor
from threading import Event
from datetime import datetime, timezone
import gzip
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import time

from . import backup, diagnostics, held_saves, save_guard, menu_metrics, mo2_ui, oar_length, oar_names
from .installed_guard import (MISSING, exact_warning, missing_plugins, install_recovery, observed_file, copy_file, exact, fingerprint, normal_ini, owned_move,
                              profile_copy, read, record, redirected, require, restore_file, sha, stamp, verify_pair, without_wsl)
from .clone import audit
from .support.pg_cache import SMART_TALK, classification
from ..options.build_options import load_earlier, release_trials
from ...engine.combat import INDOOR

sys.path[:] = without_wsl(sys.path)
HERE = Path(__file__).resolve().parent
BENCH = Path.home() / ".agents/skills/skyrim-devbench/scripts/session.ps1"
BUILD = Path("G:/skyrim-build/SkyrimStartup")
RUNS = BUILD / "test6"
LOGS = Path.home() / "Documents/My Games/Skyrim Special Edition/SKSE"
BASE = "Skyrim Startup Boost - SKSE Test 4"
RDF = "Race Distribution Framework"
RDF_FIX = RDF + " - PGLite probe fix"
RDF_FULL = ("rdf-full-audit", "rdf-full")
RDF_AUDITS = ("rdf-audit", "rdf-full-audit")
RDF_ACCEL = ("rdf-probe", "rdf-archive", "rdf-full")
RDF_STOCK_MODES = ("rdf-baseline", *RDF_AUDITS, *RDF_ACCEL)
RDF_TRIAL = (*RDF_AUDITS, "rdf-installed", *RDF_ACCEL)
RDF_INI = b"\r\n[RaceModelProbe]\r\nEnabled=1\r\nAudit=0\r\n"
ARC_TRIAL = ("archive-off", "archive-on")
FULL_ARCHIVE = (*ARC_TRIAL, *oar_length.MODES)
NO_ADAPTERS = "no-adapters"
ARCHIVE_MODES = (*FULL_ARCHIVE, "rdf-archive", *RDF_FULL, NO_ADAPTERS)
ADAPTERS = ("SkyPatcherForms", "KidIndex", "CompassWait", "OarProjects", "KidTrial",
            "FclCompletion", "OarBatch", "WheelerPixels", "RaceModelProbe")
ARC_INI = b"\r\n[ArchivePrefetch]\r\nEnabled=1\r\n"
ARCHIVE_SCANS = ("read", "embedded", "both")
IMAGE_TRIALS = ("image-audit", "image-trial")
MODES = (NO_ADAPTERS, "release-off", "release-no-modex", "installed", "no-discovery", "candidate", "rdf-installed", *RDF_STOCK_MODES, *FULL_ARCHIVE, *IMAGE_TRIALS)
INSTALLED = {
    "ActiveStartupSuite.dll": "1d56dbfdf33c3142f87ac63f98a9dd285c7310ccdcc810f57c2e9f79498a0e53",
    "ActiveStartupSuite.ini": "147a008b171a45a58a49c24dd7cf5a8e07d7ae028a995c311ac5e79f95fbf23c",
}
FULL14 = "Skyrim Startup Boost - Full 1.2.2.14"
FULL14_PAIR = {
    "ActiveStartupSuite.dll": "abc25fd7b557a3f198a40648322096b159e06d02dcf1a574c039fa6e4812dd04",
    "ActiveStartupSuite.ini": "9de97cdb021700d6136008a085fc3662b3a909550d86813acec521e3d616d733",
}
FULL1231 = "Skyrim Startup Boost - Full 1.2.3.1"
FULL1232 = "Skyrim Startup Boost - Full 1.2.3.2"
QHD_DLL = "e9360e9d7d6828330059fb4b18396455beb9267fe4009f33db1e80f011eb310a"
QHD_FONTS_DLL = "03e36b30478d860f2f32d0d0eca119a50edb105b11bcf7352732c2c4da48e96f"
QHD_RELAY_DLL = "dab47cb1798d2a42356669d1d1dbb9ccfe3d20b16dae8f6484ccdf4ed5159a03"
QHD_WINDOW_DLL = "fff468c7eeb6730a9463e1fff1d44556e265e73986a03f7cfe91489c89c6edef"
RELAY_BUILDS = (QHD_RELAY_DLL, QHD_WINDOW_DLL)
PRIVATE_BUILDS = (QHD_DLL, QHD_FONTS_DLL, *RELAY_BUILDS)
RC1_DLL = "b0c824538ad9d0e0fe14383cba0110f782832529838511e194c7bb211d19a375"
RC2_DLL = "2dc5cf3c03edbb05d88c81a92d141b889e926d7a1666536502ee53dadea73dd9"
# RC 5 to RC 7 ship this same RC 4 plugin.
RC4_DLL = "3f0164c0b5d8483df49e72fa85a86ea00915664228dbb8c7676a4fe4b759e47a"
RC8_DLL = "c4bfaa9b9ad0ea1eb75269afae1e2ec78de8a2273c492f263090930e5833647a"
RC10_DLL = "f1c39a5e4c7112f13ec9128510398f5f8f3633f92f4f45ee22d6fbc55ccb12fc"
RC12_DLL = "21458c9d955d3f536c3ddb948d25369ef7874bcc8da2ce486378405633690a7d"
RC13_DLL = "4c49df5a1c6d743c8a5611815e638971c586a98e1a5cb707bc218e7026890ddf"
RC14_DLL = "fa79998ec99e9c330966186423c6ba12b28f4ff6de5011128856c1d59eb0b6e2"
RC15_DLL = "65e51797f149a65b6bd1af4d6bbf2ce0d21ab6bf0ca5c386e8898ff431f7794e"
RC16_DLL = "38065a55e31c3f6a39631064ef91985d523489dfd689c3d19775b2b96f15ac26"
RC17_DLL = "b9978c59dcc6e7677f2a0ba713c15c18f13e8a2c9d4b303558be0d03be40050e"
# These builds report the text path and the shared loader work separately.
TEXT_BUILDS = (RC2_DLL, RC4_DLL, RC8_DLL, RC10_DLL, RC12_DLL, RC13_DLL, RC14_DLL, RC15_DLL, RC16_DLL, RC17_DLL)
RC_BUILDS = (RC1_DLL, *TEXT_BUILDS)
FULL_PAIRS = {
    FULL14: FULL14_PAIR,
    FULL1232: {
        "ActiveStartupSuite.dll": "361717bf3b843cea0e940fe033c4267bd3361a9f671ce3838148338597847fc1",
        "ActiveStartupSuite.ini": "8cbc8b2402db5076ea5d59b33d4c2a7888b60f72892d9985fe4d6f07f1c45d16",
    },
    FULL1231: {
        "ActiveStartupSuite.dll": "fc7523f30157d5c67afd2513d8caf2f9645ad7ba495b1b5fc0f97062d95cb24c",
        "ActiveStartupSuite.ini": FULL14_PAIR["ActiveStartupSuite.ini"],
    },
}
SLOT = "SPS_Boost_Isolated"
PAIR = ("ActiveStartupSuite.dll", "ActiveStartupSuite.ini")
LOG_NAMES = ("ActiveStartupSuite", "zzzz_TypeMode", "SPSControls", "OpenAnimationReplacer",
             "PGLite", "FasterCellLookup", "SkyPatcher", "Modex", "LoadAccel",
             "ActiveStartupSuite.Loader", "po3_KeywordItemDistributor", "RaceSwapper")
PROCESSES = {"skyrimdiagdumptoolwinui.exe", "modorganizer.exe", "skyrimse.exe", "skse64_loader.exe", "usvfs_proxy_x64.exe",
             "usvfs_proxy_x86.exe", "sseedit.exe", "sseedit64.exe", "pgpatcher.exe", "bodyslide x64.exe"}


class BusyRead(RuntimeError):
    """A transient response to a read-only loading status request."""


def smart_talk_delta(before, after):
    """Only the leading uint64 may differ. Preserve every byte of the quest data."""
    prefix = rb'\{"GlobalHash":(0|[1-9][0-9]{0,19})(?=,"PluginsHash":)'
    a, b = (re.match(prefix, data) for data in (before, after))
    if not a or not b or max(int(a[1]), int(b[1])) >= 1 << 64 or before[a.end():] != after[b.end():]:
        return False
    try:
        cache = json.loads(before)
    except (ValueError, RecursionError):
        return False
    return (set(cache) == {"GlobalHash", "PluginsHash", "QuestTopics"} and
            before.count(b'"GlobalHash"') == 1 and type(cache["PluginsHash"]) is int and
            isinstance(cache["QuestTopics"], dict))


def smart_talk_rebuilt(after, trace, written):
    """The mod replaced a cache of another plugin set. Its log must cover this very write."""
    try:
        cache = json.loads(after)
    except (ValueError, RecursionError):
        return False
    if not (isinstance(cache, dict) and set(cache) == {"GlobalHash", "PluginsHash", "QuestTopics"} and
            type(cache["GlobalHash"]) is type(cache["PluginsHash"]) is int and
            isinstance(cache["QuestTopics"], dict) and cache["QuestTopics"]):
        return False
    times = []
    for step in (rb"No valid cache\. Generating quest topics from scratch\.\.\.",
                 rb"Quest topic cache initialization DONE after [\d.]+ seconds"):
        found = re.findall(rb"(?m)^\[(\d{4}-\d\d-\d\d \d\d:\d\d:\d\d)\] \[info\] " + step, trace)
        if len(found) != 1:
            return False
        times.append(datetime.strptime(found[0].decode(), "%Y-%m-%d %H:%M:%S").timestamp())
    # The log has whole seconds. A later write belongs to somebody else.
    return times[0] <= written < times[1] + 1


def ps(script, *args, data=None):
    cmd = ["powershell.exe", "-NoProfile", "-NonInteractive", "-File", str(script), *map(str, args)]
    # The console code page does not matter, because json.dumps writes only ASCII.
    feed = {} if data is None else {"input": json.dumps(data).encode("ascii")}
    p = subprocess.run(cmd, capture_output=True, timeout=90, **feed)
    if p.returncode:
        # Give the reason, but never surface the lease ID in a traceback.
        reason = next(iter(p.stderr.decode("mbcs", "replace").strip().splitlines()), "")
        for name, value in zip(args, args[1:]):
            if name in ("-LockId", "-Id"):
                reason = reason.replace(str(value), "<lease>")
        raise RuntimeError(f"{script.name} {args[0]} failed ({p.returncode}) {reason[:200]}".rstrip())
    return json.loads(p.stdout)


def protect(blob, decrypt=False):
    import win32crypt
    if decrypt:
        return win32crypt.CryptUnprotectData(blob, None, None, None, 1)[1]
    return win32crypt.CryptProtectData(blob, "Boost QA", None, None, None, 1)


def busy():
    import psutil
    return any((p.info["name"] or "").lower() in PROCESSES for p in psutil.process_iter(["name"]))


def just_started():
    """SKSE creates the game suspended. Until it runs, Windows names no file for it and a probe refuses it."""
    import psutil
    games = [p.info["create_time"] or 0 for p in psutil.process_iter(["name", "create_time"])
             if (p.info["name"] or "").lower() == "skyrimse.exe"]
    return len(games) == 1 and time.time() - games[0] < 10


def clock_ms(s):
    t = datetime.strptime(s, "%H:%M:%S.%f")
    return ((t.hour * 60 + t.minute) * 60 + t.second) * 1000 + t.microsecond // 1000


def elapsed(start, value):
    return (clock_ms(value) - clock_ms(start)) % 86400000


def memory():
    import ctypes as c

    class PerformanceInfo(c.Structure):
        _fields_ = ([("size", c.c_uint32)]
                    + [(name, c.c_size_t) for name in ("committed", "limit", "peak", "physical", "available",
                                                      "cache", "kernel", "paged", "nonpaged", "page_size")]
                    + [("counts", c.c_uint32 * 3)])

    data = PerformanceInfo()
    query = c.WinDLL("psapi", use_last_error=True).GetPerformanceInfo
    query.argtypes = [c.POINTER(PerformanceInfo), c.c_uint32]
    if not query(c.byref(data), c.sizeof(data)):
        raise c.WinError(c.get_last_error())
    return dict(headroom=(data.limit - data.committed) * data.page_size,
                available=data.available * data.page_size)


def background():
    """Use the same Windows CPU counters and three-second window as the Full trials."""
    skip = sorted({s.removesuffix(".exe") for s in PROCESSES} | {"idle", "system"})
    script = """
    $ErrorActionPreference = 'Stop'
    $skip = @(%s)
    $before = @{}
    foreach ($p in Get-Process) {
        try { $before[$p.Id] = $p.TotalProcessorTime.TotalSeconds } catch {}
    }
    $clock = [Diagnostics.Stopwatch]::StartNew()
    Start-Sleep -Milliseconds 3000
    $total = 0.0
    foreach ($p in Get-Process) {
        if ($p.Name -in $skip -or !$before.ContainsKey($p.Id)) { continue }
        try { $total += [Math]::Max(0.0, $p.TotalProcessorTime.TotalSeconds - $before[$p.Id]) } catch {}
    }
    [Math]::Round($total / $clock.Elapsed.TotalSeconds, 4) | ConvertTo-Json
    """ % ",".join(repr(s) for s in skip)
    return json.loads(subprocess.check_output(
        ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", script], timeout=30))


def launch_background(diagnostic, plan):
    # The stock control and full OAR comparison can also outlast the
    # observer under heavy load. Check at launch, after taking the backup.
    if (diagnostic and plan.get("name_scan") not in ("off", "on", "audit")
            and plan.get("mode") not in RDF_FULL):
        return background()
    # Reuse the same isolated preparation during a short burst of background work.
    # A sample takes at least three seconds. Do not extend the formal trial window.
    deadline = time.monotonic() + 600
    for _ in range(180 if diagnostic else 20):
        load = background()
        if 0 <= load <= 2:
            return load
        if time.monotonic() >= deadline:
            break
    raise ValueError("Background CPU high, defer this launch")


def quiet_window(diagnostic, sample):
    # The process snapshot can miss short-lived compilers, protected processes
    # and disk activity in the kernel. No game or MO2 process exists yet.
    limit = 2.5 if diagnostic else 1.5
    recent = []
    for index in range(240):
        recent = (recent + [sample()])[-4:]
        if len(recent) == 4 and max(recent) <= limit + 0.5 and sum(recent) <= 4*limit:
            return {"limit": limit, "samples": index+1, "last": recent}
        if index % 40 == 39:
            print("Waiting for idle CPU", index+1, recent, flush=True)
    raise ValueError("Sustained background load, no MO2 launch")


def stock_tree(root):
    """Compare the physical game tree before launch and after RootBuilder cleanup."""
    require(exact(root).is_dir(), "Missing Stock Game")
    def entry(path):
        diagnostics.regular(path)
        key = path.relative_to(root).as_posix()
        if path.is_dir():
            return key, None
        stat = path.stat()
        # Avoid priming the game archives and plugin records before timing.
        digest = None if path.suffix.lower() in (".bsa", ".esm", ".esp", ".esl") else sha(path)
        return key, [stat.st_size, stat.st_mtime_ns, digest]
    return fingerprint(dict(diagnostics.each(entry, root.rglob("*"))))


def dirs_id(path):
    return exact(path).stat().st_ino


def suite_name(profile):
    names = [r[1:] for r in (profile / "modlist.txt").read_text(encoding="utf-8-sig").splitlines()
             if r.startswith("+") and r[1:] in (BASE, *FULL_PAIRS)]
    require(len(names) == 1, "Expected exactly one supported installed suite")
    return names[0]


def managers():
    """MO2 builds accepted on the live installation: the released ones and the tested personal ones."""
    tested = HERE.parents[2] / "verification/mo2native"
    released = release_trials()
    return (released["ModOrganizer.exe"], *load_earlier(released)[0]["ModOrganizer.exe"], read(tested / "readahead.json")["identity"]["built_sha256"],
            read(tested / "firstrun.json")["final_sha256"], read(tested / "remember.json")["final_sha256"])


def provider(profile, root, name):
    mods = (profile / "modlist.txt").read_text(encoding="utf-8-sig").splitlines()
    require(all(Path(m[1:]).name == m[1:] and m[1:] not in ("", ".", "..") for m in mods if m.startswith("+")),
            "Invalid active mod")
    winners = [root / "overwrite"] + [root / "mods" / m[1:] for m in mods if m.startswith("+")]
    winners.append(root / "Stock Game/Data")
    for n in PAIR:
        paths = [base.name for base in winners if (base / "SKSE/Plugins" / n).exists()]
        require(paths == ([] if name is None else [name]), "Unexpected suite providers")
    return {} if name is None else {f: sha(exact(root / "mods" / name / "SKSE/Plugins" / f)) for f in PAIR}


def without_modex(data):
    name = b"Modex - A Mod Explorer Menu (AddItemMenu)"
    rows = data.splitlines(keepends=True)
    matches = [i for i, s in enumerate(rows) if s.rstrip(b"\r\n")[1:].strip().lower() == name.lower()]
    require(len(matches) == 1 and rows[matches[0]].rstrip(b"\r\n") == b"+" + name, "Expected one active Modex")
    rows[matches[0]] = b"-" + rows[matches[0]][1:]
    return b"".join(rows)


def stock_rdf_order(data, mode=None):
    rows = data.splitlines(keepends=True)
    names = [s.rstrip(b"\r\n") for s in rows]
    fix = ("+" + RDF_FIX).encode()
    base = ("+" + RDF).encode()
    if mode in RDF_FULL:
        # These runs must start from an already stock profile. A clone-only
        # toggle belongs to the earlier diagnostic comparisons.
        normalized = [line.strip().lower() for line in names]
        require(names.count(base) == normalized.count(base.lower()) == 1
                and normalized.count(b"-" + fix[1:].lower()) <= 1 and fix.lower() not in normalized
                and b"-" + base[1:].lower() not in normalized, "Unexpected stock RDF layout")
        return data
    require(names.count(fix) == names.count(base) == 1 and names.index(fix) < names.index(base)
            and b"-" + fix[1:] not in names, "Unexpected RDF layout")
    index = names.index(fix)
    rows[index] = b"-" + rows[index][1:]
    return b"".join(rows)


def verify_rdf(root, profile, mode=None):
    if mode not in RDF_FULL:
        # Only the old comparisons intentionally toggle an existing provider.
        mod = exact(root / "mods" / RDF_FIX)
        require({f.relative_to(mod).as_posix() for f in mod.rglob("*") if f.is_file()} ==
                {"meta.ini", "SKSE/Plugins/RaceSwapper.dll", "SKSE/Plugins/RaceSwapper.pdb"}, "RDF fix contents")
    rows = (profile / "modlist.txt").read_text(encoding="utf-8-sig").splitlines()
    sources = [root / "overwrite", *(root / "mods" / r[1:] for r in rows if r.startswith("+")),
               root / "Stock Game/Data"]
    winner = next(p / "SKSE/Plugins/RaceSwapper.dll" for p in sources
                  if (p / "SKSE/Plugins/RaceSwapper.dll").is_file())
    require(winner == root / "mods" / RDF / "SKSE/Plugins/RaceSwapper.dll", "RDF winner")
    return sha(exact(winner))


def check_probe(text, mode):
    lines = [line.split("RDF_PROBE ", 1)[1] for line in text.splitlines() if "RDF_PROBE " in line]
    if mode == "rdf-installed":
        require(lines == ["skipped=no_unique_expression"] and "RDF_RESULT" not in text,
                "Unexpected RDF activation with private fix")
        return {"skipped": True}
    audit = mode in RDF_AUDITS
    require(mode in (*RDF_AUDITS, *RDF_ACCEL) and lines == [f"installed=1 audit={str(audit).lower()}"],
            "Missing RDF activation")
    matches = re.findall(r"RDF_RESULT calls=(\d+) hits=(\d+) released=(\d+) missing=(\d+) empty=(\d+) "
                         r"other=(\d+) different=(\d+) invalid=(\d+) paths=([a-f0-9]{16}) decisions=([a-f0-9]{16})\b",
                         text)
    require(len(matches) == 1, "Missing or duplicate RDF results")
    calls, hits, released, missing, empty, other, different, invalid = map(int, matches[0][:8])
    require(calls > missing + empty and not (other or different or invalid) and
            hits == released == (0 if audit else calls - missing - empty), "RDF comparison failed")
    return dict(calls=calls, missing=missing, empty=empty, paths=matches[0][8], decisions=matches[0][9])


def archive_options(scan):
    require(scan is None or scan in ARCHIVE_SCANS, "Unknown BSA trial")
    return ((b"ReadPages=1\r\n" if scan in ("read", "both") else b"") +
            (b"EmbeddedHeaders=1\r\n" if scan in ("embedded", "both") else b""))


def check_archives(text, enabled, archive_scan=None):
    archive_options(archive_scan)
    embedded = [l.split("BSA_EMBEDDED ", 1)[1] for l in text.splitlines() if "BSA_EMBEDDED " in l]
    require(len(embedded) == int(archive_scan in ("embedded", "both")) and (enabled or not archive_scan),
            "Unrequested or missing embedded BSA trial")
    reads = [l.split("BSA_READ ", 1)[1] for l in text.splitlines() if "BSA_READ " in l]
    require(len(reads) == int(archive_scan in ("read", "both")),
            "Unrequested or missing BSA reads")
    lines = [l.split("BSA_PREFETCH ", 1)[1] for l in text.splitlines() if "BSA_PREFETCH " in l]
    if not enabled:
        require(not lines and "BSA_RESULT " not in text, "Archive trial was not disabled")
        return {"enabled": False}
    results = [l.split("BSA_RESULT ", 1)[1] for l in text.splitlines() if "BSA_RESULT " in l]
    require(lines == ["submitted=1"] and len(results) == 1 and text.index("BSA_PREFETCH ") < text.index("BSA_RESULT "),
            "Archive prefetch did not finish")
    match = re.fullmatch(r"visible=(\d+) matched=(\d+) parsed=(\d+) skipped=(\d+) "
                         r"tables=(\d+) hints=(\d+) ms=(\d+) cancelled=false error=false( complete=true)?", results[0])
    require(match and (not archive_scan or match[8]), "Missing or incomplete BSA result")
    visible, matched, parsed, skipped, tables, hints, ms = map(int, match.groups()[:7])
    require(0 < parsed <= matched <= visible <= 16384 and matched == parsed + skipped and
            tables > 0 and hints > 0 and hints + tables <= 210000 and ms <= 20000, "Archive prefetch counts")
    result = dict(enabled=True, visible=visible, matched=matched, parsed=parsed, skipped=skipped,
                  tables=tables, hints=hints, ms=ms)
    if match[8]:
        result["complete"] = True
    if embedded:
        match = re.fullmatch(r"archives=(\d+) entries=(\d+) hints=(\d+) tables=(\d+)", embedded[0])
        require(match and text.index("BSA_PREFETCH ") < text.index("BSA_EMBEDDED ") < text.index("BSA_RESULT "),
                "Invalid BSA embedded run")
        extra, entries, pages, headers = map(int, match.groups())
        require(0 < extra <= parsed and extra <= entries <= extra * 2_000_000 and
                0 < pages <= min(hints, 2 * entries) and extra <= headers <= tables,
                "BSA embedded header coverage")
        result.update(embedded=extra, embedded_entries=entries, embedded_hints=pages, embedded_tables=headers)
    if reads:
        match = re.fullmatch(r"pages=(\d+) bytes=(\d+) us=(\d+) priority=5 failed=false", reads[0])
        require(match and text.index("BSA_PREFETCH ") < text.index("BSA_READ ") < text.index("BSA_RESULT "),
                "Invalid BSA read outcome")
        count, size, us = map(int, match.groups())
        require(count == hints and count * 4096 - min(parsed, count) * 4095 <= size <= count * 4096 and
                0 <= us < 4_000_000 and us <= (ms + 32) * 1000 and
                (count < 4096 or us <= count * 100), "BSA read coverage changed")
        result.update(read_pages=count, read_bytes=size, read_us=us, memory_priority=5)
    return result


def verify_archive_coverage(current, baseline):
    """Subtract only the separately accounted embedded subset from this run."""
    extra = current.get("embedded", 0)
    require(current.get("complete") and baseline.get("complete") and
            not baseline.get("embedded") and not baseline.get("read_pages") and
            current["visible"] == baseline["visible"] and current["matched"] == baseline["matched"] and
            current["parsed"] == baseline["parsed"] + extra and
            current["skipped"] == baseline["skipped"] - extra and
            current["tables"] == baseline["tables"] + current.get("embedded_tables", 0) and
            current["hints"] == baseline["hints"] + current.get("embedded_hints", 0),
            "BSA work differs from stock audit")


def name_signature(mode, archive_scan=None, cell_scan=False, pg_rules=False, image_prep=False, menu_faces=False, live_walk=False):
    import hashlib
    base = (HERE.parent / "Universal.ini").read_bytes()
    require(hashlib.sha256(base).hexdigest() == INSTALLED[PAIR[1]], "Full settings changed")
    settings = base + ARC_INI + archive_options(archive_scan) + RDF_INI
    if mode is not None:
        settings += oar_names.options(mode, "rdf-full")
    if cell_scan:
        settings += oar_names.cell_options(mode, "rdf-full")
    if pg_rules:
        settings += oar_names.pg_options(mode, "rdf-full", cell_scan)
    if image_prep:
        settings += oar_names.image_options(mode, "rdf-full", pg_rules)
    if menu_faces:
        settings += oar_names.face_options(mode, "rdf-full", image_prep)
    if live_walk:
        settings += oar_names.walk_options(mode, "rdf-full", menu_faces)
    return hashlib.sha256(settings).hexdigest()


def was_restored(folder, comparison=None):
    # A retained trial is usable only in the live comparison which restored
    # it. All later/offline verification requires the actual release record.
    return ((folder / "released.json").is_file() or
            (comparison is not None and comparison.restored(folder)))


def verify_full_menu(d, previous, mode, *, name_audit=False, comparison=None):
    """Only use a restored menu diagnostic on the same stock inputs and binary."""
    from .series import asset_signature
    plan, known = read(d / "plan.json"), read(previous / "plan.json")
    layout = read(d / "layout.json")
    stock = read(d / "stock.json")["hash"]
    pid = read(previous / "session.json")["gameProcessId"]
    restored = read(previous / "restored.json")
    legacy_rdf = (mode == "rdf-full-audit" and "classification" not in known
                  and (d / "diagnostic.json").is_file() and (d / "released.json").is_file())
    if name_audit:
        require(mode == "rdf-full" and plan.get("name_scan") in ("off", "on")
                and known.get("name_scan") == "audit" and plan.get("name_reference") == previous.name
                and known.get("archive_scan") == plan.get("archive_scan")
                and bool(known.get("cell_scan")) == bool(plan.get("cell_scan"))
                and bool(known.get("pg_rules")) == bool(plan.get("pg_rules"))
                and bool(known.get("live_walk")) == bool(plan.get("live_walk"))
                and bool(known.get("menu_faces")) == bool(plan.get("menu_faces"))
                and bool(known.get("image_prep")) == bool(plan.get("image_prep"))
                and known["suite"][PAIR[1]] == name_signature("audit", known.get("archive_scan"), known.get("cell_scan"), known.get("pg_rules"), known.get("image_prep"), known.get("menu_faces"), known.get("live_walk"))
                and plan["suite"][PAIR[1]] == name_signature(plan["name_scan"], plan.get("archive_scan"), plan.get("cell_scan"), plan.get("pg_rules"), plan.get("image_prep"), plan.get("menu_faces"), plan.get("live_walk")),
                "OAR audit settings changed")
    require(plan["mode"] == "rdf-full" and known["mode"] == mode and mode in RDF_FULL
            and known["suite"][PAIR[0]] == plan["suite"][PAIR[0]]
            and (mode != "rdf-full" or name_audit or known["suite"] == plan["suite"])
            and (mode != "rdf-full" or known.get("classification") == plan.get("classification"))
            and known["pair"] == plan["pair"] and read(previous / "layout.json") == layout
            and known["fingerprint"] == plan["fingerprint"] == fingerprint(layout)
            and layout["plugins"]["raceswapper.dll"] == stock == read(previous / "stock.json")["hash"]
            and read(previous / "race-winner.json") == {"pid": pid, "sha256": stock}
            and read(previous / "winner.json") == known["suite"]
            and read(previous / "checked.json")["menu_only"] and (previous / "diagnostic.json").is_file()
            and was_restored(previous, comparison) and not read(previous / "crashes.json")
            and not restored["changed"] and not restored["added"]
            and read(previous / "saves-before.json")["files"] == read(previous / "saves-restored.json")["files"]
            and read(previous / "exit.json") == {"pid": pid, "code": 0}
            and asset_signature(previous, legacy_rdf=legacy_rdf) == asset_signature(d, legacy_rdf=legacy_rdf),
            "Stock Full evidence mismatch")
    log = (previous / "logs/ActiveStartupSuite.log").read_text(encoding="utf-8-sig")
    result = check_probe(log, mode)
    require(check_archives(log, True, known.get("archive_scan")) == read(previous / "archive-result.json")
            and result == read(previous / "rdf-result.json") == read(d / "rdf-reference.json")["expected"],
            "Stock Full audit mismatch")
    if mode == "rdf-full" and plan.get("name_scan"):
        name_mode = "audit" if name_audit else plan["name_scan"]
        require(known.get("name_scan") == name_mode and
                oar_names.replay(previous, name_mode) == read(previous / "name-result.json"),
                "Wrong or incomplete OAR name trial")
    if mode == "rdf-full":
        require(read(previous / "rdf-reference.json") == read(d / "rdf-reference.json"),
                "Stock Full reference mismatch")
    return result


def verify_stock_load(d, prior, comparison=None):
    # A load comparison is permitted only after the same build has passed
    # the stock menu comparison and full restoration, including the audit.
    require(prior is not None and re.fullmatch(r"T[0-9]{3}", prior), "Stock menu check required")
    previous = exact(RUNS / prior)
    plan, known = read(d / "plan.json"), read(previous / "plan.json")
    if plan["mode"] == "rdf-full":
        return verify_full_menu(d, previous, "rdf-full", comparison=comparison)
    paired = ((known["mode"] == "rdf-probe" and plan["mode"] in ("rdf-probe", "rdf-audit")) or
              (known["mode"] == plan["mode"] == "rdf-archive" and known["suite"] == plan["suite"]))
    require(paired and
            known["suite"][PAIR[0]] == plan["suite"][PAIR[0]] and known["pair"] == plan["pair"] and
            read(previous / "checked.json")["menu_only"] and (previous / "diagnostic.json").is_file() and
            (previous / "released.json").is_file() and (previous / "saves-restored.json").is_file() and
            not read(previous / "crashes.json") and read(previous / "stock.json") == read(d / "stock.json") and
            read(previous / "layout.json") == read(d / "layout.json"), "Stock menu evidence mismatch")
    suite = (previous / "logs/ActiveStartupSuite.log").read_text(encoding="utf-8-sig")
    if known["mode"] == "rdf-archive":
        require(check_archives(suite, True) == read(previous / "archive-result.json") and
                read(previous / "exit.json") == {"pid": read(previous / "session.json")["gameProcessId"], "code": 0},
                "Combined archive evidence mismatch")
    result = check_probe(suite, known["mode"])
    require(result == read(previous / "rdf-reference.json")["expected"] == read(previous / "rdf-result.json"),
            "Prior RDF audit mismatch")
    return result


def without_adapters(data, names=ADAPTERS):
    # Only the verified canonical INI is eligible. Keep the game and archive
    # settings unchanged and never modify a plugin, profile or live INI here.
    for name in names:
        pattern = rb"(?im)^\[" + name.encode("ascii") + rb"\]\r?$"
        require(len(re.findall(pattern, data)) == 1, "Adapter section missing or duplicated")
        data, n = re.subn(rb"(?m)^(\[" + name.encode("ascii") + rb"\]\r?\nEnabled=)1(?=\r?$)",
                          rb"\g<1>0", data)
        require(n == 1, "Adapter section setting changed")
    return data


def verify_no_adapters(suite, metrics):
    require(re.findall(r"SUITE_INIT1 disabled=0 pid=\d+ modules=(\d+)\b", suite) == ["12"] and
            not re.search(r"\] (?:CNO_|KID_|QUERY_|FCL_|OAR_|RDF_|StartupForms\b|WHEELER_)", suite) and
            metrics["kid"]["count"] == 5786 and metrics["fcl"]["data_loaded"],
            "Adapter baseline mismatch")


# This PC's Test 7 Full configuration. The supported runtime and three native
# paths are specific to this profile, not requirements for older releases.
FULL_RESULTS = {
    "ActiveStartup": r"Schedule1 .*fast=1 armed=1 .*error=0 started=1 done=1",
    "ToolhelpFast": r"THFAST_DATA1 .*armed=1 .*cached=[1-9]",
    "ChildWalk": r"CHILDEND1 [1-9]\d* [1-9]",
    "Placement": r"Placement1 .*fast=1 .*err=0\b",
    "InitWait": r"InitWait1 .*fast=1 guard=1 .*errors=0\b",
    "D3DCache": r"D3DEND1 .*hits=[1-9]\d* .*failed=0 .*rejected=0\b",
    "FontCache": r"FONTEND1 .*armed=1 error=0 audit=0 fontsHit=[1-9]",
    "VMSync": r"VMSYNC_DATA1 .*armed=1 .*submitted=[1-9]\d* .*addFailed=0\b",
    "IniCache": r"IniLearn1 .*learned=[1-9]\d* .*used=[1-9]\d* different=0\b",
    "KidIndex": r"KID_INDEX installed=true audit=false\b",
    "CompassWait": r"CNO_DONE skipped_waits=[1-9]\d* disable=0\b",
    "KidTrial": r"KID_DONE .*missed=0 fallback=0 disable=0\b",
    "FclCompletion": r"FCL_DONE .*joined=1 disable=0\b",
    "WheelerPixels": r"PIXEND1 false 0\b",
    "AsyncGraphics": r"GRAPHICS_END queued=([1-9]\d*) compiled=\1 failed=0\b",
    "ArchivePrefetch": r"BSA_RESULT .*parsed=[1-9]\d* .*cancelled=false error=false complete=true\b",
    "RaceModelProbe": r"RDF_RESULT calls=[1-9]",
    "OarNameScan": r"OAR_NAMES_RESULT .*fallback=0 different=0 other=0 disable=0\b",
    "ModexCells": r"MODEX_CELL_RESULT .*different=0 other=0 disable=0\b",
    "PgRules": r"PG_RULE_RESULT .*different=0 (?:passed=\d+|other=0) disable=0\b",  # Up to core 1.2.3.11 it was other=0.
    "Images": r"IMAGE_RESULT ready=1 other=0 disable=0\b",
    "MenuFaces": r"MENU_FACE_RESULT ready=1 .*different=0 .*other=0 disable=0\b",
    "LiveWalk": r"LIVE_WALK_RESULT .*different=0 failed=0 restored=1\b",
    "SkyPatcherForms": r"StartupForms idle:",
    "OarProjects": r"OAR_PROJECTS skipped=absent_or_unsupported\b",
    "OarBatch": r"OAR_DISCOVERY skipped=absent_or_unsupported\b",
}


def loader_window_result(suite):
    """Check the selected thread and both OAR sample streams on the personal Full machine."""
    def fields(label):
        matches = re.findall(rf"\] {label} (.*)", suite)
        require(len(matches) == 1, "Missing or duplicate " + label)
        pairs = re.findall(r"(\w+)=(\d+)\b", matches[0])
        require(len(pairs) == len(dict(pairs)), "Duplicate field " + label)
        return {k: int(v) for k, v in pairs}

    window, worker, place = map(fields, ("LoaderWindow1", "Schedule1", "Placement1"))
    init = fields("SUITE_INIT1")
    old, new = window["earlier"], window["recent"]
    chosen = new if window["newidle"] - window["oldidle"] > window["newidle"] // 50 else old
    require(max(old, new) < 16 and window["newidle"] > 0 and
            0 < window["pid"] == worker["pid"] == place["pid"] == init["pid"] and
            0 < window["tid"] == worker["tid"] == place["tid"] != place["main"] and
            0 < worker["main"] == place["main"] and worker["before"] == worker["after"] == 15 and
            worker["timing"] == worker["done"] == 1 and worker["error"] == place["workererr"] == 0 and
            worker["choice"] == window["selected"] == place["second"] == place["loadercpu"] == chosen and
            place["before"] == place["restored"] == place["workerbefore"] == 65535 and
            place["workertarget"] == place["duringworker"] == place["loadermask"] == 1 << chosen,
            "Unexpected loader placement or priority")
    total, large = map(fields, ("OAR_REFRESH_RESULT", "OAR_REFRESH_LONG"))
    require(total["visits"] == 10174411 and total["eligible"] <= total["visits"] and
            total["different"] == total["other"] == total["disable"] == 0 and
            large["supported"] == 1, "Unexpected OAR refresh result")

    def samples(count):
        require(count >= 4096, "Incomplete OAR visits")
        return 4096 + (count - 4096) // 256

    require(large["checked"] == samples(large["eligible"]) and
            total["checked"] == large["checked"] + samples(total["eligible"] - large["eligible"]),
            "Incomplete OAR comparisons")


def full_profile_result(suite, loader, *, dll=None):
    """Check each outcome once, including the loader's separate DataLoader report."""
    if dll in TEXT_BUILDS:
        from .compat import loader_decisions, text_decisions
        require(not text_decisions(suite), "Unexpected alternative path in the specialized Full fixture")
        require(all(row.startswith("active ") for row in loader_decisions(loader).values()),
                "Incomplete Full loader evidence")
    lines = re.findall(r"\] \[(?:I|W)\] (.+)", suite)
    require(sum(bool(re.match(r"SUITE_INIT1 disabled=0 pid=\d+ modules=27\b", s)) for s in lines) == 1,
            "Expected all 27 Full settings")
    for name, pattern in FULL_RESULTS.items():
        prefix = pattern.split(" ", 1)[0] + " "
        matches = [s for s in lines if s.startswith(prefix)]
        require(len(matches) == 1 and re.match(pattern, matches[0]), "Missing or invalid Full result " + name)
    mapped = re.findall(r"\[PluginFileMap\] SUMMARY (.+)", loader)
    require(len(mapped) == 1 and re.match(r"at kDataLoaded: on, files mapped [1-9]", mapped[0])
            and "MISMATCHES 0, pageErrors 0, iatTamper 0," in mapped[0], "Invalid Full result DataLoader")
    if dll == QHD_WINDOW_DLL:
        loader_window_result(suite)
    if dll in RC_BUILDS:
        require("LoaderWindow1" not in suite, "Unexpected experimental loader window")


def menu_route_result(log, *, relay_build=False):
    """Verify the exact mapped-font requests used by this Full profile."""
    owners = re.findall(r"\[(\d+ *)\] \[I\] SUITE_INIT1 ", log)
    require(len(owners) == 1, "Unknown menu font owner")
    prefix = f"[{owners[0]}] [I] "
    start = prefix + f"MENU_FACES installed=1 audit=false tid={owners[0].rstrip()}"
    routes = ("MENU_FACE_ROUTE local=1 restored=1 relay=0",
              "MENU_FACE_ROUTE local=0 restored=1 relay=1") if relay_build else ("MENU_FACE_ROUTE local=1 restored=1",)
    end = (prefix + "MENU_FACE_RESULT ready=1 visits=16 eligible=7 used=6 checked=1 different=0 "
           "glyphs=49517 mask=127 sequence=b36633e703a80ad7 other=0 disable=0")
    lines = [s for s in log.splitlines() if re.search(r"\] MENU_(?:FACES|FACE_ROUTE|FACE_RESULT) ", s)]
    require(len(lines) == 3 and lines[0].endswith(start) and any(lines[1].endswith(prefix + r) for r in routes)
            and lines[2].endswith(end) and "] MENU_FACE_STORAGE " not in log,
            "Unverified menu font inputs, acceleration or restoration")


def image_result(log, audit, *, dll=None, display="2560x1440"):
    """Check native 4K decoding separately from the optional downscale to QHD."""
    from .compat import decisions, ROUTES, text_decisions
    if dll in TEXT_BUILDS:
        require(not text_decisions(log), "Unexpected text path in the Full image comparison")
    if dll in (QHD_FONTS_DLL, *RELAY_BUILDS, *RC_BUILDS) or "] MENU_FACE_ROUTE " in log:
        menu_route_result(log, relay_build=dll in (*RELAY_BUILDS, *RC_BUILDS))
    rows = decisions(log)
    require(rows.keys() == ROUTES.keys(), "Missing compatibility evidence")
    for name, row in rows.items():
        verifying = audit and name in ("PhotoMode", "Wheeler")
        require(row["state"] == ("verified" if verifying else "active") and row["checked"]
                and row["reason"] == ("audit" if verifying else "applied"), "Inactive route " + name)
    require(display in ("2560x1440", "3840x2160"), "Unsupported image trial resolution")
    counts = ("21", "0") if audit else ("1", "20")
    resize = ("1", *counts) if display == "2560x1440" else ("0", "0", "0")
    actual = re.findall(r"\] PHOTO_RESIZE installed=([01]) native=0 checked=(\d+) used=(\d+) "
                        r"different=0 disable=0\b", log)
    require(log.count("] PHOTO_RESIZE ") == 1 and actual == [resize]
            and log.count("] IMAGE_RESULT ") == 1 and "] IMAGE_RESULT ready=1 other=0 disable=0" in log,
            "Unexpected resize for " + display)
    sequence = re.findall(r"\] IMAGE_COUNTS part=photos native=0 eligible=21 used=(\d+) checked=(\d+) "
                          r"different=0 pixels=174182400 sequence=([0-9a-f]{16})\b", log)
    require(len(sequence) == 1 and sequence[0][:2] == counts[::-1]
            and (rows["PhotoMode"]["checked"], rows["PhotoMode"]["used"]) == tuple(map(int, counts)),
            "Unverified Photo Mode input")
    icons = re.findall(r"\] IMAGE_COUNTS part=icons native=0 eligible=1890 used=(\d+) checked=(\d+) "
                       r"different=0 pixels=495516176 sequence=0675fff2623dba83\b", log)
    require(log.count("] IMAGE_COUNTS ") == 2 and icons == ([("0", "1890")] if audit else [("1829", "61")])
            and (rows["Wheeler"]["used"], rows["Wheeler"]["checked"]) == tuple(map(int, icons[0])),
            "Unverified Wheeler icons")
    return dict(sequence=sequence[0][2], images={k: row["image"] for k, row in rows.items()})


def audited_images(prior, display):
    """Hold a restored image audit to the same rules as the trial that relies on it."""
    from .series import display_mode
    dll = read(prior / "winner.json")[PAIR[0]]
    log = (prior / "logs/ActiveStartupSuite.log").read_text("utf-8-sig")
    full_profile_result(log, (prior / "logs/ActiveStartupSuite.Loader.log").read_text("utf-8-sig"), dll=dll)
    require(display_mode(prior) == display, "Image audit resolution changed")
    return image_result(log, True, dll=dll, display=display)


def supported_install(base, suite):
    expected = INSTALLED if base == BASE else FULL_PAIRS[base]
    return suite == expected or (base == FULL1232 and any(
        suite == (expected | {PAIR[0]: dll}) for dll in PRIVATE_BUILDS))


def prepare_overlay(dest, source, candidate, mode, name_scan=None, archive_scan=None, cell_scan=False, pg_rules=False, image_prep=False, menu_faces=False, live_walk=False):
    require(archive_scan is None or (archive_scan in ARCHIVE_SCANS and mode == "rdf-full"), "BSA reads need stock Full")
    require(mode in MODES, "Unknown mode")
    require(bool(candidate) == (mode in (NO_ADAPTERS, "candidate", "rdf-installed", *RDF_STOCK_MODES, *FULL_ARCHIVE, *IMAGE_TRIALS)), "Unexpected build")
    if candidate:
        require(exact(candidate).is_relative_to(BUILD.resolve()), "Build outside project")
        expected = (source / PAIR[1]).read_bytes()
        full_pair = FULL_PAIRS.get(source.parent.parent.name)
        if mode in IMAGE_TRIALS:
            require(source.parent.parent.name == FULL1232 and supported_install(FULL1232, {n: sha(source / n) for n in PAIR})
                    and not any((name_scan, archive_scan, cell_scan, pg_rules, image_prep, menu_faces, live_walk)),
                    "Image trials require the original Test 7 settings")
        elif full_pair:
            require(mode in RDF_FULL and all(sha(source / n) == full_pair[n] for n in PAIR),
                    "Unsupported Full source or mode")
            # A live Full INI already includes every overlay section. Start
            # from the pinned base to avoid appending those sections twice.
            base_ini = HERE.parent / "Universal.ini"
            require(sha(base_ini) == INSTALLED[PAIR[1]], "Full settings changed")
            expected = base_ini.read_bytes()
        if mode in ARCHIVE_MODES:
            expected += ARC_INI + RDF_INI
        elif mode in RDF_TRIAL:
            expected += RDF_INI
        supplied = (candidate / PAIR[1]).read_bytes()
        # A Test 6 build now ships the full INI. Reconstruct the audit base
        # before applying individual switches, just as for a live Full source.
        if supplied != expected:
            require((mode == "rdf-full-audit" or (mode == "rdf-full" and live_walk)) and
                    sha(candidate / PAIR[1]) == FULL_PAIRS[FULL1231][PAIR[1]] and
                    supplied == (HERE.parent / "Test6.ini").read_bytes(), "Candidate INI drift")
    dest.mkdir(parents=True)
    if mode == "release-off":
        return {}
    for name in PAIR:
        copy_file((candidate or source) / name, dest / name)
    ini = dest / PAIR[1]
    if candidate and supplied != expected:
        ini.write_bytes(expected)
    data = ini.read_bytes()
    if mode == "image-audit":
        updated, count = re.subn(rb"(?m)(^\[Images\]\r?\nEnabled=1\r?\nAudit=)0(?=\r?$)", rb"\g<1>1", data)
        require(count == 1, "Unexpected Images section")
        ini.write_bytes(updated)
    if mode == NO_ADAPTERS:
        ini.write_bytes(without_adapters(data))
    if mode in oar_length.MODES:
        ini.write_bytes(without_adapters(data, ("OarProjects", "OarBatch")) + oar_length.options(mode))
    if mode == "archive-off":
        ini.write_bytes(data.replace(ARC_INI, ARC_INI.replace(b"Enabled=1", b"Enabled=0")))
    if mode in RDF_AUDITS:
        ini.write_bytes(data[:-len(RDF_INI)] + RDF_INI.replace(b"Audit=0", b"Audit=1"))
    if mode == "no-discovery":
        require(len(re.findall(rb"(?m)^DiscoverRoots=1\r?$", data)) == 1, "Discovery setting drift")
        ini.write_bytes(re.sub(rb"(?m)^DiscoverRoots=1(?=\r?$)", b"DiscoverRoots=0", data))
    if archive_scan:
        require(data.count(ARC_INI) == 1 and b"ReadPages" not in data and b"EmbeddedHeaders" not in data,
                "Archive read setting drift")
        ini.write_bytes(data.replace(ARC_INI, ARC_INI + archive_options(archive_scan)))
    if name_scan is not None:
        ini.write_bytes(ini.read_bytes() + oar_names.options(name_scan, mode))
    if cell_scan:
        ini.write_bytes(ini.read_bytes() + oar_names.cell_options(name_scan, mode))
    if pg_rules:
        ini.write_bytes(ini.read_bytes() + oar_names.pg_options(name_scan, mode, cell_scan))
    if image_prep:
        ini.write_bytes(ini.read_bytes() + oar_names.image_options(name_scan, mode, pg_rules))
    if menu_faces:
        ini.write_bytes(ini.read_bytes() + oar_names.face_options(name_scan, mode, image_prep))
    if live_walk:
        ini.write_bytes(ini.read_bytes() + oar_names.walk_options(name_scan, mode, menu_faces))
    return {n: sha(dest / n) for n in PAIR}


class Trial:
    comparison = None

    def __init__(self, tag, comparison=None):
        require(re.fullmatch(r"T[0-9]{3}", tag), "Invalid trial ID")
        require(not redirected(Path(os.environ["LOCALAPPDATA"])),
                "AppData is redirected to a private copy. Start this outside the desktop app")
        config = ps(BENCH, "Paths")
        self.tag = tag
        self.d = exact(RUNS / tag)
        self.root = exact(Path(config["mo2_root"]))
        require(self.root.stat().st_dev == BUILD.stat().st_dev, "Recovery needs the same volume")
        self.lock = Path(config["lock"])
        self.original = config["test_profile"]
        self.src = exact(self.root / "profiles" / self.original)
        self.comparison = comparison
        # On interruption the recovery command must still address the same
        # profile. The lease itself is never stored here in clear text.
        profile_tag = comparison.last if comparison else tag
        if (self.d / "comparison.json").exists():
            profile_tag = read(self.d / "comparison.json")["last"]
        require(re.fullmatch(r"T[0-9]{3}", profile_tag) and 0 <= int(profile_tag[1:])-int(tag[1:]) <= 12,
                "Invalid comparison profile")
        self.profile = "Boost QA " + profile_tag
        self.clone = exact(self.src.parent / self.profile)
        self.overlay = exact(self.root / "mods" / self.profile)
        self.ini = self.root / "ModOrganizer.ini"
        self.pair = self.overlay / "SKSE/Plugins"
        self.logs = dict(skse=LOGS, cache=Path(os.environ["LOCALAPPDATA"]) / "SkyrimStartup", mo=self.root / "logs",
                         tullius=self.root / "overwrite/SKSE/Plugins/Tullius Ctd Logs",
                         fg=self.root / "overwrite/UpscalerBasePlugin/Apex Neural Rendering FG/dlssg")
        self.archive = BUILD / "gate2-recovery/diagnostics"
        self.key = self.d / "lease.dpapi"

    @property
    def lease(self):
        return protect(self.key.read_bytes(), True).decode()

    def own(self, idle=True):
        require(not (self.d / "comparison-restored.json").exists(), "Comparison step already restored")
        s = ps(self.lock, "status")
        require(s["locked"] and s["lock"]["id"] == self.lease and
                s["lock"]["profile"] == self.profile, "Lost lease")
        if s["expired"] or s["lock"]["expiresUnix"] < time.time() + 1200:
            require(ps(self.lock, "renew", "-Id", self.lease, "-LeaseMinutes", 60)["renewed"], "Cannot renew")
        if idle:
            require(not busy() and not s["running"], "MO2 in use")
        return s

    def register(self, *changes):
        """Each change is a path and its backup."""
        r = ps(HERE / "support/lock_changes.ps1", "add-changes", "-Lock", self.lock, "-Id", self.lease,
               "-Note", "DPAPI/manifest; never copy directly. python -B -m startup.suite.harness.installed "
               + self.tag + " recover", data=[{"path": str(p), "backup": str(b)} for p, b in changes])
        require(r["added"] == len(changes), "Change not registered")

    def layout(self):
        roots = release_trials()
        backups = read(HERE.parent / "options/originals.json")["files"]
        live = {}
        for n, expected in roots.items():
            trial = sha(exact(self.root / n)).upper()
            original = sha(exact(self.root / "SkyrimStartupBoost.backup-v1" / n)).upper()
            accepted = managers() if n == "ModOrganizer.exe" else (expected,)
            require(trial in accepted and original in backups[n].values(), "Full install or backup drift")
            live[n] = [trial, original]
        base = suite_name(self.src)
        suite = provider(self.src, self.root, base)
        require(supported_install(base, suite), "Different suite baseline")
        enabled = [m[1:] for m in (self.src / "modlist.txt").read_text(encoding="utf-8-sig").splitlines()
                   if m.startswith("+")]
        providers = [self.root / "overwrite", *(self.root / "mods" / n for n in enabled),
                     self.root / "Stock Game/Data"]
        dlls = {}
        for base in providers:
            path = base / "SKSE/Plugins"
            if path.is_dir():
                for file in path.glob("*.dll"):
                    dlls.setdefault(file.name.casefold(), file)
        signatures = {n: sha(exact(p)) for n, p in dlls.items() if n in {
            "openanimationreplacer.dll", "pglite.dll", "skypatcher.dll", "fastercelllookup.dll",
            "po3_keyworditemdistributor.dll", "devbench.dll", "raceswapper.dll"}}
        return dict(roots=live, suite=suite, plugins=signatures, stock_tree=stock_tree(self.root / "Stock Game"),
                    inputs={n: sha(self.src / n) for n in ("modlist.txt", "plugins.txt", "loadorder.txt",
                            "settings.ini", "skyrim.ini", "skyrimprefs.ini", "skyrimcustom.ini")})

    def snapshot(self, action):
        with self.snapshotting(action):
            pass

    @contextlib.contextmanager
    def snapshotting(self, action):
        """Take the snapshot beside the body. Neither may change the installed files."""
        env = dict(os.environ, SPS_HARNESS_MO2=str(self.root), SPS_HARNESS_PROFILE=self.original,
                   SPS_HARNESS_AUDIT=str(BUILD / "beta2/audit.json"))
        process = subprocess.Popen([sys.executable, "-B", "-X", "utf8", HERE / "support/snapshot.py",
                                    action, self.d], env=env)
        try:
            yield
            code = process.wait()
        except BaseException:
            process.kill()  # Nothing may still run when the lock goes back.
            process.wait()
            raise
        require(code == 0, "Snapshot failed: " + action)

    def prepare(self, mode, candidate, reference=None, name_scan=None, name_reference=None, archive_scan=None,
                cell_scan=False, pg_rules=False, image_prep=False, menu_faces=False, live_walk=False,
                *, direct_diagnostics=False, image_display="2560x1440"):
        require(image_display == "2560x1440" or (mode in IMAGE_TRIALS and image_display == "3840x2160"),
                "Unsupported image trial resolution")
        require(not direct_diagnostics or mode == "installed", "Direct diagnostics require the installed profile")
        if live_walk:
            oar_names.walk_options(name_scan, mode, menu_faces)
        if menu_faces:
            oar_names.face_options(name_scan, mode, image_prep)
        if image_prep:
            oar_names.image_options(name_scan, mode, pg_rules)
        if pg_rules:
            oar_names.pg_options(name_scan, mode, cell_scan)
        if cell_scan:
            oar_names.cell_options(name_scan, mode)
        require(archive_scan is None or (archive_scan in ARCHIVE_SCANS and mode == "rdf-full"), "BSA reads need stock Full")
        if name_scan is not None:
            oar_names.options(name_scan, mode)
        require(bool(reference) == (mode in (*RDF_ACCEL, "length-on", "image-trial")), "Specify the corresponding restored audit")
        if mode == "image-trial":
            require(re.fullmatch(r"T[0-9]{3}", reference) and reference < self.tag, "Invalid image audit")
            prior = exact(RUNS / reference)
            require(read(prior / "plan.json")["mode"] == "image-audit" and was_restored(prior)
                    and (prior / "menu-only.json").is_file() and not read(prior / "crashes.json")
                    and read(prior / "winner.json")[PAIR[0]] == sha(candidate / PAIR[0]),
                    "Unverified image audit or different DLL")
            compare = audited_images(prior, image_display)
        elif mode == "length-on":
            require(re.fullmatch(r"T[0-9]{3}", reference), "Invalid length audit")
        elif reference:
            require(re.fullmatch(r"T[0-9]{3}", reference), "Invalid RDF audit")
            prior = exact(RUNS / reference)
            audit_mode = "rdf-full-audit" if mode == "rdf-full" else "rdf-audit"
            require(read(prior / "plan.json")["mode"] == audit_mode and
                    was_restored(prior, self.comparison) and (prior / "diagnostic.json").is_file() and
                    not read(prior / "crashes.json"), "Unverified RDF audit")
            compare = check_probe((prior / "logs/ActiveStartupSuite.log").read_text(encoding="utf-8-sig"),
                                  audit_mode)
            require(compare == read(prior / "rdf-result.json"), "RDF audit evidence mismatch")
        require((name_reference is not None) == (name_scan in ("on", "off")),
                "Specify a separate name scan audit")
        if name_reference is not None:
            require(re.fullmatch(r"T[0-9]{3}", name_reference) and name_reference != reference,
                    "Invalid OAR audit ID")
            prior_names = exact(RUNS / name_reference)
            require(read(prior_names / "plan.json").get("name_scan") == "audit"
                    and bool(read(prior_names / "plan.json").get("cell_scan")) == cell_scan
                    and bool(read(prior_names / "plan.json").get("pg_rules")) == pg_rules
                    and bool(read(prior_names / "plan.json").get("live_walk")) == live_walk
                    and bool(read(prior_names / "plan.json").get("menu_faces")) == menu_faces
                    and bool(read(prior_names / "plan.json").get("image_prep")) == image_prep
                    and oar_names.replay(prior_names, "audit") == read(prior_names / "name-result.json")
                    and was_restored(prior_names, self.comparison) and not read(prior_names / "crashes.json"),
                    "Unverified OAR scan audit")
        require(not busy() and not self.d.exists(), "Busy or trial already exists")
        if self.comparison is not None:
            require(mode in RDF_FULL, "Only Full controls can share a comparison")
            key = self.comparison.begin(self)
        else:
            s = ps(self.lock, "acquire", "-Owner", f"Codex-Boost-{self.tag}-{os.getpid()}",
                   "-Purpose", "Installed Full timing", "-Profile", self.profile, "-LeaseMinutes", 60)
            require(s["acquired"], "Could not acquire")
            key = s["lock"]["id"]
        try:
            self.d.mkdir(parents=True)
            if self.comparison is not None:
                record(self.d / "comparison.json", {"first": self.comparison.tags[0], "last": self.comparison.last,
                                                    "control": self.comparison.controls[0]})
            self.key.write_bytes(protect(key.encode()))
            self.own()
            require(not self.clone.exists() and not self.overlay.exists(), "Existing QA path")
            d = self.d
            (d / "held").mkdir()
            (d / "backup").mkdir()
            layout = self.layout()
            require(self.ini.read_bytes().count(b"selected_profile=@ByteArray(" + self.original.encode() + b")") == 1,
                    "Different source profile")
            cfg_bytes = self.ini.read_bytes()
            require(normal_ini(cfg_bytes, cfg_bytes, self.original, self.profile), "Unsupported MO2 config")
            record(d / "layout.json", layout)
            cfg = d / "backup/config.dpapi"
            cfg.write_bytes(protect(self.ini.read_bytes()))
            require(protect(cfg.read_bytes(), True) == self.ini.read_bytes(), "MO2 backup")
            record(d / "ini.json", stamp(self.ini))
            # The list of the installed files and their copies only read the live folders. The rest here does too.
            with self.snapshotting("before"):
                evidence = save_guard.advance("before", d, self.src / "saves")
                legacy = BUILD / "gate2-recovery/saves"
                if legacy.is_dir() and save_guard.inventory(legacy, evidence["salt"])[0] == evidence["files"]:
                    safe = legacy
                else:
                    safe = RUNS / ("saves-" + fingerprint(sorted(e["sha256"] for e in evidence["files"].values()))[:20])
                backup.safeguard(d, self.src / "saves", safe)
                for f in safe.rglob("*"):
                    if f.is_file():
                        require(f.stat().st_nlink == 1, "Linked private backup")
                record(d / "recovery-saves.json", {"path": str(safe)})
                audit(self.src, d, LOGS)
                base = suite_name(self.src)
                profile_copy(self.src, d / "profile", base, self.profile, INDOOR, SLOT)
                if mode == "release-no-modex":
                    order = d / "profile/modlist.txt"
                    order.write_bytes(without_modex(order.read_bytes()))
                if mode in RDF_STOCK_MODES:
                    order = d / "profile/modlist.txt"
                    order.write_bytes(stock_rdf_order(order.read_bytes(), mode))
                    record(d / "stock.json", {"hash": verify_rdf(self.root, d / "profile", mode)})
                    if reference:
                        require(layout == read(prior / "layout.json") and
                                read(d / "stock.json") == read(prior / "stock.json"), "RDF audit inputs changed")
                        record(d / "rdf-reference.json", dict(reference=reference, expected=compare))
                pair = verify_pair(self.src, d / "profile", INDOOR, SLOT)
                proposed = prepare_overlay(d / "mod/SKSE/Plugins", self.root / "mods" / base / "SKSE/Plugins",
                                           candidate, mode, name_scan, archive_scan, cell_scan, pg_rules, image_prep, menu_faces, live_walk)
                if mode == "image-trial":
                    require(read(prior / "layout.json") == layout and proposed[PAIR[0]] == read(prior / "winner.json")[PAIR[0]],
                            "Image audit inputs changed")
                    record(d / "image-reference.json", dict(reference=reference, expected=compare))
                if mode == "length-on":
                    oar_length.check_audit(exact(RUNS / reference), proposed[PAIR[0]], layout, pair,
                                           sha(Path(os.environ["SystemRoot"]) / "System32/ucrtbase.dll"))
                    record(d / "length-reference.json", {"reference": reference})
                source_mod = self.root / "mods" / base
                for f in diagnostics.files(source_mod):
                    rel = f.relative_to(source_mod)
                    if rel.as_posix() not in {"SKSE/Plugins/" + n for n in PAIR}:
                        require(rel.parts[0] == "Docs" or rel.as_posix() == "meta.ini", "Unexpected suite content")
                        target = d / "mod" / rel
                        target.parent.mkdir(parents=True, exist_ok=True)
                        copy_file(f, target)
                print("Protected saves", len(evidence["files"]), "Mode", mode, flush=True)
                diagnostics.mirror("before", d, self.archive, self.logs, direct=direct_diagnostics)
            self.own()
            owners = {"profile": dirs_id(d / "profile"), "mod": dirs_id(d / "mod")}
            record(d / "plan.json", dict(mode=mode, pair=pair, suite=proposed, owners=owners, name_scan=name_scan,
                                         direct_diagnostics=direct_diagnostics,
                                         **({"image_display": image_display} if mode in IMAGE_TRIALS else {}),
                                         classification=read(d / "classification.json"),
                                         name_reference=name_reference, archive_scan=archive_scan, cell_scan=cell_scan, pg_rules=pg_rules,
                                         image_prep=image_prep, menu_faces=menu_faces, live_walk=live_walk,
                                         fingerprint=fingerprint(layout)))
            if mode == "rdf-full":
                from .series import asset_signature
                require(asset_signature(d) == asset_signature(prior),
                        "Assets changed since RDF audit, check series --changes before launch")
            scopes = ("mods", "overwrite", "profiles/" + self.original, "logs")
            self.register(*((target, d / "plan.json") for target in (self.clone, self.overlay)),
                          (self.ini, cfg), (self.src / "saves", safe),
                          *((self.root / scope, d / "before.gz") for scope in scopes),
                          *((p, d / "diagnostic-backup.json") for p in self.logs.values()),
                          *((item["path"], item["backup"]) for item in read(d / "register.json")))
            self.own()
            for name, target in (("profile", self.clone), ("mod", self.overlay)):
                owned_move(d / name, target, owners[name])
            self.validate()
            record(d / "prepared.json", {"ready": True})
            print("Prepared", self.profile, fingerprint(layout)[:12], flush=True)
        except BaseException:
            if self.key.is_file() and (self.d / "plan.json").exists():
                self.recover()
            elif self.comparison is None:
                ps(self.lock, "release", "-Id", key)
            else:
                self.comparison.abort_prepare(self)
            raise

    def validate(self):
        self.own()
        plan = read(self.d / "plan.json")
        require(self.layout() == read(self.d / "layout.json"), "Installed inputs changed")
        cache = read(self.d / "classification.json")
        require(plan["classification"] == cache and
                (cache or "pglite.dll" not in read(self.d / "layout.json")["plugins"]) and
                all(classification(k) and stamp(exact(self.root / k)) == v for k, v in cache.items()),
                "PGLite cache missing or changed")
        for name, target in (("profile", self.clone), ("mod", self.overlay)):
            require(dirs_id(target) == plan["owners"][name], "QA folder replaced")
        winner = None if plan["mode"] == "release-off" else self.profile
        require(provider(self.clone, self.root, winner) == plan["suite"], "QA overlay drift")
        require(verify_pair(self.src, self.clone, INDOOR, SLOT) == plan["pair"], "Save drift")
        for n in ("plugins.txt", "loadorder.txt", "settings.ini", "skyrim.ini", "skyrimprefs.ini", "skyrimcustom.ini"):
            require(sha(self.src / n) == sha(self.clone / n), "Clone settings changed")
        before = read(self.d / "saves-before.json")
        copied, _ = save_guard.inventory(self.clone / "saves", before["salt"])
        for alias in save_guard.expected_files(before["salt"], SLOT):
            copied.pop(alias)
        require(copied == before["files"], "Clone save set differs")
        original = (self.src / "modlist.txt").read_bytes()
        expected = original.replace(("+" + suite_name(self.src)).encode(), ("+" + self.profile).encode(), 1)
        if plan["mode"] == "release-no-modex":
            expected = without_modex(expected)
        if plan["mode"] in RDF_STOCK_MODES:
            expected = stock_rdf_order(expected, plan["mode"])
            require(verify_rdf(self.root, self.clone, plan["mode"]) == read(self.d / "stock.json")["hash"],
                    "RDF changed")
            if plan["mode"] in RDF_FULL:
                require(read(self.d / "layout.json")["plugins"]["raceswapper.dll"] ==
                        read(self.d / "stock.json")["hash"], "Stock profile provider changed")
        require((self.clone / "modlist.txt").read_bytes() == expected, "Clone order changed")
        require(stamp(self.ini) == read(self.d / "ini.json"), "MO2 settings changed")
        return plan


    def rollback_ini(self):
        original = read(self.d / "ini.json")
        before = protect((self.d / "backup/config.dpapi").read_bytes(), True)
        displaced = exact(self.d / "held/config.displaced")
        live = displaced if displaced.exists() and not self.ini.exists() else exact(self.ini)
        pinned = observed_file(live)
        after = live.read_bytes()
        compared = after
        if (self.d / mo2_ui.MARK).exists():
            # Restored below from `before` like everything else; only checked without it.
            compared = mo2_ui.without_ui_state(before, after)
            if not (self.d / "ui-ini.json").exists():
                record(self.d / "ui-ini.json", mo2_ui.changed_ui_keys(before, after))
        require(live.stat().st_nlink == 1 and normal_ini(before, compared, self.original, self.profile),
                "Unexpected MO2 config edit, leaving both versions intact")
        if before != after:
            stored = self.d / "held/config.dpapi"
            if not stored.exists():
                stored.write_bytes(protect(after))
            require(protect(stored.read_bytes(), True) == after, "Config changed since recovery began")
            tmp = exact(self.d / "held/config.restore")
            if not tmp.exists():
                with tmp.open("xb") as f:
                    f.write(before)
            require(sha(tmp) == original[0] and live.read_bytes() == after, "Config restore drift")
            install_recovery(self.ini, tmp, displaced, pinned)
        if displaced.exists():
            require(protect((self.d / "held/config.dpapi").read_bytes(), True) == displaced.read_bytes(),
                    "Displaced settings mismatch")
            displaced.unlink()
        if self.ini.stat().st_mtime_ns != original[1]:
            os.utime(self.ini, ns=(self.ini.stat().st_atime_ns, original[1]))
        require(stamp(self.ini) == original, "Config rollback failed")

    def restore_runtime(self):
        if not (self.d / "inspect.json").exists():
            self.snapshot("inspect")
        self._restore_delta(read(self.d / "inspect.json"))

    def live_roots(self):
        roots = {n: self.root / n for n in ("mods", "logs", "overwrite")}
        return dict(roots, local=Path(os.environ["LOCALAPPDATA"]) / "Skyrim Special Edition")

    def check_backups(self):
        """Stop before the start if somebody changed a file after its backup. Recovery would undo that change."""
        roots = dict(self.live_roots(), profile=self.src)
        with gzip.open(self.d / "before.gz", "rt", encoding="utf8") as f:
            backed = [(k, v[:2]) for k, v in json.load(f).items() if len(v) == 3]

        def now(row):
            label, relative = row[0].split("/", 1)
            try:
                info = (roots[label] / relative).stat()
            except FileNotFoundError:
                return None
            return [info.st_size, info.st_mtime_ns]

        changed = {k: found for (k, was), found in zip(backed, diagnostics.each(now, backed)) if found != was}
        if changed:
            record(self.d / "others.json", changed)
        require(not changed, "Changed after its backup: " + next(iter(changed), ""))

    def _restore_delta(self, delta):
        import hashlib
        d = self.d
        audit_data = read(BUILD / "beta2/audit.json")
        known = {n.replace("\\", "/") for label in ("changed", "removed") for n in audit_data[label]}
        known.discard(SMART_TALK)
        known.add("overwrite/MCM/Settings/CalamityAffixes.ini")
        roots = self.live_roots()
        self.own()
        for key, (prior, observed) in delta["changed"].items():
            label, relative = key.split("/", 1)
            require(label in roots and len(prior) == 3, "Unbacked or profile change: " + key)
            path = exact(roots[label] / relative)
            require(path.is_relative_to(roots[label]), "Escaped runtime root")
            name = hashlib.sha256(key.encode()).hexdigest()
            b = d / "backup/extra" / name
            current = observed[2] if observed else None
            backed_cache = (classification(key) and observed is not None and
                            read(d / "plan.json").get("classification", {}).get(key) == [prior[2], prior[1]])
            if (key == mo2_ui.IED_INTRO and observed and current != prior[2]
                    and read(d / "plan.json")["mode"] in ("installed", *IMAGE_TRIALS)):
                held = d / "held" / name
                source = held if held.is_file() else path
                backed_cache = (read(d / "game.json")["time"] <= observed[1] / 1e9 <= read(d / "quit.json")["time"]
                                and sha(b) == prior[2] and sha(source) == current
                                and mo2_ui.intro_moved(b.read_bytes(), source.read_bytes()))
            if key == SMART_TALK and observed is not None and current != prior[2]:
                log = "skse/SmartTalk.log"
                trace = exact(d / "held" / hashlib.sha256(log.encode()).hexdigest())
                evidence = exact(d / "held" / name)
                source = evidence if evidence.exists() else path
                backed_cache = (
                    sha(b) == prior[2] and sha(source) == current and
                    sha(trace) == read(d / "diagnostic-updated.json").get(log) and
                    (smart_talk_rebuilt(source.read_bytes(), trace.read_bytes(), observed[1] / 1e9) or
                     smart_talk_delta(b.read_bytes(), source.read_bytes()) and
                     b"Plugins hash matches. Loading quest topics from cache and updating global hash." in trace.read_bytes()))
            require(current == prior[2] or key in known or backed_cache or (label == "logs" and key.endswith(".log")),
                    "Review unknown write: " + key)
            restore_file(path, [prior[2], prior[1]], b, observed, d / "held" / name)
        for key, observed in delta["added"].items():
            path = exact(self.root / key)
            # Stock USVFS may put the freshly generated frame-generation log
            # under its provider. Only accept a new, session-dated log.
            stock_log = ((d / "switch.json").is_file() and
                         re.fullmatch(r"mods/[^/\\:]+/UpscalerBasePlugin/Apex Neural Rendering FG/"
                                      r"dlssg/nr_fg-\d{8}-\d{6}\.log", key) and
                         path.is_relative_to(self.root / "mods") and
                         read(d / "launch.json")["mo"] <= observed[1] / 1e9 <= (d / "clear.json").stat().st_mtime)
            # The game fills gaps in an incomplete compiled shader cache. Set aside
            # only compiled shaders written while this game was running.
            shader = False
            if re.fullmatch(r"overwrite/ShaderCache/\w+/[0-9A-F]+\.(?:vso|pso|cso)", key):
                saved = d / "held" / hashlib.sha256(key.encode()).hexdigest()
                with (path if path.exists() else saved).open("rb") as f:
                    shader = (f.read(4) == b"DXBC" and
                              read(d / "game.json")["time"] <= observed[1] / 1e9 <= read(d / "quit.json")["time"])
            require(stock_log or shader or (key.startswith(("logs/usvfs-", "overwrite/UpscalerBasePlugin/Apex Neural Rendering FG/dlssg/nr_fg-"))
                    and key.endswith(".log")), "Review new runtime file: " + key)
            dest = d / "held" / hashlib.sha256(key.encode()).hexdigest()
            if path.exists():
                require(path.is_relative_to(self.root) and observed_file(path) == observed, "Unexpected log change")
                self.register((path, dest))
                require(not dest.exists() and observed_file(path) == observed, "Log drift")
                path.rename(dest)
            require(observed_file(dest) == observed, "Log archive mismatch")

    def restore_diagnostics(self):
        # SKSE logs and Suite caches live on a separate volume. Pin their first
        # observed edits before restoring any of them from content-addressed backup.
        import hashlib
        d = self.d
        before = read(d / "diagnostic-backup.json")
        delta = d / "diagnostic-changes.json"
        if not delta.exists():
            def change(k):
                label, relative = k.split("/", 1)
                p = exact(self.logs[label] / relative)
                require(p.is_relative_to(self.logs[label]), "Invalid diagnostics")
                return None if stamp(p) == before[k][:2] else (k, observed_file(p))
            keys = [k for k in before if k.startswith(("skse/", "cache/"))]
            record(delta, dict(filter(None, diagnostics.each(change, keys))))
        for k, observation in read(delta).items():
            label, relative = k.split("/", 1)
            p = exact(self.logs[label] / relative)
            require(label in ("skse", "cache") and p.is_relative_to(self.logs[label]), "Invalid log root")
            prior = before[k][:2]
            dest = d / "held" / hashlib.sha256(k.encode()).hexdigest()
            restore_file(p, prior, self.archive / prior[0], observation, dest)
        kept = [(self.logs[k.split("/", 1)[0]] / k.split("/", 1)[1], v[:2])
                for k, v in before.items() if k.startswith(("skse/", "cache/"))]
        require(all(diagnostics.each(lambda x: stamp(x[0]) == x[1], kept)), "Diagnostic drift")

    def capture_crashes(self):
        d = self.d
        if (d / "crashes.json").exists():
            return
        start = read(d / "launch.json")["mo"]
        crashes = [fingerprint(str(p)) for root in (LOGS, self.logs["tullius"], self.logs["fg"])
                   for p in root.rglob("*") if p.is_file() and p.stat().st_mtime >= start and
                   (p.name.lower().startswith(("crash-", "freezedump-")) or p.suffix.lower() == ".dmp")]
        logger = LOGS / "CrashLogger.log"
        if logger.is_file() and logger.stat().st_mtime >= start:
            text = logger.read_text(encoding="utf-8-sig", errors="replace")
            def event(label):
                return next((m[1] for m in re.finditer(r"(?m)^\[(\d\d:\d\d:\d\d\.\d{3})\].*" + label, text)), None)
            armed = event("Freeze detection enabled")
            first = event("Freeze watchdog: first heartbeat")
            delayed = "main thread unresponsive" in text.lower()
            if delayed:
                crashes.append(fingerprint("unresponsive"))
            info = dict(armed=armed, first=first, unresponsive=delayed,
                        elapsed_ms=elapsed(armed, first) if armed and first else None)
            if not (d / "watchdog.json").exists():
                record(d / "watchdog.json", info)
            require(info == read(d / "watchdog.json"), "Watchdog evidence changed")
        record(d / "crashes.json", crashes)

    def recover(self):
        d = self.d
        self.own()
        if (d / "switch.json").is_file():
            from .release_control import restore
            restore(self)
        if (d / "launcher.json").is_file():
            from .launcher import restore
            restore(self)
        plan = read(d / "plan.json")
        require(not (d / "starting.json").exists() or (d / "launch.json").exists(),
                "Interrupted launch, verify process and RootBuilder evidence before recovery")
        # Nobody can renew the lock once the queue turn is over. What is left of it still covers the recovery.
        if ps(self.lock, "status")["lock"]["expiresUnix"] < time.time() + 20 * 60:
            require(ps(self.lock, "renew", "-Id", self.lease, "-LeaseMinutes", 60)["renewed"], "Cannot renew")
        if (d / "launch.json").exists():
            self.capture_crashes()
            launch = read(d / "launch.json")
            log = self.root / "logs/mo_interface.log"
            if not (d / "clear.json").exists():
                text = log.read_text(encoding="utf-8-sig", errors="replace")
                times = [datetime.strptime(m[1], "%Y-%m-%d %H:%M:%S.%f").replace(tzinfo=timezone.utc).timestamp()
                         for m in re.finditer(r"(?m)^\[([\d\- :.]+) .*?\[RootBuilder\] Clear complete!", text)]
                # A window that never got to Run built nothing, so there is nothing to clear.
                unbuilt = ((d / mo2_ui.MARK).exists() and not (d / "game.json").exists()
                           and (d / mo2_ui.PRESS).is_file() and "error" in read(d / mo2_ui.PRESS)
                           and "pressed" not in read(d / mo2_ui.PRESS)
                           and not mo2_ui.built_since(text, launch["mo"]))
                require(times and max(times) >= launch["mo"] or unbuilt, "RootBuilder clear not seen")
                record(d / "clear.json", {"clear": max(times) if times and max(times) >= launch["mo"] else None})
        if not (d / "saves-closed.json").exists():
            save_guard.advance("closed", d, self.src / "saves")
        self.own()
        self.rollback_ini()
        for name, target in (("profile", self.clone), ("mod", self.overlay)):
            if not (d / name).exists():
                owned_move(target, d / "held" / name, plan["owners"][name])
            require(not target.exists(), "QA path still active")
        if (d / "starting.json").exists():
            if not (d / "diagnostics-restored.json").exists():
                diagnostics.mirror("recover", d, self.archive, self.logs)
            self.restore_diagnostics()
            self.restore_runtime()
        with self.snapshotting("restored"):
            require(self.layout() == read(d / "layout.json") and stamp(self.ini) == read(d / "ini.json"),
                    "Installed layout or MO2 drift")
            audit(self.src, d, LOGS)
        save_guard.advance("restored", d, self.src / "saves")
        self.own()
        if self.comparison is not None:
            self.comparison.complete(self)
            print("Restored under shared comparison", self.tag, flush=True)
        else:
            require(ps(self.lock, "release", "-Id", self.lease, "-Restored")["released"], "Lease not released")
            record(d / "released.json", {"time": time.time()})
            print("Restored and released", self.tag, flush=True)
        print("Kept saves", held_saves.share(d), flush=True)

    def probe(self, ready=False):
        mo = read(self.d / "launch.json")
        args = ["Probe", "-LockId", self.lease, "-Profile", self.profile, "-Mo2ProcessId", mo["pid"]]
        path = self.d / "session.json"
        if path.exists():
            expected = read(path)
            args.extend(["-ExpectedGame", expected["gameStamp"]])
        if ready:
            args.append("-Readiness")
        s = ps(BENCH, *args)
        if path.exists():
            require(s["status"] == "connected" and all(s[k] == expected[k] for k in expected), "Session changed")
        return s

    def api(self, /, tool, **body):
        # Papyrus passes its script instance as a JSON field named "self".
        import http.client
        import psutil
        s = read(self.d / "session.json")
        proc = psutil.Process(s["gameProcessId"])
        require(proc.create_time() == read(self.d / "game.json")["time"] and
                any(c.laddr.ip == "127.0.0.1" and c.laddr.port == s["port"] and c.status == "LISTEN"
                    for c in proc.net_connections(kind="tcp4")), "Ownership changed")
        with contextlib.closing(http.client.HTTPConnection("127.0.0.1", s["port"], timeout=30)) as connection:
            connection.request("POST", "/api/tool/" + tool, json.dumps(body), {"Content-Type": "application/json"})
            r = connection.getresponse()
            if r.status in (503, 504) and ((tool == "inspect" and body == {"kind": "state"}) or
                                            (tool == "menu" and body == {"action": "list"})):
                raise BusyRead(r.status)
            require(r.status == 200, f"DevBench {tool} failed ({r.status})")
            data = json.loads(r.read())
            require(isinstance(data, dict) and not data.get("error") and data.get("ok") is not False,
                    "Invalid " + tool + " response: " + str(isinstance(data, dict) and data.get("error") or data)[:300])
            return data.get("result", data)

    def settle(self, diagnostic, plan):
        """The work of other programs right before the launch. Trials that wait for a quiet moment replace this."""
        return launch_background(diagnostic, plan)

    def start(self, diagnostic=False, ui=None, manager=None):
        import psutil
        d = self.d
        require(read(d / "prepared.json")["ready"], "Not prepared")
        self.validate()
        require(ps(self.lock, "renew", "-Id", self.lease, "-LeaseMinutes", 60)["renewed"], "Cannot renew")
        if getattr(self.comparison, "idle", False):
            cpus = psutil.cpu_count()
            window = quiet_window(diagnostic, lambda: round(psutil.cpu_percent(interval=3)*cpus/100, 3))
            record(d / "idle.json", window)
        load = self.settle(diagnostic, read(d / "plan.json"))
        self.own()
        ram = memory()
        require(ram["headroom"] >= 45 * 1024**3, "Need 45 GiB system commit headroom")
        if ui is not None:
            mo2_ui.validate_delay(ui)
            target = mo2_ui.check_target(self.ini.read_bytes(), self.root)
        if manager is not None:
            from .launcher import swap
            mode = read(d / "plan.json")["mode"]
            require(mode in IMAGE_TRIALS or (ui is not None and mode == "installed"),
                    "Expected a separate button or candidate trial")
            swap(self, manager)
        self.check_backups()
        record(d / "starting.json", {"cpu": load, "memory": ram, "requested": time.time(),
                                     "diagnostic": diagnostic, **({"ui": True} if ui is not None else {})})
        if ui is None:
            s = ps(BENCH, "Start", "-Profile", self.profile, "-LockId", self.lease)
        else:
            # Before MO2 exists, so that recovery knows the window may save its state.
            record(d / mo2_ui.MARK, {"delay": ui, "loader": target})
            s = mo2_ui.launch(self)
        require(s["status"] == "launched" and s["profile"] == self.profile, "MO2 launch failed")
        mo = psutil.Process(s["mo2ProcessId"])
        record(d / "launch.json", {"pid": mo.pid, "mo": mo.create_time()})
        print("Started", self.tag, mo.pid, "cpu", load, "window" if ui is not None else "shortcut", flush=True)
        if ui is not None:
            try:
                mo2_ui.press(mo, self, ui)
            except Exception:
                if (d / mo2_ui.PRESS).is_file() and "pressed" not in read(d / mo2_ui.PRESS) and \
                        mo.is_running() and not any((p.info["name"] or "").lower() in ("skyrimse.exe", "skse64_loader.exe")
                                                for p in psutil.process_iter(["name"])):
                    if mo2_ui.close(mo.pid):
                        mo.wait(timeout=60)
                raise
            print("Invoked SKSE Run button", self.tag, flush=True)
        end = time.monotonic() + 200
        while time.monotonic() < end:
            time.sleep(1.5)
            try:
                session = self.probe()
            except RuntimeError:
                if not just_started():
                    raise
                continue  # The next probe checks everything again.
            if session["status"] == "connected":
                require(session["mo2ProcessId"] == mo.pid and session["profile"] == self.profile, "Unexpected session")
                game = psutil.Process(session["gameProcessId"])
                record(d / "game.json", dict(time=game.create_time()))
                record(d / "session.json", {k: session[k] for k in ("gameStamp", "port", "mo2ProcessId",
                                                                   "gameProcessId", "profile")})
                if ui is not None:
                    mo2_ui.timing(d, game.create_time())
                print("Verified game", game.pid, flush=True)
                return game
        raise TimeoutError("No verified game")


    def measure(self, game, diagnostic=False):
        import psutil
        from ..compare_trials import distribution, stages
        d = self.d
        begin = read(d / "launch.json")["mo"]
        created = game.create_time()
        typ = LOGS / "zzzz_TypeMode.log"
        workers, samples = {}, []
        next_chain = 0
        previous = {}
        from .wait_chain import observe, activity
        end = time.monotonic() + 480
        while time.monotonic() < end:
            require(game.is_running(), "Early exit")
            if typ.exists() and typ.stat().st_mtime >= created and b"Loading Menu is Closed" in typ.read_bytes():
                break
            if len(workers) < 3:
                workers.update(menu_metrics.workers(LOGS, created))
            if workers:
                by_id = {t.id: t.user_time + t.system_time for t in game.threads()}
                cpu = game.cpu_times()
                io = game.io_counters()
                samples.append(dict(at=time.time() - created, cpu=cpu.user + cpu.system,
                                    reads=io.read_count, read_bytes=io.read_bytes,
                                    jobs={k: by_id.get(tid) for k, tid in workers.items()}))
                if diagnostic:
                    sample = samples[-1]
                    try:
                        sample["threads"] = activity(game.pid, workers, by_id, previous)
                        sample["faults"] = game.memory_info().num_page_faults
                        sample["disk"] = {k: dict(reads=v.read_count, bytes=v.read_bytes, ms=v.read_time)
                                          for k, v in psutil.disk_io_counters(perdisk=True).items()}
                    except (OSError, ValueError, psutil.Error) as error:
                        sample["thread_error"] = str(error)
                    previous = by_id
                t = samples[-1]["at"]
                if t > next_chain and len(samples) >= 7:
                    stalled = [k for k, value in samples[-1]["jobs"].items()
                               if value is not None and k == "oar_cache"
                               and samples[-7]["jobs"].get(k) == value]
                    if stalled and game.is_running():
                        samples[-1]["chains"] = {k: observe(game.pid, tid) for k, tid in workers.items()
                                                 if tid in by_id}
                        next_chain = t + 9
            time.sleep(.5)
        else:
            raise TimeoutError("Loading screen")
        end = time.monotonic() + 35
        while time.monotonic() < end:
            s = self.probe(True)
            if ready_menu(s):
                break
            time.sleep(.4)
        else:
            raise TimeoutError("SPS input readiness")
        ready = time.time()
        total = ready - begin
        record(d / "readiness.json", {k: s[k] for k in ("openMenus", "atMainMenu", "inputReady",
                                                       "controlsReady", "inputTool", "messageBoxOpen")})
        intervals = mo2_ui.timing(d, created) if (d / mo2_ui.MARK).is_file() else {}
        if intervals:
            intervals["press_to_ready_sec"] = total - intervals["mo_to_press_sec"]
        record(d / "timing.json", dict(mo_to_game_sec=created - begin, game_to_ready_sec=ready - created,
                                        mo_to_ready_sec=total, ready_at=ready, **intervals))
        record(d / "work.json", samples)
        print("MENU", self.tag, round(total, 3), "MO2", round(created - begin, 3), flush=True)
        if (d / "stock.json").exists():
            modules = [Path(m) for m in subprocess.check_output(["powershell.exe", "-NoProfile", "-Command",
                       f"(Get-Process -Id {game.pid}).Modules | Where-Object ModuleName -eq 'RaceSwapper.dll' | "
                       "Select-Object -ExpandProperty FileName"]).decode().splitlines()]
            expected = self.root / "mods" / RDF / "SKSE/Plugins/RaceSwapper.dll"
            require(modules == [expected] and sha(exact(expected)) == read(d / "stock.json")["hash"],
                    "Unexpected loaded RaceSwapper")
            record(d / "race-winner.json", {"pid": game.pid, "sha256": sha(expected)})
        logs = d / "logs"
        logs.mkdir()
        for name in LOG_NAMES:
            p = LOGS / (name + ".log")
            if p.exists() and p.stat().st_mtime >= created:
                (logs / p.name).write_bytes(p.read_bytes())
        if read(d / "plan.json")["mode"] == "release-off":
            loaded = subprocess.check_output(["powershell.exe", "-NoProfile", "-Command",
                       f"$ErrorActionPreference='Stop'; (Get-Process -Id {game.pid}).Modules | "
                       "Select-Object -ExpandProperty ModuleName"]).decode(errors="replace").lower().splitlines()
            require("skyrimse.exe" in loaded and PAIR[0].lower() not in loaded
                    and not (logs / "ActiveStartupSuite.log").exists(), "Unexpected Boost in off run")
            require((logs / "po3_KeywordItemDistributor.log").is_file(), "Expected KID control log")
            record(d / "winner.json", {})
            record(d / "metrics.json", {"cpu": background()})
            return
        evidence = menu_metrics.extract(logs, game.pid)
        clock = datetime.fromtimestamp(created).strftime("%H:%M:%S.%f")
        times = {k: elapsed(clock, evidence[k]) for k in ("closed", "poll", "suite_init", "suite_menu")}
        require(max(times.values()) <= (ready - created) * 1000 + 2, "Stale log clocks")
        suite = (logs / "ActiveStartupSuite.log").read_text(encoding="utf-8-sig", errors="replace")
        log_seconds = created - begin + max(times["poll"], times["closed"]) / 1000
        evidence["oar_cache_plateau"] = menu_metrics.longest_stall(samples)
        evidence.update(stages=stages(suite), since_game_ms=times, cpu=background(),
                        mo_to_event_sec=log_seconds, probe_lag=total - log_seconds,
                        oar_skipped="OAR_PROJECTS skipped=absent_or_unsupported" in suite)
        rows = distribution((logs / "po3_KeywordItemDistributor.log").read_text(encoding="utf-8-sig", errors="replace"))
        evidence["kid"] = dict(count=sum(rows.values()), digest=fingerprint(sorted(rows.items())))
        record(d / "metrics.json", evidence)
        plan = read(d / "plan.json")
        if plan["mode"] == NO_ADAPTERS:
            verify_no_adapters(suite, evidence)
        else:
            # KID 3.4.0 reports its index. KID 5 has the plugin filter instead.
            require(re.search(r"KID_DONE .*?missed=0 fallback=0 disable=0\b|KID_FILTER workers=\d+ criteria=\d+ disable=0\b", suite) and
                    re.search(r"FCL_DONE .*?disable=0\b", suite), "KID/FCL verification failed")
        modules = subprocess.check_output(["powershell.exe", "-NoProfile", "-Command",
                       f"(Get-Process -Id {game.pid}).Modules | Where-Object ModuleName -eq '{PAIR[0]}' | "
                       "Select-Object -ExpandProperty FileName"]).decode().splitlines()
        require([Path(p) for p in modules] == [self.pair / PAIR[0]] and
                {n: sha(self.pair / n) for n in PAIR} == plan["suite"], "Unexpected loaded suite")
        record(d / "winner.json", plan["suite"])
        if plan["mode"] in IMAGE_TRIALS or (plan["mode"] == "installed" and
                                            supported_install(FULL1232, plan["suite"])):
            full_profile_result(suite, (logs / "ActiveStartupSuite.Loader.log").read_text("utf-8-sig"),
                                dll=plan["suite"][PAIR[0]])
        if plan["mode"] in IMAGE_TRIALS:
            result = image_result(suite, plan["mode"] == "image-audit", dll=plan["suite"][PAIR[0]],
                                  display=plan.get("image_display", "2560x1440"))
            if plan["mode"] == "image-trial":
                require(result == read(d / "image-reference.json")["expected"], "Image inputs changed")
            record(d / "image-result.json", result)
        if plan["mode"] in ARCHIVE_MODES:
            archive = check_archives(suite, plan["mode"] != "archive-off", plan.get("archive_scan"))
            record(d / "archive-result.json", archive)
            if plan.get("archive_scan"):
                ref = read(d / "rdf-reference.json")["reference"]
                require(re.fullmatch(r"T[0-9]{3}", ref), "Invalid BSA control")
                verify_archive_coverage(archive, read(RUNS / ref / "archive-result.json"))
            print("BSA", archive, flush=True)
        if plan["mode"] in RDF_TRIAL + FULL_ARCHIVE:
            result = check_probe(suite, "rdf-installed" if plan["mode"] in FULL_ARCHIVE else plan["mode"])
            record(d / "rdf-result.json", result)
            if plan["mode"] in RDF_ACCEL:
                require(result == read(d / "rdf-reference.json")["expected"], "RDF audit results changed")
            print("RDF", result, flush=True)
        print("STAGES", evidence["stages"], "OAR", evidence["oar"], "PGLite", evidence["pglite"], flush=True)

    def check_isolated_load(self):
        plan = read(self.d / "plan.json")
        require(dirs_id(self.clone) == plan["owners"]["profile"] and
                dirs_id(self.overlay) == plan["owners"]["mod"], "Trial directory changed")
        require(verify_pair(self.src, self.clone, INDOOR, SLOT) == plan["pair"] and
                all(not (self.src / "saves" / (SLOT + ext)).exists() for ext in save_guard.SAVE_SUFFIXES),
                "Save alias changed")
        flags = (self.clone / "settings.ini").read_text(encoding="utf-8-sig")
        require(re.findall(r"(?im)^LocalSaves=(\S+)", flags) == ["true"], "No local saves")
        missing = missing_plugins(self.clone / "saves" / (SLOT + ".ess"), self.clone, self.root / "Stock Game")
        require(not missing or missing == MISSING, "Unexpected save master mismatch")
        return missing

    def confirm_missing(self):
        require(self.check_isolated_load() == MISSING, "Different missing masters")
        s = self.probe(True)
        require(s["messageBoxOpen"] and "Main Menu" in s["openMenus"] and
                "MessageBoxMenu" in s["openMenus"] and exact_warning(self.api("menu", action="describe")),
                "Unexpected prompt, do not respond")
        record(self.d / "confirmation.json", dict(missing=sorted(MISSING), time=time.time(), button=0))
        sent = time.monotonic()
        self.api("menu", action="accept", index=0)
        return sent

    def poll_load(self, deadline):
        # A loading main thread may not service a read in time. Never retry
        # sending load or a response to a modal. Every read revalidates ownership.
        while time.monotonic() < deadline:
            try:
                state = self.api("inspect", kind="state")
                menu = self.api("menu", action="list")
                return state, menu
            except (BusyRead, TimeoutError) as error:
                count = getattr(self, "_busy_reads", 0)
                self._busy_reads = count + 1
                name = "load-retries.json" if not count else f"load-retries-{count}.json"
                record(self.d / name, {"time": time.time(), "error": type(error).__name__,
                                       "status": error.args[0] if isinstance(error, BusyRead) else None})
                time.sleep(.5)
        raise TimeoutError("First load status unavailable")

    def first_load(self):
        from ..compare_trials import snapshot
        d = self.d
        check = self.probe(True)
        require(ready_menu(check), "Menu changed")
        saves = self.api("game", action="list", filter=SLOT)
        require(exact_slot(saves), "Expected exactly one isolated save")
        missing = self.check_isolated_load()
        sent = None
        mods = self.api("inspect", kind="mods")
        require(ready_menu(self.probe(True)), "Menu lost before first load")
        record(d / "loading.json", {"at": time.time()})
        start = time.monotonic()
        self.api("game", action="load", name=SLOT)
        while time.monotonic() - start < 120:
            state, menu = self.poll_load(start + 120)
            if menu.get("messageBoxOpen"):
                require(missing == MISSING and sent is None, "Unexpected or repeated confirmation")
                sent = self.confirm_missing()
                print("Confirmed known missing masters in the isolated save", flush=True)
                time.sleep(1.2)
                continue
            opened = menu["openMenus"]
            if state["playerLoaded"] and "HUD Menu" in opened and not {"Main Menu", "Loading Menu"}.intersection(opened):
                require(menu["messageBoxOpen"] is False, "Message box on first load")
                break
            time.sleep(1.2)
        else:
            raise TimeoutError("First load failed")
        finished = time.monotonic()
        seconds = finished - start
        after_confirmation = finished - sent if sent is not None else None
        cell = self.api("inspect", kind="scene")["cell"]["formId"]
        record(d / "load.json", dict(first_load_sec=seconds, after_confirmation=after_confirmation, cell=cell, plugins=mods.get("count"),
                                      light=mods.get("lightCount")))
        print("FIRST LOAD", round(seconds, 3), cell, "after confirmation", after_confirmation, flush=True)
        require(int(cell, 16) == 0x165A3, "Different indoor save")
        time.sleep(35)
        checked = self.probe(True)
        require("HUD Menu" in checked["openMenus"] and checked["messageBoxOpen"] is False and
                checked["controlsReady"], "World not settled")
        world = {k: self.api("inspect", kind=k, **({"limit": cap} if cap else {}))
                 for k, cap in (("inventory", 5000), ("quests", 2000), ("player", None))}
        for k, match in (("papyrus_mcm", "MCM"), ("papyrus_ski", "SKI_")):
            world[k] = self.api("papyrus", action="list", filter=match, limit=500)
        world["difficulty"] = self.api("game", action="getDifficulty")
        values = snapshot({k: {"ok": True, "data": v} for k, v in world.items()})
        record(d / "world.json", {k: [sum(v.values()), fingerprint(sorted(v.items()))] for k, v in values.items()})
        require(int(self.api("inspect", kind="scene")["cell"]["formId"], 16) == 0x165A3, "Cell changed")

    def quit(self):
        import http.client
        active = self.probe(True)
        require(active.get("openMenus") and "Loading Menu" not in active["openMenus"] and
                active["messageBoxOpen"] is False and not active.get("controlsHeld"),
                "Unexpected input state at exit")
        import win32api
        import win32con
        import win32process
        import pywintypes
        pid = active["gameProcessId"]
        record(self.d / "quit.json", {"time": time.time(), "pid": pid})
        # Retain the verified process object through shutdown. PID lookup after
        # qqq cannot tell a clean exit from a recycled or already missing PID.
        handle = None
        try:
            with contextlib.suppress(pywintypes.error):
                handle = win32api.OpenProcess(win32con.PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
            try:
                self.api("console", command="qqq")
            except (OSError, http.client.HTTPException):
                print("Checking shutdown after disconnect", flush=True)
            if (self.d / mo2_ui.MARK).exists():
                # The window stays open after the game. Close it once afterRun has cleared RootBuilder.
                closed = mo2_ui.close_after_game(self.root, self.d, pid,
                                                 read(self.d / "quit.json")["time"])
                print("Closed MO2 window" if closed else "MO2 window already gone", flush=True)
            end = time.monotonic() + 150
            while busy() and time.monotonic() < end:
                time.sleep(1)
            time.sleep(2)
            self.own()
            code = None
            if handle is not None:
                with contextlib.suppress(pywintypes.error):
                    code = win32process.GetExitCodeProcess(handle)
            record(self.d / "exit.json", dict(pid=pid, code=code))
        finally:
            if handle is not None:
                handle.Close()

    def preserve_recovery(self):
        # Never guess ownership from the process name. Leave the registered
        # changes in the lock even after expiry so a later run cannot take it.
        d = self.d
        info = {"trial": self.tag, "at": time.time(), "command":
                f"python -B -m startup.suite.harness.installed {self.tag} recover"}
        for filename, key in (("launch", "pid"), ("session", "gameProcessId")):
            path = d / (filename + ".json")
            if path.exists():
                info[key] = read(path)[key]
        record(d / "manual-recovery.json", info)
        self.own(idle=False)
        require(ps(self.lock, "renew", "-Id", self.lease, "-LeaseMinutes", 60)["renewed"], "Cannot renew")

    def run(self, menu_only=False, diagnostic=False, stock_menu=None, ui=None, *, manager=None):
        d = self.d
        require(not (d / "starting.json").exists(), "Already attempted")
        try:
            plan = read(d / "plan.json")
            mode = plan["mode"]
            if ui is not None:
                require(mode in ("installed", *IMAGE_TRIALS) and not self.comparison and not (d / "launcher.json").exists(),
                        "Use a clean installed Full configuration for button measurements")
            require(not mode.startswith("release-"), "Use the release comparison runner")
            require(mode != "image-audit" or menu_only, "Image audit is menu only")
            name_scan = plan.get("name_scan")
            name_reference = None
            scan = plan.get("archive_scan")
            require(scan is None or (scan in ARCHIVE_SCANS and mode == "rdf-full" and
                    plan["suite"][PAIR[1]] == name_signature(name_scan, scan, plan.get("cell_scan"), plan.get("pg_rules"), plan.get("image_prep"), plan.get("menu_faces"), plan.get("live_walk"))), "BSA read settings changed")
            if name_scan:
                require(plan["suite"][PAIR[1]] == name_signature(name_scan, scan, plan.get("cell_scan"), plan.get("pg_rules"), plan.get("image_prep"), plan.get("menu_faces"), plan.get("live_walk"))
                        and mode == "rdf-full" and (name_scan == "on" or (diagnostic and menu_only)),
                        "Name trial settings or first-load boundary changed")
                if name_scan in ("off", "on"):
                    require(re.fullmatch(r"T[0-9]{3}", plan["name_reference"]), "Invalid OAR reference")
                    name_reference = exact(RUNS / plan["name_reference"])
                    verify_full_menu(d, name_reference, "rdf-full", name_audit=True, comparison=self.comparison)
            require(mode != NO_ADAPTERS or (diagnostic and menu_only), "Adapter baseline is menu diagnostic only")
            require(mode != "length-audit" or (diagnostic and menu_only), "Length audit is menu diagnostic only")
            stock = mode in RDF_STOCK_MODES
            prior = None
            if stock:
                require(diagnostic or (mode == "rdf-full" and not menu_only),
                        "Stock RDF comparisons cannot enter the timing series")
                require(mode != "rdf-full-audit" or menu_only, "Full RDF audit requires menu only")
                if mode == "rdf-full":
                    ref = read(d / "rdf-reference.json")["reference"]
                    require(re.fullmatch(r"T[0-9]{3}", ref), "Invalid Full RDF audit")
                    verify_full_menu(d, exact(RUNS / ref), "rdf-full-audit", comparison=self.comparison)
                if not menu_only:
                    prior = verify_stock_load(d, stock_menu, comparison=self.comparison)
            require(not stock_menu or prior, "Unexpected stock reference")
            if manager is not None:
                game = self.start(diagnostic, ui, manager)
            else:
                game = self.start(diagnostic) if ui is None else self.start(diagnostic, ui)
            from ...dispatch.observe import capture
            from ...dispatch.analyze import intervals
            session = dict(game_pid=game.pid, game=datetime.fromtimestamp(game.create_time()).isoformat())
            # Same passive SKSE dispatch observer used for the original Full reference.
            with ThreadPoolExecutor(max_workers=1) as workers:
                # A stock audit can exceed the old three-minute observer while
                # the loading screen is still open. Keep the formal limit intact.
                stop_capture = Event()
                observed = workers.submit(capture, LOGS, session, d / "arrival.json",
                                          timeout_sec=480 if diagnostic else 180, cancel=stop_capture)
                try:
                    self.measure(game, diagnostic)
                    observed.result(timeout=8)
                finally:
                    # Don't wait for the entire diagnostic timeout after the game exits early.
                    stop_capture.set()
            rows = intervals((LOGS / "skse64.log").read_bytes(), read(d / "arrival.json"), game.pid)
            record(d / "dispatch.json", rows)
            if name_scan:
                result, outcome = oar_names.check(d, name_scan, name_reference)
                record(d / "name-result.json", result)
                record(d / "name-outcome.json", outcome)
                print("OAR NAMES", result, flush=True)
            if mode in oar_length.MODES:
                suite = (d / "logs/ActiveStartupSuite.log").read_text(encoding="utf-8-sig")
                result = oar_length.evidence(mode, suite, rows)
                record(d / "length-result.json", result)
                record(d / "length-outcome.json", oar_length.check_outcome(d, RUNS / "T009"))
                modules = subprocess.check_output(["powershell.exe", "-NoProfile", "-Command",
                    "[Console]::OutputEncoding=[Text.Encoding]::UTF8; "
                    f"(Get-Process -Id {game.pid}).Modules | "
                    "Where-Object { $_.ModuleName -in 'ucrtbase.dll','OpenAnimationReplacer.dll' } | "
                    "Select-Object ModuleName,FileName | ConvertTo-Json -Compress"])
                loaded = {m["ModuleName"].lower(): Path(m["FileName"]) for m in json.loads(modules)}
                crt = loaded["ucrtbase.dll"]
                require(sha(loaded["openanimationreplacer.dll"]) ==
                        read(d / "layout.json")["plugins"]["openanimationreplacer.dll"] and
                        crt.samefile(Path(os.environ["SystemRoot"]) / "System32/ucrtbase.dll"),
                        "OAR or runtime image mismatch")
                version = subprocess.check_output(["powershell.exe", "-NoProfile", "-Command",
                    "(Get-Item -LiteralPath $env:SystemRoot/System32/ucrtbase.dll).VersionInfo.FileVersion"
                ]).decode().strip()
                require(version, "Missing runtime version")
                record(d / "length-runtime.json", {"ucrtbase": version, "sha256": sha(crt)})
                print("OAR LENGTH", result, version, flush=True)
            if not menu_only:
                if stock:
                    require(prior == read(d / "rdf-result.json"), "RDF results changed before load")
                    record(d / "stock-menu.json", {"prior": stock_menu})
                self.first_load()
            record(d / "checked.json", {"time": time.time(), "menu_only": menu_only})
        finally:
            try:
                if (d / "session.json").exists() and busy():
                    self.quit()
                if not busy():
                    self.recover()
            finally:
                if not was_restored(d, self.comparison):
                    self.preserve_recovery()
        require(was_restored(d, self.comparison), "Restoration incomplete")
        check_loader(d)
        if mode in IMAGE_TRIALS:
            from .series import display_mode
            require(display_mode(d) == plan.get("image_display", "2560x1440"), "Game resolution mismatch")
        require(not read(d / "crashes.json"), "New crash or freeze evidence")
        require(read(d / "exit.json") == {"pid": game.pid, "code": 0}, "Unverified or abnormal game exit")
        if ui is not None:
            require(read(d / "ui-exit.json") == {"pid": read(d / "launch.json")["pid"], "code": 0},
                    "Unverified or abnormal MO2 exit")
        metrics = read(d / "metrics.json")
        total = read(d / "timing.json")["mo_to_ready_sec"]
        marker = "diagnostic.json" if diagnostic else ("menu-only.json" if menu_only else "complete.json")
        record(d / marker, dict(under60=total < 60, event_under60=metrics["mo_to_event_sec"] < 60,
                                         low_load=metrics["cpu"] <= 2, oar_skipped=metrics["oar_skipped"]))


def final_log(d, name):
    """The log of SKSE as the game left it. The copy in logs/ is from the main menu."""
    import hashlib
    return d / "held" / hashlib.sha256(("skse/" + name).encode()).hexdigest()


def check_loader(d):
    """The loader goes on comparing while saves load, so look at its log from after the exit."""
    from .compat import loader_errors
    name = "ActiveStartupSuite.Loader.log"
    if (d / "logs" / name).is_file():
        errors = loader_errors(final_log(d, name).read_text(encoding="utf-8-sig"))
        require(not errors, "The loader found a difference: " + "".join(errors[:1]))


def ready_menu(s):
    return s.get("status") == "connected" and menu_signals(s)


def menu_signals(s):
    """Fields preserved in readiness.json after the live session check."""
    return (s.get("atMainMenu") is True and
            s.get("controlsReady") is True and s.get("inputReady") is True and
            s.get("inputTool") == "sps_input" and s.get("messageBoxOpen") is False and
            "Main Menu" in s["openMenus"] and "Loading Menu" not in s["openMenus"])


def exact_slot(s):
    return (s.get("count") == s.get("returned") == 1 and s.get("truncated") is False and
            len(s["saves"]) == 1 and s["saves"][0]["name"] == SLOT)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("tag")
    ap.add_argument("action", choices=["prepare", "validate", "run", "quit", "recover"])
    ap.add_argument("--mode", choices=MODES, default="installed")
    ap.add_argument("--direct-diagnostics", action="store_true",
                    help="Read large diagnostics without the file cache during installed preparation")
    ap.add_argument("--candidate", type=Path)
    ap.add_argument("--archive-scan", choices=ARCHIVE_SCANS, help="Isolated stock Full BSA prefetch trial")
    ap.add_argument("--live-walk", action="store_true")
    ap.add_argument("--menu-faces", action="store_true")
    ap.add_argument("--image-prep", action="store_true")
    ap.add_argument("--pg-rules", action="store_true")
    ap.add_argument("--cell-scan", action="store_true")
    ap.add_argument("--name-scan", choices=oar_names.MODES)
    ap.add_argument("--name-reference", help="Restored OAR name audit with the same stock RDF build")
    ap.add_argument("--reference", help="Restored RDF or length audit trial for acceleration")
    ap.add_argument("--stock-menu", help="Verified stock menu trial before a stock save load")
    ap.add_argument("--menu-only", action="store_true", help="Menu diagnostic only, no first-load validation")
    ap.add_argument("--diagnostic", action="store_true",
                    help="Collect thread states at current background load. Always excluded from streak.")
    ap.add_argument("--ui", type=float, metavar="DELAY",
                    help="Open the MO2 window and press Run DELAY seconds after it is enabled. Excluded from streak.")
    args = ap.parse_args()
    if args.direct_diagnostics and (args.action != "prepare" or args.mode != "installed"):
        ap.error("--direct-diagnostics is for installed preparation only")
    t = Trial(args.tag)
    if args.action == "prepare":
        t.prepare(args.mode, args.candidate, args.reference, args.name_scan, args.name_reference, args.archive_scan,
                  args.cell_scan, args.pg_rules, args.image_prep, args.menu_faces, args.live_walk,
                  direct_diagnostics=args.direct_diagnostics)
    elif args.action == "run":
        t.run(args.menu_only, args.diagnostic, args.stock_menu, args.ui)
    else:
        getattr(t, args.action)()


if __name__ == "__main__":
    main()
