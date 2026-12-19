"""Observe the running session's SKSE log. No plugin, game changes or process control."""

import argparse
import ctypes as c
import hashlib
import json
import re
from datetime import datetime
from pathlib import Path
from time import perf_counter_ns as clock, sleep, time_ns


class LoaderClock:
    """Read-only Windows thread CPU time. PID is verified by DevBench before capture."""

    def __init__(self, pid, tid):
        self.api = c.WinDLL("kernel32", use_last_error=True)
        self.api.OpenThread.restype = c.c_void_p
        self.api.OpenThread.argtypes = [c.c_uint32, c.c_int, c.c_uint32]
        self.api.GetProcessIdOfThread.argtypes = [c.c_void_p]
        self.api.GetProcessIdOfThread.restype = c.c_uint32
        self.api.GetThreadTimes.argtypes = [c.c_void_p] + [c.POINTER(c.c_uint64)] * 4
        self.api.CloseHandle.argtypes = [c.c_void_p]
        self.handle = self.api.OpenThread(0x0800, False, tid)  # THREAD_QUERY_LIMITED_INFORMATION
        if not self.handle:
            raise c.WinError(c.get_last_error())
        if self.api.GetProcessIdOfThread(self.handle) != pid:
            self.close()
            raise ValueError("Different process owns the loader thread")
        self.times = tuple(c.c_uint64() for _ in range(4))

    def cpu_ns(self):
        if not self.api.GetThreadTimes(self.handle, *self.times):
            raise c.WinError(c.get_last_error())
        return (self.times[2].value + self.times[3].value) * 100

    def close(self):
        self.api.CloseHandle(self.handle)


def capture(logdir, session, output, *, timeout_sec=180, cancel=None):
    pid = session["game_pid"]
    start = datetime.fromisoformat(session["game"]).timestamp()
    log = logdir / "skse64.log"
    accel = logdir / "LoadAccel.log"
    menu = logdir / "zzzz_TypeMode.log"
    if log.stat().st_mtime < start or output.exists():
        raise ValueError("Stale log or existing measurement")
    data = bytearray()
    events = []
    tid = cpu = None
    begin = clock()
    utc = time_ns()
    last_try = begin
    next_check = begin
    end = begin + timeout_sec * 1_000_000_000
    closed = False
    try:
        with log.open("rb", buffering=0) as src:
            while clock() < end:
                before = clock()
                block = src.read(262144)
                after = clock()
                if block:
                    ns = cpu.cpu_ns() if cpu else None
                    data.extend(block)
                    events.append([len(data), last_try, after, ns])
                    if len(data) > 16 * 1024 * 1024:
                        raise ValueError("Unusually large SKSE log")
                elif closed:
                    break
                last_try = before
                if after >= next_check:
                    if cancel is not None and cancel.is_set():
                        break
                    next_check = after + 150_000_000
                    if not cpu and accel.exists() and accel.stat().st_mtime >= start:
                        found = re.search(rb"first call [^\r\n]*?thread (\d+),", accel.read_bytes())
                        if found:
                            tid = int(found[1])
                            cpu = LoaderClock(pid, tid)
                    if menu.exists() and menu.stat().st_mtime >= start:
                        closed = b"Loading Menu is Closed" in menu.read_bytes()
                if not block:
                    sleep(0.0005 if cpu else 0.004)
    finally:
        if cpu:
            cpu.close()
    now = clock()
    result = dict(
        pid=pid,
        tid=tid,
        origin=begin,
        utc=utc,
        drift_ns=(time_ns() - utc) - (now - begin),
        closed=closed,
        bytes=len(data),
        sha256=hashlib.sha256(data).hexdigest(),
        columns=["end_offset", "previous_read_begin_ns", "read_end_ns", "thread_cpu_ns"],
        events=events,
    )
    with output.open("x", encoding="utf-8") as f:
        json.dump(result, f, indent=1)
    pos = data.find(b"dispatch message (8)")
    print(
        "Observation",
        pid,
        tid,
        "menu",
        closed,
        "bytes",
        len(data),
        "batches",
        len(events),
        "batches after message 8",
        sum(offset > pos for offset, *_ in events),
    )
    if not closed or pos < 0 or not tid:
        raise ValueError("Incomplete observation")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("logdir", type=Path)
    ap.add_argument("session_dir", type=Path)
    args = ap.parse_args()
    session = json.loads((args.session_dir / "session.json").read_text(encoding="utf-8-sig"))
    capture(args.logdir, session, args.session_dir / "arrival.json")
