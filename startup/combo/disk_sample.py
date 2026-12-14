"""Read-only observation of physical drive counters throughout a launch series.

The counters include other traffic on the same physical drive. They do not
describe which files were accessed. Only attach process counters to specific
launches recorded in launch.json, and by game start time in session.json later.
"""
import argparse
import csv
from datetime import datetime
import json
from pathlib import Path
import time


def monitor(folder, drive, timeout):
    import psutil
    key = f"PhysicalDrive{drive}"
    if key not in psutil.disk_io_counters(perdisk=True, nowrap=False):
        raise ValueError("missing drive counter")
    end = time.monotonic() + timeout
    opened = {}
    known = set()
    with (folder/"drives.csv").open("x", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["when", "disk", "reads", "read_bytes", "read_ms", "writes", "write_bytes",
                    "free_bytes", "pid", "started", "requests", "bytes", "cpu", "rss"])
        while time.monotonic() < end and not (folder/"stop").exists():
            t = time.monotonic()
            row = psutil.disk_io_counters(perdisk=True, nowrap=False)[key]
            d = [datetime.now().astimezone().isoformat(), drive, row.read_count, row.read_bytes,
                 row.read_time, row.write_count, row.write_bytes, psutil.virtual_memory().available]
            # Explicitly filter by the launch we started and avoid querying any other game.
            for filename in list(folder.glob("*/launch.json")) + list(folder.glob("*/connected.json")):
                if filename in known:
                    continue
                try:
                    meta = json.loads(filename.read_text(encoding="utf-8-sig"))
                    mo = psutil.Process(meta["pid"] if "pid" in meta else meta["mo_pid"])
                    if abs(mo.create_time() - datetime.fromisoformat((meta["started"] if "started" in meta else meta["mo"])).timestamp()) < .01:
                        opened[mo.pid] = mo
                    known.add(filename)
                except (ValueError, OSError, psutil.NoSuchProcess):
                    continue
            for proc in list(opened.values()):
                try:
                    if not proc.is_running():
                        del opened[proc.pid]
                        continue
                    with proc.oneshot():
                        io=proc.io_counters()
                        cpu=proc.cpu_times()
                        w.writerow(d+[proc.pid,proc.create_time(),io.read_count,io.read_bytes,
                                      round(cpu.user+cpu.system,4),proc.memory_info().rss])
                except (psutil.NoSuchProcess, psutil.AccessDenied):
                    continue
            w.writerow(d + [""]*6)
            f.flush()
            time.sleep(max(.01, 1 - (time.monotonic()-t)))


if __name__=="__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("folder", type=Path)
    parser.add_argument("drive", type=int)
    parser.add_argument("--seconds",type=int,default=1800)
    args = parser.parse_args()
    monitor(args.folder, args.drive, args.seconds)
