"""Check live OAR name comparisons without treating audit time as a speedup."""
import re

from .installed_guard import read, require
from . import oar_length, compat

MODES = ("audit", "on", "off")


def patch(log):
    versions = re.findall(r"\bActiveStartupSuite v(\S+)", log)
    if not versions:
        return 0  # Older captures and isolated evidence blocks have no banner.
    require(len(versions) == 1, "Ambiguous startup suite version")
    if versions[0] in ("1-2-3-0", "1-2-3-1"):
        return 16  # Retain every v1.2.2.15 compatibility check.
    version = re.fullmatch(r"1-2-2-(\d+)", versions[0])
    require(version and int(version[1]) <= 15, "Unknown suite version, review evidence format")
    return int(version[1])


def options(mode, trial):
    require(mode in MODES and trial == "rdf-full",
            "Name scan needs the matching stock Full trial")
    return (f"\r\n[OarNameScan]\r\nEnabled={int(mode != 'off')}\r\n"
            f"Audit={int(mode == 'audit')}\r\n").encode("ascii")


def evidence(mode, suite, tid):
    require(mode in MODES and type(tid) is int and tid > 0, "Unknown name scan mode or loader")
    activations = [r for r in suite.splitlines() if "OAR_NAMES_SCAN " in r]
    results = [r for r in suite.splitlines() if "OAR_NAMES_RESULT " in r]
    blocks = [r for r in suite.splitlines() if "OAR_NAMES_BLOCK " in r]
    refresh = [r for r in suite.splitlines() if "OAR_REFRESH " in r]
    finishes = [r for r in suite.splitlines() if "OAR_REFRESH_RESULT " in r]
    longer = [r for r in suite.splitlines() if "OAR_REFRESH_LONG " in r]
    if mode == "off":
        require(not (activations or results or blocks or refresh or finishes or longer),
                "Name scan unexpectedly installed")
        return {"enabled": False}
    require(len(activations) == len(results) == 1 and "OAR_LENGTH " not in suite
            and "OAR_PROJECTS installed=" not in suite and "OAR_BATCH_START installed=" not in suite,
            "Missing or conflicting name scan")
    audit = mode == "audit"
    init = re.search(rf"\] OAR_NAMES_SCAN installed=1 audit={str(audit).lower()} tid={tid} form=(BX|DI|BX_R14|DI_RDX)$",
                     activations[0])
    counts = re.search(r"\] OAR_NAMES_RESULT loops=(\d+) visits=(\d+) checked=(\d+) skipped=(\d+) "
                       r"possible=(\d+) largest=(\d+) fallback=0 different=0 other=0 disable=0$", results[0])
    require(init and counts and suite.index(activations[0]) < suite.index(results[0]),
            "Unexpected OAR result, loader, native visit mismatch or incomplete restoration")
    loops, visits, checked, skipped, possible, largest = map(int, counts.groups())
    require(loops > 16 and 1 < largest < 65535 and visits >= loops and
            visits + skipped == possible + loops and 0 < possible <= loops * (largest - 1) and
            (checked == loops and not skipped if audit else checked == 16 + loops // 256 and 0 < skipped < possible),
            "Incomplete OAR prefix or reference checks")
    result = dict(enabled=True, form=init[1], loops=loops, visits=visits, checked=checked,
                  skipped=skipped, possible=possible, largest=largest)
    extended = bool(longer) or patch(suite) >= 8
    if refresh or finishes or extended or "ActiveStartupSuite v1-2-2-7" in suite:
        require(len(refresh) == len(finishes) == 1 and
                re.search(rf"\] OAR_REFRESH installed=1 audit={str(audit).lower()} tid={tid}$", refresh[0])
                and suite.index(refresh[0]) < suite.index(activations[0]) < suite.index(finishes[0]) <
                suite.index(results[0]), "Unverified OAR refresh installation")
        rec = re.search(r"\] OAR_REFRESH_RESULT visits=(\d+) eligible=(\d+) checked=(\d+) "
                        r"different=0 other=0 disable=0$", finishes[0])
        require(rec, "OAR refresh mismatch or incomplete cleanup")
        total, eligible, samples = map(int, rec.groups())
        large = sampled = 0
        if extended:
            require(len(longer) == 1 and suite.index(activations[0]) < suite.index(longer[0]) <
                    suite.index(finishes[0]), "Missing long OAR refresh evidence")
            coverage = re.search(r"\] OAR_REFRESH_LONG supported=1 eligible=(\d+) checked=(\d+)$", longer[0])
            require(coverage, "Unsupported OAR partition sort")
            large, sampled = map(int, coverage.groups())
            require(large > 4096 and sampled == (large if audit else 4096 + (large-4096)//256),
                    "Incomplete long OAR refresh checks")
            result.update(refresh_long=large, refresh_long_checked=sampled)
        short = eligible - large
        require(total >= eligible and short > 4096 and
                samples - sampled == (short if audit else 4096 + (short-4096)//256),
                "Incomplete OAR refresh checks")
        result.update(refresh_visits=total, refresh_eligible=eligible, refresh_checked=samples)
    if blocks or refresh or "ActiveStartupSuite v1-2-2-6" in suite:
        require(len(blocks) == 1 and suite.index(activations[0]) < suite.index(blocks[0]) < suite.index(results[0]),
                "Missing or misplaced block search evidence")
        block = re.search(r"\] OAR_NAMES_BLOCK (?:avx2=1 )?loops=(\d+) possible=(\d+)$", blocks[0])
        require(block, "Expected a block search for this trial")
        runs, prefix = map(int, block.groups())
        require(0 < runs <= loops and 0 < prefix <= min(possible, runs * (largest - 1))
                and possible - prefix <= (loops - runs) * (largest - 1), "Inconsistent name scan coverage")
        result.update(block_loops=runs, block_possible=prefix)
    return result


def cell_options(mode, trial):
    require(mode in ("audit", "on") and trial == "rdf-full", "Modex requires a Full OAR comparison")
    return f"\r\n[ModexCells]\r\nEnabled=1\r\nAudit={int(mode == 'audit')}\r\n".encode("ascii")


def cell_evidence(mode, log, tid):
    starts = [r for r in log.splitlines() if "MODEX_CELLS " in r]
    ends = [r for r in log.splitlines() if "MODEX_CELL_RESULT " in r]
    audit = mode == "audit"
    require(mode in ("audit", "on") and len(starts) == len(ends) == 1 and
            re.search(rf"\] MODEX_CELLS installed=1 audit={str(audit).lower()} tid={tid} indexed=\d+ ms=\d+$",
                      starts[0]) and log.index(starts[0]) < log.index(ends[0]), "Missing Modex activation")
    m = re.search(r"\] MODEX_CELL_RESULT visits=(\d+) eligible=(\d+) used=(\d+) checked=(\d+) "
                  r"records=(\d+) named=(\d+) different=0 other=0 disable=0 sequence=([a-f0-9]{16})$", ends[0])
    require(m, "Modex mismatch, concurrency or cleanup failure")
    visits, eligible, used, checked, records, named = map(int, m.groups()[:6])
    require(visits >= eligible > 64 and records >= named > 0 and eligible == used + checked and
            checked == (eligible if audit else (eligible + 63) // 64), "Incomplete Modex coverage")
    return dict(visits=visits, eligible=eligible, used=used, checked=checked, records=records,
                named=named, sequence=m[7])


def modex_outcome(folder):
    log = (folder / "logs/Modex.log").read_text(encoding="utf-8-sig", errors="replace")
    rows = re.findall(r"OK: Cached (\d+) cells from (\d+) mods\. Raw records (\d+)", log)
    registered = re.findall(r"OK: Successfully registered data from (\d+) mods\.", log)
    require(len(rows) == len(registered) == 1 and "OK: Modex API Ready." in log and
            "No errors or warnings detected." in log, "Incomplete Modex initialization")
    return list(map(int, (*rows[0], registered[0])))


def pg_options(mode, trial, cell_scan):
    require(cell_scan and mode in ("audit", "on") and trial == "rdf-full",
            "PGLite rules require a Full Modex comparison")
    return f"\r\n[PgRules]\r\nEnabled=1\r\nAudit={int(mode == 'audit')}\r\n".encode("ascii")


def pg_evidence(mode, log, tid):
    starts = [r for r in log.splitlines() if "PG_RULES " in r]
    ends = [r for r in log.splitlines() if "PG_RULE_RESULT " in r]
    audit = mode == "audit"
    require(mode in ("audit", "on") and len(starts) == len(ends) == 1 and
            re.search(rf"\] PG_RULES installed=1 audit={str(audit).lower()} tid={tid}$", starts[0])
            and log.index(starts[0]) < log.index(ends[0]), "Missing PGLite rule activation")
    m = re.search(r"\] PG_RULE_RESULT visits=(\d+) eligible=(\d+) used=(\d+) checked=(\d+) "
                  r"matched=(\d+) different=0 (?:passed|other)=0 disable=0 sequence=([a-f0-9]{16})$", ends[0])
    require(m, "PGLite rule mismatch or unsuccessful cleanup")
    visits, eligible, used, checked, matched = map(int, m.groups()[:5])
    require(visits >= eligible + matched and eligible > 1024 and eligible == used + checked and
            checked == (eligible if audit else 1024 + (eligible-1024)//128), "Incomplete PGLite comparison")
    return dict(visits=visits, eligible=eligible, used=used, checked=checked, matched=matched, sequence=m[6])


def pg_outcome(folder):
    log = (folder / "logs/PGLite.log").read_text(encoding="utf-8-sig", errors="replace")
    stats = []
    for pattern in (r"Found (\d+) record model uses of (\d+) meshes",
                    r"Planned (\d+) mesh families with (\d+) variant paths \((\d+) meshes excluded by the mesh rules, "
                    r"(\d+) unpatched for their record types\)",
                    r"Registered (\d+) mesh streams \((\d+) families have no mesh the engine can resolve, "
                    r"(\d+) weighted pairs have one\)",
                    r"Pointed (\d+) record models at variant paths \((\d+) keep another plugin's value, "
                    r"(\d+) families have no streams\)",
                    r"Wrote (\d+) Light Placer entries for the variant paths to .+ \((\d+) configs read\)",
                    r"Registered (\d+) facegen streams of (\d+) NPC forms"):
        rows = re.findall(pattern, log)
        require(len(rows) == 1, "Missing or duplicate PGLite output")
        stats.extend(map(int, rows[0]))
    return stats


def image_options(mode, trial, pg_rules):
    require(pg_rules and mode in ("audit", "on") and trial == "rdf-full",
            "Image preparation requires a combined Full comparison")
    return f"\r\n[Images]\r\nEnabled=1\r\nAudit={int(mode == 'audit')}\r\n".encode("ascii")


def walk_options(mode, trial, menu_faces):
    require(menu_faces and mode in ("audit", "on") and trial == "rdf-full",
            "Parallel directory enumeration requires a combined Full comparison")
    return f"\r\n[LiveWalk]\r\nEnabled=1\r\nAudit={int(mode == 'audit')}\r\n".encode("ascii")


def walk_evidence(mode, log):
    audit = mode == "audit"
    starts = [r for r in log.splitlines() if "] LIVE_WALK " in r]
    ends = [r for r in log.splitlines() if "] LIVE_WALK_RESULT " in r]
    owner = re.findall(r"\[(\d+ *)\] \[I\] SUITE_INIT1 ", log)
    require(len(starts) == len(ends) == len(owner) == 1 and
            starts[0].endswith(f"[{owner[0]}] [I] LIVE_WALK installed=1 audit={str(audit).lower()} tid={owner[0].rstrip()}")
            and f"[{owner[0]}] [I] LIVE_WALK_RESULT " in ends[0]
            and log.index(starts[0]) < log.index(ends[0]) < log.index("] Schedule0 "),
            "Incomplete CRDW search or wrong owner")
    match = re.search(r"\] LIVE_WALK_RESULT roots=255 opens=(\d+) ends=(\d+) items=(\d+) files=(\d+) "
                      r"used=(\d+) checked=(\d+) parallel=(\d+) different=0 failed=0 restored=1 sequence=([a-f0-9]{16})$",
                      ends[0])
    require(match, "Invalid native directory search or restore")
    opens, ends, items, files, used, checked, parallel = map(int, match.groups()[:7])
    require(opens == ends == used + checked and opens > 10000 and items > files > 100000 and
            0 < parallel <= opens - 8 and (checked == opens if audit else
                                           (opens + 127)//128 <= checked <= (opens + 127)//128 + 7),
            "Incomplete or unverified directory results")
    return dict(opens=opens, items=items, files=files, sequence=match[8])


def face_options(mode, trial, image_prep):
    require(image_prep and mode in ("audit", "on") and trial == "rdf-full",
            "Menu face preparation requires a combined Full comparison")
    return f"\r\n[MenuFaces]\r\nEnabled=1\r\nAudit={int(mode == 'audit')}\r\n".encode("ascii")


def face_evidence(mode, log):
    audit = mode == "audit"
    starts = [r for r in log.splitlines() if "] MENU_FACES " in r]
    ends = [r for r in log.splitlines() if "] MENU_FACE_RESULT " in r]
    owner = re.findall(r"\[(\d+ *)\] \[I\] SUITE_INIT1 ", log)
    require(len(starts) == len(ends) == len(owner) == 1 and
            starts[0].endswith(f"[{owner[0]}] [I] MENU_FACES installed=1 audit={str(audit).lower()} tid={owner[0].rstrip()}")
            and f"[{owner[0]}] [I] MENU_FACE_RESULT " in ends[0]
            and log.index(starts[0]) < log.index(ends[0]) < log.index("] Schedule0 "),
            "Incomplete menu face preparation or wrong owner")
    match = re.search(r"\] MENU_FACE_RESULT ready=1 visits=(\d+) eligible=(\d+) used=(\d+) checked=(\d+) "
                      r"different=0 glyphs=(\d+) mask=(\d+) sequence=([a-f0-9]{16}) other=0 disable=0$", ends[0])
    require(match, "Invalid native face result")
    visits, eligible, used, checked, glyphs, mask = map(int, match.groups()[:6])
    repacked = 0
    if patch(log) >= 15:
        sources = re.findall(r"\] MENU_FACE_SOURCES repacked=(\d+) waitMs=\d+$", log, re.MULTILINE)
        require(len(sources) == 1 and int(sources[0]) < 16, "Missing font source verification")
        repacked = int(sources[0])
    samples = 1 + (repacked & ~1).bit_count()
    require(visits >= eligible == used + checked == mask.bit_count() and mask < 128 and
            mask & 0b0101111 == 0b0101111 and checked == (eligible if audit else samples) and glyphs > 40000,
            "Missing required glyph inputs, missing comparison or no acceleration")
    result = dict(visits=visits, eligible=eligible, glyphs=glyphs, mask=mask, sequence=match[7])
    if patch(log) >= 15:
        result["repacked"] = repacked
    return result


def image_evidence(mode, log, tid, original):
    audit = mode == "audit"
    starts = [r for r in log.splitlines() if "] IMAGES " in r]
    rows = [r for r in log.splitlines() if "] IMAGE_COUNTS " in r]
    ends = [r for r in log.splitlines() if "] IMAGE_RESULT " in r]
    require(mode in ("audit", "on") and len(starts) == len(ends) == 1 and len(rows) == 2 and
            re.search(rf"\] IMAGES installed=1 audit={str(audit).lower()} tid={tid}$", starts[0])
            and ends[0].endswith("] IMAGE_RESULT ready=1 other=0 disable=0")
            and log.index(starts[0]) < log.index(rows[0]) < log.index(rows[1]) < log.index(ends[0]),
            "Incomplete image work, wrong owner or failed release")
    result = {}
    layouts = 1
    if patch(log) >= 15:
        counts = re.findall(r"\] PHOTO_LAYOUTS count=(\d+)$", log, re.MULTILINE)
        require(len(counts) == 1 and 0 < int(counts[0]) <= 24, "Missing verified photo formats")
        layouts = int(counts[0])
    for name, row in zip(("icons", "photos"), rows):
        m = re.search(rf"\] IMAGE_COUNTS part={name} native=(\d+) eligible=(\d+) used=(\d+) checked=(\d+) "
                      r"different=0 pixels=(\d+) sequence=([a-f0-9]{16})$", row)
        require(m, "Missing or different native image")
        native, eligible, used, checked, pixels = map(int, m.groups()[:5])
        samples = 32 + eligible//64 if name == "icons" else layouts
        require(eligible > samples and eligible == used + checked and
                checked == (eligible if audit else samples) and pixels > 0, "Incomplete image checks")
        if name == "icons":
            base = re.findall(r"\] PIXIMAGE1 (\d+) (\d+) \d+ \d+ 0 0 0 \d+", original)
            observed = re.findall(r"\] PIXIMAGE1 (\d+) \d+ \d+ \d+ 0 0 0 \d+", log)
            require(not native and base == [(str(eligible), str(pixels))] and observed == [str(checked)]
                    and "] PIXEND1 false 0" in log, "Wheeler icon coverage changed")
        elif patch(log) >= 15:
            # The accelerated run must also match the full audit, including
            # names, dimensions, formats, total pixel count and native calls.
            require(eligible <= 24 and pixels <= eligible*3840*2160, "Photo Mode memory limits")
        else:
            require(eligible == 21 and pixels == 21*3840*2160, "Photo Mode overlays missing")
        result[name] = dict(native=native, eligible=eligible, used=used, checked=checked,
                            pixels=pixels, sequence=m[6])
        if name == "photos" and patch(log) >= 15:
            result[name]["layouts"] = layouts
    return result


def replay(folder, mode):
    log = (folder / "logs/ActiveStartupSuite.log").read_text(encoding="utf-8-sig")
    tid = read(folder / "arrival.json")["tid"]
    result = evidence(mode, log, tid)
    plan = read(folder / "plan.json")
    if plan.get("cell_scan"):
        cells = cell_evidence(mode, log, tid)
        stock = read(folder / "rdf-reference.json")["reference"]
        require(re.fullmatch(r"T[0-9]{3}", stock), "Invalid Modex control")
        cells["outcome"] = modex_outcome(folder)
        require(cells["outcome"] == modex_outcome(folder.parent / stock), "Modex final list changed")
        listeners = [r["plugin"].lower() for r in read(folder / "dispatch.json")]
        require(listeners.count("activestartupsuite.dll") == listeners.count("modex.dll") == 1 and
                listeners.index("activestartupsuite.dll") < listeners.index("modex.dll"), "Modex order changed")
        result["cells"] = cells
        if plan.get("pg_rules"):
            pg = pg_evidence(mode, log, tid)
            pg["outcome"] = pg_outcome(folder)
            require(pg["outcome"] == pg_outcome(folder.parent / stock) and
                    listeners.count("pglite.dll") == 1 and
                    listeners.index("activestartupsuite.dll") < listeners.index("pglite.dll"),
                    "Changed PGLite output or listener order")
            result["pg"] = pg
            if plan.get("image_prep"):
                original = (folder.parent / stock / "logs/ActiveStartupSuite.log").read_text(encoding="utf-8-sig")
                for plugin in ("po3_photomode.dll", "wheeler.dll"):
                    require(listeners.count(plugin) == 1 and
                            listeners.index("activestartupsuite.dll") < listeners.index(plugin),
                            "Image producer order changed")
                result["images"] = image_evidence(mode, log, tid, original)
    else:
        require("MODEX_CELLS " not in log and "MODEX_CELL_RESULT " not in log, "Unexpected Modex scan")
    if plan.get("live_walk"):
        require(plan.get("menu_faces"), "Directory flag without menu face preparation")
        result["directories"] = walk_evidence(mode, log)
        if patch(log) >= 15 or "] SUITE_COMPAT " in log:
            result["compat"] = compat.check_full(log, mode)
    else:
        require("] LIVE_WALK " not in log and "] LIVE_WALK_RESULT " not in log, "Unexpected directory scan")
    if plan.get("menu_faces"):
        require("images" in result, "Menu face flag without image preparation")
        result["faces"] = face_evidence(mode, log)
    else:
        require("] MENU_FACES " not in log and "] MENU_FACE_RESULT " not in log, "Unexpected font preparation")
    if "images" not in result:
        require(not plan.get("image_prep") and "] IMAGES " not in log and "] IMAGE_RESULT " not in log,
                "Unexpected image work")
    if "pg" not in result:
        require(not plan.get("pg_rules") and "PG_RULES " not in log and "PG_RULE_RESULT " not in log,
                "Unexpected PGLite adapter")
    return result


def check(folder, mode, reference):
    result = replay(folder, mode)
    delivery = read(folder / "dispatch.json")
    listeners = [row["plugin"].lower() for row in delivery]
    require(listeners.count("activestartupsuite.dll") == listeners.count("openanimationreplacer.dll") == 1
            and listeners.index("activestartupsuite.dll") < listeners.index("openanimationreplacer.dll"),
            "OAR was not reached after startup")
    row = delivery[listeners.index("openanimationreplacer.dll")]
    require(not row["same_read"] and 0 < row["min_ms"] <= row["observed_ms"] <= row["max_ms"],
            "Unusable OAR dispatch measurement")
    if mode == "audit":
        require(reference is None, "Unexpected reference")
        log = (folder / "logs/OpenAnimationReplacer.log").read_text(encoding="utf-8-sig", errors="replace")
        outcome = oar_length.outcome(log, read(folder / "metrics.json")["oar"])
    else:
        require(reference and read(reference / "plan.json").get("name_scan") == "audit",
                "Missing original OAR run")
        audit = replay(reference, "audit")
        require(audit == read(reference / "name-result.json"), "Changed OAR scan audit")
        outcome = oar_length.check_outcome(folder, reference)
        require(outcome == read(reference / "name-outcome.json"), "Changed original OAR outcome")
        if mode == "on":
            require(all(result.get(k) == audit.get(k) for k in
                        ("form", "loops", "largest", "possible", "block_loops", "block_possible")),
                    "Changed OAR loop inputs")
            if "cells" in result or "cells" in audit:
                require("cells" in result and "cells" in audit and
                        all(result["cells"][k] == audit["cells"][k] for k in
                            ("visits", "eligible", "records", "named", "sequence", "outcome")),
                        "Modex record stream changed")
            if "pg" in result or "pg" in audit:
                require("pg" in result and "pg" in audit and
                        all(result["pg"][k] == audit["pg"][k] for k in
                            ("visits", "eligible", "matched", "sequence", "outcome")),
                        "Changed PGLite rule inputs or decisions")
            require(result.get("directories") == audit.get("directories"), "Directory results changed")
            require({k: row["image"] for k, row in result.get("compat", {}).items()} ==
                    {k: row["image"] for k, row in audit.get("compat", {}).items()}, "Plugin image changed")
            require(result.get("faces") == audit.get("faces"), "Menu face inputs changed")
            if "images" in result or "images" in audit:
                require("images" in result and "images" in audit and
                        result["images"]["photos"].get("layouts") == audit["images"]["photos"].get("layouts") and
                        all(result["images"][part][k] == audit["images"][part][k]
                            for part in ("icons", "photos") for k in ("native", "eligible", "pixels", "sequence")),
                        "Changed image workload")
            # Eligibility of an individual short list depends on lock
            # contention and whether a flag actually needs updating. It is
            # not an input count. Always verify both samples independently.
            require(result.get("refresh_visits") == audit.get("refresh_visits") and
                    result.get("refresh_long") == audit.get("refresh_long"),
                    "Changed OAR refresh workload")
    return result, outcome
