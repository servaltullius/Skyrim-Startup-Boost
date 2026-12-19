"""Match KID's distribution timer to one verified menu trace, including workers.

Run with python -m startup.kid.profile_distribution <trial>. Counts describe
CPU samples, never additive seconds. A worker is attributed only when KID is
visible on that sample's stack, even if the thread executed KID a moment ago.
"""
import argparse
from collections import Counter, defaultdict
from datetime import datetime, timedelta
import json
from pathlib import Path
import re

from startup.stacks.critical import frames, validate_launch

KID = "po3_keyworditemdistributor.dll"
TIMER = re.compile(r"^\[(\d\d:\d\d:\d\d:\d{3})\] (Form lookup|Distribution) took (\d+)[μµ]s / (\d+)ms$")


def window(events, lines, zone):
    indexes = [i for i, row in enumerate(events) if row["plugin"].lower() == KID]
    if len(indexes) != 1 or indexes[0] + 1 >= len(events):
        raise ValueError("Expected a single bounded KID callback")
    i = indexes[0]
    row = events[i]
    begin = row["utc_ns"] / 1e9
    end = events[i+1]["utc_ns"] / 1e9
    # Several preceding deliveries can be read in the same poll. The interval
    # only bounds the two independent timer marks, never the CPU work itself.
    if (row["same_read"] or (i and events[i-1]["utc_ns"] > row["utc_ns"])
            or not 0 < end - begin < 86400 or abs((end - begin)*1000 - row["observed_ms"]) > .01):
        raise ValueError("Ambiguous KID dispatch interval")
    marks = [m for line in lines if (m := TIMER.fullmatch(line))]
    if [m[2] for m in marks] != ["Form lookup", "Distribution"]:
        raise ValueError("Missing or repeated KID timers")
    day = datetime.fromtimestamp(begin, zone).date()
    times = []
    for marker in marks:
        clock = datetime.strptime(marker[1], "%H:%M:%S:%f").time()
        moment = datetime.combine(day, clock, tzinfo=zone)
        if moment.timestamp() < begin:
            moment += timedelta(days=1)
        if not begin <= moment.timestamp() < end or int(marker[3]) // 1000 != int(marker[4]):
            raise ValueError("KID timer outside delivery or inconsistent units")
        times.append(moment.timestamp())
    seconds = int(marks[1][3]) / 1e6
    if (seconds <= 0 or times[0] >= times[1] or times[1]-seconds < begin
            or abs(times[1] - times[0] - seconds) > .002):
        raise ValueError("KID distribution boundary mismatch")
    return times[1] - seconds, times[1]


def count(samples, loader, start, end):
    leaves = Counter()
    missing = Counter()
    threads = defaultdict(Counter)
    sites = Counter()
    last = {}
    for at, tid, stack in samples:
        if not start <= at < end:
            continue
        if not any(module == KID for module, _ in stack):
            missing["loader" if tid == loader else "other"] += 1
            continue
        module, offset = stack[0]
        leaves[module] += 1
        sites[(module, offset)] += 1
        threads[tid][module] += 1
        last[tid] = max(at, last.get(tid, at))
    if not leaves:
        raise ValueError("No KID frames in timer window")
    return dict(seconds=round(end-start, 6), confirmed=leaves.total(), unassigned=dict(missing),
                leaves=dict(leaves.most_common()),
                sites=[(m, hex(rva), n) for (m, rva), n in sites.most_common(20)],
                threads=[dict(tid=t, loader=t == loader, samples=threads[t].total(),
                              last_ms=round((last[t]-start)*1000, 2), leaves=dict(threads[t].most_common()))
                         for t in sorted(threads, key=lambda tid: -threads[tid].total())])


def analyze(path):
    def read(name):
        return json.loads((path / name).read_text(encoding="utf-8-sig"))

    cpu = path / "cpu"
    launch = validate_launch(cpu)
    session = read("session.json")
    arrivals = read("arrival.json")
    created = datetime.fromisoformat(launch["game"])
    pid = launch["game_pid"]
    if (not arrivals["closed"] or arrivals["pid"] != pid or pid != session["gameProcessId"]
            or launch["mo_pid"] != session["mo2ProcessId"] or not arrivals["tid"] > 0
            or created.tzinfo is None or abs(created.timestamp()-read("game.json")["time"]) > .001):
        raise ValueError("Inconsistent game identity")
    log = path / "logs/po3_KeywordItemDistributor.log"
    start, end = window(read("dispatch.json"), log.read_text(encoding="utf-8-sig", errors="replace").splitlines(),
                        created.tzinfo)
    collector = read("cpu/collector.json")
    if not datetime.fromisoformat(collector["added"]).timestamp() <= start < end <= datetime.fromisoformat(collector["end"]).timestamp():
        raise ValueError("Incomplete profiler coverage")
    return count(frames(cpu, "game", pid, start, end), arrivals["tid"], start, end)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("trial", type=Path)
    print(json.dumps(analyze(parser.parse_args().trial), indent=2))
