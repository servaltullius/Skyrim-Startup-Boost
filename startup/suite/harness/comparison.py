"""Run three Full controls, then consecutive first loads under one DevBench lease.

Each stage recreates the same isolated profile, validates its own backups
and restores its changes before the next stage can prepare. The last
reserved tag is the profile name throughout the comparison.
"""
import argparse
import os
from pathlib import Path
import re
import time

from . import installed as live
from .installed_guard import read, record, require


class Comparison:
    def __init__(self, first, attempts=1, controls=None, idle=False):
        self.idle = idle
        offset = 0 if controls else 3
        require(re.fullmatch(r"T[0-9]{3}", first) and 1 <= attempts <= 10 and
                int(first[1:])+offset+attempts <= 1000, "Bad comparison range")
        self.tags = [f"T{int(first[1:])+i:03}" for i in range(offset+attempts)]
        if controls:
            require(re.fullmatch(r"T[0-9]{3}", controls) and int(controls[1:])+2 < int(first[1:]),
                    "Controls must precede the first load")
            self.controls = [f"T{int(controls[1:])+i:03}" for i in range(3)]
        else:
            self.controls = self.tags[:3]
        self.offset = 3-offset
        self.last = self.tags[-1]
        self.done = []
        self.current = self.key = self.lock = None

    def begin(self, trial):
        require(self.current is None and len(self.done) < len(self.tags) and
                trial.tag == self.tags[len(self.done)] and trial.profile == "Boost QA " + self.last,
                "Unexpected comparison stage")
        if not self.key:
            require(not self.done and all(not (live.RUNS / tag).exists() for tag in self.tags),
                    "Existing comparison evidence")
            self.lock = trial.lock
            status = live.ps(self.lock, "acquire", "-Owner", f"Codex-Boost-{self.last}-{os.getpid()}",
                             "-Purpose", "Full controls and first load", "-Profile", trial.profile,
                             "-LeaseMinutes", 60)
            require(status["acquired"], "Could not acquire")
            self.key = status["lock"]["id"]
        require(self.lock == trial.lock, "Different DevBench instance")
        self.current = trial
        return self.key

    def abort_prepare(self, trial):
        # Preparation writes the plan before registering or moving any files.
        require(trial is self.current and not (trial.d / "plan.json").exists(), "Unrestored plan")
        self.current = None

    def complete(self, trial):
        require(trial is self.current and trial.lease == self.key, "Foreign comparison stage")
        result = read(trial.d / "restored.json")
        require(not result["changed"] and not result["added"] and
                read(trial.d / "saves-before.json")["files"] == read(trial.d / "saves-restored.json")["files"],
                "Incomplete restoration")
        record(trial.d / "comparison-restored.json", {"time": time.time(), "last": self.last})
        self.done.append(trial.d)
        self.current = None

    def restored(self, folder):
        return bool(self.key and folder in self.done and (folder / "comparison-restored.json").is_file())

    def close(self):
        if self.key and self.current is None:
            require(live.ps(self.lock, "release", "-Id", self.key, "-Restored")["released"], "Release failed")
            self.key = None
            released = time.time()
            for folder in self.done:
                record(folder / "released.json", {"time": released, "comparison": self.last})
            print("Comparison released", self.last, flush=True)
        elif self.current is not None:
            raise RuntimeError(f"Recovery required for {self.current.tag}, lease retained")

    def run(self, candidate):
        streak = 0
        try:
            for i, tag in enumerate(self.tags, self.offset):
                t = live.Trial(tag, comparison=self)
                if i == 0:
                    t.prepare("rdf-full-audit", candidate)
                else:
                    t.prepare("rdf-full", candidate, reference=self.controls[0],
                              name_scan="audit" if i == 1 else "on",
                              name_reference=None if i == 1 else self.controls[1], archive_scan="both",
                              cell_scan=True, pg_rules=True, image_prep=True, menu_faces=True, live_walk=True)
                try:
                    print("CHECK_PROFILE", tag, self.last, flush=True)
                    deadline = time.monotonic() + 300
                    while not (t.d / "inspected.json").is_file():
                        require(time.monotonic() < deadline, "Missing houseCARL inspection")
                        time.sleep(0.5)
                    require(read(t.d / "inspected.json") == {"profile": t.profile, "tag": tag},
                            "Wrong profile inspection")
                except BaseException:
                    t.recover()
                    raise
                t.run(menu_only=i < 3, diagnostic=i < 3, stock_menu=self.controls[2] if i >= 3 else None)
                if i >= 3 and len(self.tags)+self.offset > 4:
                    result = read(t.d / "complete.json")
                    baseline = live.RUNS / "T041"
                    require(read(t.d / "world.json") == read(baseline / "world.json") and
                            read(t.d / "plan.json")["pair"] == read(baseline / "plan.json")["pair"],
                            "First load differs from T041")
                    # A stopping rule only. Offline series verification after
                    # release still checks the hashes, timings and entire group.
                    streak = streak+1 if (result["under60"] and result["low_load"] and
                                          read(t.d / "starting.json")["cpu"] <= 2) else 0
                    print("FORMAL", tag, read(t.d / "timing.json")["mo_to_ready_sec"], streak, flush=True)
                    if streak == 5:
                        break
                    if len(self.tags)+self.offset >= 8 and streak + len(self.tags) - len(self.done) < 5:
                        print("No room for five consecutive runs in this comparison", flush=True)
                        break
        finally:
            self.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("first")
    parser.add_argument("candidate", type=Path)
    parser.add_argument("--attempts", type=int, default=1)
    parser.add_argument("--controls", help="First of three already released Full controls to recheck before each launch")
    parser.add_argument("--idle", action="store_true", help="Wait for a quiet machine before starting MO2")
    args = parser.parse_args()
    Comparison(args.first, args.attempts, args.controls, args.idle).run(args.candidate)
