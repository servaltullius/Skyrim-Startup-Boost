"""Measure the effect of pre-reading animation candidates on a menu diagnostic.

After installed TAG prepare --mode rdf-full --reference STOCK --candidate BUILD
and a houseCARL check, run python -B -m startup.suite.harness.hkx_probe TAG data
or use open for a metadata-only control. Never count this as a formal start.
"""
from argparse import ArgumentParser
from concurrent.futures import ThreadPoolExecutor
import hashlib
import os
import threading
import time

from .installed import Trial, LOGS, RUNS, read, record, require, memory
from ...oar.hash_inputs import inventory

BUDGET = 2 * 1024**3


def fetch(path, size, modified, *, contents):
    """Use shared read access and check the resolved handle before reading."""
    import win32file as api
    require(path.is_absolute() and path.suffix.casefold() == ".hkx" and 0 < size < 8 * 1024**2, "Invalid file")
    name = "\\\\?\\" + str(path)
    handle = api.CreateFile(name, 0x80000000, 7, None, 3, 0x00200000, None)
    try:
        require(api.GetFinalPathNameByHandle(handle, 0).casefold() == name.casefold(), "HKX redirect")

        def inspect():
            attr = api.GetFileInformationByHandle(handle)
            require(not attr[0] & (0x400 | 0x1000 | 0x10) and ((attr[5] << 32) | attr[6]) == size,
                    "Changed or indirect HKX")
            return attr[4], attr[8], attr[9], attr[3]

        before = inspect()
        require(os.stat(name).st_mtime_ns == modified, "HKX input changed")
        if contents:
            code, data = api.ReadFile(handle, size)
            require(code == 0 and len(data) == size, "Short HKX read")
        require(inspect() == before, "HKX changed during read")
        return before[:3]
    finally:
        handle.Close()


def read_ahead(trial, game, stop):
    files, totals = trial.items
    begin = time.time()
    cache = LOGS / "OpenAnimationReplacer.log"
    contents = trial.mode == "data"
    identity = hashlib.sha256()
    info = dict(mode=trial.mode, pid=game.pid, start=begin, counts=totals, completed=0, bytes=0,
                steps=[], exit="interrupted")

    def limit():
        if stop.is_set() or not game.is_running():
            return "closed"
        if time.time() - begin > 15:
            return "timeout"
        if memory()["available"] < 6 * 1024**3:
            return "memory"
        if (cache.is_file() and cache.stat().st_mtime >= game.create_time()
                and b"Starting directory cache" in cache.read_bytes()):
            return "cache"
        return None

    try:
        for i, (relative, size, modified) in enumerate(files):
            if i % 64 == 0:
                reason = limit()
                if reason:
                    info["exit"] = reason
                    break
                info["steps"].append([time.time(), i, info["bytes"]])
            path = trial.root / relative
            require(path.is_relative_to(trial.root) and ".." not in path.parts and
                    info["bytes"] + size <= BUDGET, "Unexpected HKX path or size")
            signature = fetch(path, size, modified, contents=contents)
            identity.update(repr(signature).encode("ascii"))
            info["completed"] += 1
            if contents:
                info["bytes"] += size
        else:
            info["exit"] = "complete"
    finally:
        info.update(end=time.time(), identities=identity.hexdigest())
        record(trial.d / "hkx-study.json", info)


class HkxTrial(Trial):
    def start(self, diagnostic=False):
        self.own()
        plan = read(self.d / "plan.json")
        require(diagnostic and plan["mode"] == "rdf-full" and not plan["name_scan"]
                and not plan["archive_scan"] and self.mode in ("open", "data"), "Separate HKX diagnostic only")
        require(memory()["available"] >= 12 * 1024**3, "Insufficient physical memory")
        self.items = inventory(self.d, self.clone)
        files, totals = self.items
        stock = RUNS / read(self.d / "rdf-reference.json")["reference"]
        require(0 < totals["bytes"] <= BUDGET and all(0 < f[1] < 8 * 1024**2 for f in files)
                and totals["expected"] == read(stock / "metrics.json")["oar"]["hashes"], "HKX candidate set")
        return super().start(diagnostic=True)

    def measure(self, game, diagnostic=False):
        require(diagnostic and read(self.d / "session.json")["gameProcessId"] == game.pid, "Unverified game")
        stop = threading.Event()
        with ThreadPoolExecutor(max_workers=1) as executor:
            work = executor.submit(read_ahead, self, game, stop)
            try:
                super().measure(game, diagnostic=True)
            finally:
                stop.set()
                work.result()
        require(self.items[1]["expected"] == read(self.d / "metrics.json")["oar"]["hashes"],
                "Unexpected hash count")
        info = read(self.d / "hkx-study.json")
        print("HKX", info["exit"], info["completed"], info["bytes"], round(info["end"] - info["start"], 3))


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("tag")
    parser.add_argument("mode", choices=("open", "data"))
    args = parser.parse_args()
    trial = HkxTrial(args.tag)
    trial.mode = args.mode
    trial.run(menu_only=True, diagnostic=True)
