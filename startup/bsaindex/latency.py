"""Replay the six sparse archive read windows. Timings are not a residency test.

python -B -X utf8 -m startup.bsaindex.latency ROOT T027 --disk PhysicalDrive4
"""
from argparse import ArgumentParser
import json
import math
from pathlib import Path
import re
from statistics import median

from startup.suite.harness.installed_guard import read, require
from startup.suite.harness.menu_metrics import _clock, _duration


def windows(study, disk, device):
    samples, seen = study["windows"], study["input_seen"]
    require(len(samples) == 6 and study["submit_seen"] <= samples[0]["start"]
            and samples[0]["end"] <= seen, "Missing or late pre-input sample")
    require(disk and all(a[0] < b[0] and a[1][device][1] <= b[1][device][1]
                         for a, b in zip(disk, disk[1:])), "Missing or discontinuous disk history")
    result = []
    for i, (w, delay) in enumerate(zip(samples, (None, 0, 3.25, 7.5, 12, 18))):
        start = w["start"]
        offset = start - seen
        require(start < w["end"] and (not i or samples[i-1]["end"] <= start)
                and (delay is None or -.01 <= offset - delay <= .25),
                "Overlapping or delayed archive sample")
        pairs = w["latency_us"]
        require(len(pairs) == 128 and all(len(p) == 2 and all(math.isfinite(x) and x >= 0 for x in p)
                                          for p in pairs), "Incomplete or invalid page timings")
        row = min(disk, key=lambda r: abs(r[0] - start))
        require(abs(row[0] - start) <= .5, "Missing disk observation")
        first, repeat = zip(*pairs)
        result.append(dict(offset_s=round(offset, 3), disk_offset_s=round(row[0] - seen, 3),
                           slow=sum(x >= 125 for x in first),
                           repeat_slow=sum(x >= 125 for x in repeat), median_us=round(median(first), 1),
                           disk_mib=round((row[1][device][1]-disk[0][1][device][1]) / 2**20),
                           reserve_mib=round(row[3][3] / 2**20)))
    return result


def replay(root, tag, device):
    require(re.fullmatch(r"T[0-9]{3}", tag), "Invalid trial tag")
    d = root / tag
    study = read(d / "archive-latency.json")
    report = windows(study, read(d / "archive-game.json"), device)
    game = read(d / "game.json")["time"]
    m = read(d / "metrics.json")
    archive = read(d / "archive-result.json")
    suite = (d / "logs/ActiveStartupSuite.log").read_text(encoding="utf-8-sig")
    pid = read(d / "session.json")["gameProcessId"]
    from startup.suite.harness.installed import check_archives
    plan = read(d / "plan.json")
    require(plan["mode"] in ("archive-on", "rdf-full")
            and check_archives(suite, True, plan.get("archive_scan")) == archive,
            "Unexpected archive mode or modified evidence")
    require(read(d / "starting.json")["diagnostic"] and (d / "released.json").is_file()
            and not read(d / "crashes.json") and read(d / "exit.json") == {"pid": pid, "code": 0}
            and read(d / "saves-before.json")["files"] == read(d / "saves-restored.json")["files"]
            and (plan["mode"] == "archive-on" or archive.get("complete")), "Unverified diagnostic")

    def relative(marker):
        stamp, = [_clock(line) for line in suite.splitlines() if marker in line]
        dt = _duration(m["suite_init"], stamp)
        require(dt is not None, "Invalid marker " + marker)
        return (dt + m["since_game_ms"]["suite_init"]) / 1000

    inp = relative(f"Schedule0 pid={pid} ")
    earliest = relative("BSA_PREFETCH submitted=1") + archive["ms"] / 1000
    require(abs(study["input_seen"] - game - inp) < .25 and earliest <= inp + .05,
            "Input observation is late or prefetch crossed input")
    return dict(tag=tag, input_s=round(inp, 3), prefetch_done_estimate_s=round(earliest, 3),
                early_after_prefetch=study["windows"][0]["start"] - game > earliest + .05,
                file_map_ms=m["pglite"]["file_map_ms"], wait_ms=m["oar"]["cache_wait_to_done_ms"],
                read_us=archive.get("read_us"), windows=report,
                at_most_five_per_late_window=all(r["slow"] <= 5 for r in report[2:]))


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("tags", nargs="+")
    parser.add_argument("--disk", required=True)
    args = parser.parse_args()
    for name in args.tags:
        print(json.dumps(replay(args.root, name, args.disk)))
