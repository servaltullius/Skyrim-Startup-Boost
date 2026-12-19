"""Replay directory-cache overlap in recorded launches. No interaction with a game."""
import json
import math
import re
from pathlib import Path

from .menu_metrics import _duration


def recorded_window(metrics):
    """Times relative to game creation, including launches crossing midnight."""
    oar = metrics["oar"]

    def relative(key):
        delta = _duration(metrics["suite_init"], oar[key])
        if delta is None:
            raise ValueError(f"Missing or reversed OAR marker {key}")
        return metrics["since_game_ms"]["suite_init"] + delta

    start, consume, done = map(relative, ("cache_start", "replacers_start", "cache_done"))
    wait = relative("cache_wait") if oar.get("cache_wait") else None
    if not (0 <= start <= min(consume, done) and
            max(consume, done) <= metrics["since_game_ms"]["suite_menu"]):
        raise ValueError("OAR markers outside launch")
    if (done - start != oar["cache_elapsed_ms"] or
            (wait is None and (done > consume or oar["cache_wait_to_done_ms"] is not None)) or
            (wait is not None and not (consume <= wait <= done and
                                       done - wait == oar["cache_wait_to_done_ms"]))):
        raise ValueError("Inconsistent cache timings")
    return start, consume, wait, done


def snapshot_range(samples, start, stop, tid):
    """Do not extrapolate sample counts, or estimate CPU rate across a gap."""
    prev = None
    bases, io = [], []
    pending = known = 0
    elapsed = cpu = 0.
    for row in samples:
        at = row["at"]
        if not (start <= at * 1000 < stop):
            continue
        job = row.get("threads", {}).get("jobs", {}).get("oar_cache")
        usage = row["jobs"].get("oar_cache")
        if not job or usage is None:
            prev = None
            continue
        if (job.get("tid") != tid or not math.isfinite(usage) or usage < 0 or
                prev and (at <= prev[0] or usage < prev[1])):
            raise ValueError("Ambiguous worker or decreasing counters")
        if prev and at - prev[0] <= 1.5:
            elapsed += at - prev[0]
            cpu += usage - prev[1]
        prev = at, usage
        bases.append(job["base"])
        if "io_priority" in job:
            io.append(job["io_priority"])
        if "io_pending" in job:
            known += 1
            pending += int(job["io_pending"])
    return dict(samples=len(bases), first_base=bases[0] if bases else None,
                last_base=bases[-1] if bases else None, io=sorted(set(io)),
                readings=len(io), very_low=io.count(0), pending=pending, pending_known=known,
                sampled_s=round(elapsed, 4), cpu_s=round(cpu, 4))


def worker_observations(rows, start, done):
    """A sampled TID can disappear or be reused. This does not establish handle ownership."""
    known = [(r["at"] * 1000, r["jobs"]["oar_cache"] is not None)
             for r in rows if "oar_cache" in r["jobs"] and r["at"] * 1000 >= start]
    before = [(t, live) for t, live in known if t < done]
    after = [(t, live) for t, live in known if t >= done]
    return dict(last_before_ms=round(done - before[-1][0]) if before else None,
                first_after_ms=round(after[0][0] - done) if after else None,
                missing_before=sum(not live for _, live in before),
                present_after=sum(live for _, live in after),
                observed_after=len(after))


def disk_range(rows, start, stop, device):
    """Deltas between contiguous samples only. Device traffic is system-wide."""
    previous = None
    ticks = 0.
    totals = dict.fromkeys(("game_hard_faults", "game_read_bytes", "disk_bytes", "disk_reads"), 0)
    for row in rows:
        at = row["at"]
        if not start <= at * 1000 < stop:
            continue
        proc = row.get("threads", {}).get("process")
        drive = row.get("disk", {}).get(device)
        if not proc or not drive:
            previous = None
            continue
        values = [proc["hard_faults"], proc["read_bytes"], drive["bytes"], drive["reads"]]
        if not all(type(v) is int and v >= 0 for v in values):
            raise ValueError("Invalid I/O sample")
        if previous:
            prior, base = previous
            if prior >= at or any(a < b for a, b in zip(values, base)):
                raise ValueError("Counter reset or ambiguous sample time")
            if at - prior <= 1.5:
                ticks += at - prior
                for key, a, b in zip(totals, values, base):
                    totals[key] += a - b
        previous = at, values
    return dict(sampled_s=round(ticks, 4), **totals) if ticks else None


def replay(folder, device=None):
    def load(name):
        return json.loads((folder / name).read_text(encoding="utf-8-sig"))

    metrics = load("metrics.json")
    start, consume, wait, done = recorded_window(metrics)
    rows = load("work.json")
    log = (folder / "logs/OpenAnimationReplacer.log").read_text(encoding="utf-8-sig")
    worker = re.findall(r"^\[([\d:.]+)] \[(\d+) *] \[I] Starting directory cache\.\.\.", log, re.M)
    ended = re.findall(r"^\[([\d:.]+)] \[(\d+) *] \[I] Directory cache complete:", log, re.M)
    if not (len(worker) == len(ended) == 1 and worker[0][1] == ended[0][1]
            and worker[0][0] == metrics["oar"]["cache_start"]
            and ended[0][0] == metrics["oar"]["cache_done"]):
        raise ValueError("Cache worker identity or timestamps missing")
    tid = int(worker[0][1])
    if any(not math.isfinite(r["at"]) for r in rows) or any(
            a["at"] >= b["at"] for a, b in zip(rows, rows[1:])):
        raise ValueError("Ambiguous sample times")
    result = dict(tag=folder.name, data_menu=metrics["stages"]["data_menu"],
                  observations=worker_observations(rows, start, done),
                  file_map_ms=metrics["pglite"]["file_map_ms"],
                  environment_wait_ms=metrics["pglite"]["environment_wait_ms"],
                  wait_ms=done - wait if wait is not None else None,
                  spare_ms=consume - done if wait is None else None,
                  background=snapshot_range(rows, start, wait if wait is not None else done, tid))
    if wait is not None:
        result["joined"] = snapshot_range(rows, wait, done, tid)
    if device:
        result["cache_io"] = disk_range(rows, start, done, device)
        if wait is not None:
            result["joined_io"] = disk_range(rows, wait, done, device)
    if (folder / "io-study.json").exists():
        study = load("io-study.json")
        if study["applied"]:
            change = (study["action_at"] - load("game.json")["time"]) * 1000
            if not (wait is not None and wait <= change < done and tid == study["tid"]
                    and study["pid"] == load("session.json")["gameProcessId"] and study["rc"] == 0):
                raise ValueError("Study is not for this worker")
            result["before"] = snapshot_range(rows, wait, change, tid)
            result["after"] = snapshot_range(rows, change, done, tid)
    return result


def main():
    from argparse import ArgumentParser
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("--disk", help="Device recorded in work.json, e.g. PhysicalDrive4")
    args = parser.parse_args()
    for d in sorted(args.root.glob("T[0-9][0-9][0-9]")):
        if d.is_dir():
            if not (d / "metrics.json").is_file():
                print(json.dumps(dict(tag=d.name, missing_metrics=True)))
            else:
                print(json.dumps(replay(d, args.disk)))


if __name__ == "__main__":
    main()
