"""Verify a previous trial's archived save pair before reuse."""

import argparse
import hashlib
import json
import os
import re
import stat
import sys
from pathlib import Path

from startup.suite.harness.save_guard import (
    SAVE_SUFFIXES, content_stamp, expected_files, fingerprint, stamp,
)


class PairError(Exception):
    pass


def require(condition, message):
    if not condition:
        raise PairError(message)


def plain_file(path):
    info = path.lstat()
    require(stat.S_ISREG(info.st_mode) and not path.is_junction(), "linked or non-regular input")
    return info


def unique_object(items):
    data = dict(items)
    require(len(data) == len(items), "duplicate evidence key")
    return data


def record(path, phase=None):
    before = plain_file(path)
    raw = path.read_bytes()
    require(stamp(before) == stamp(path.lstat()), "evidence changed while reading")
    value = json.loads(raw, object_pairs_hook=unique_object)
    require(isinstance(value, dict), "invalid evidence record")
    if phase:
        require(value.get("phase") == phase and value.get("schema") == 1, "invalid save-guard phase")
    return value, hashlib.sha256(raw).hexdigest()


def archived_file(path, expected):
    before = plain_file(path)
    require(before.st_size == expected["bytes"], "archived size mismatch")
    with path.open("rb") as stream:
        opened = os.fstat(stream.fileno())
        require(content_stamp(opened) == content_stamp(before), "archived file changed before reading")
        digest = hashlib.file_digest(stream, "sha256").hexdigest()
        require(stamp(opened) == stamp(os.fstat(stream.fileno())), "archived file changed during reading")
    require(stamp(before) == stamp(path.lstat()), "archived file changed after reading")
    require(digest == expected["sha256"], "archived digest mismatch")


def verify(trial, slot):
    match = re.fullmatch(r"SPS_Settings_(B[1-9][0-9]*)", slot)
    require(match and trial.name == "opt2p1" + match[1], "slot does not match the prior trial")
    run = trial / "B1"
    for path in (trial, run):
        require(path.is_dir() and not path.is_symlink() and not path.is_junction(),
                "missing or linked trial directory")

    before, before_hash = record(trial / "saves-before.json", "before")
    closed, closed_hash = record(trial / "saves-closed.json", "closed")
    restored, _ = record(trial / "saves-restored.json", "restored")
    require(closed["baseline_sha256"] == restored["baseline_sha256"] == before_hash
            and restored["closed_sha256"] == closed_hash, "save-guard record chain mismatch")
    expected = expected_files(before["salt"], slot)
    require(before["expected"] == closed["added"] == expected and restored["added"] == [],
            "save-guard pair mismatch")
    original = before["files"]
    require(isinstance(original, dict) and original == restored["files"], "baseline not restored")
    current = closed["files"]
    require(not (original.keys() & set(expected)) and current.keys() == original.keys() | set(expected)
            and all(current[key] == original[key] for key in original), "closed inventory mismatch")

    final, _ = record(trial / "final.json")
    done, _ = record(run / "complete.json")
    session, _ = record(trial / "session-after.json")
    shutdown, _ = record(run / "shutdown.json")
    require(done["tag"] == shutdown["tag"] == "B1" and done["ready"] is True
            and done["timeout"] is False and done["crashes"] == 0 and done["stock_restored"] is True,
            "prior run not complete")
    require(session["locked"] is False and session["running"] == [], "prior session still active")
    require(final["aborted"] is False and final["snapshot_unchanged"] is True
            and final["deployment_absent"] is True and final["ini"]["exact"] is True
            and final["new_crashes"] == [] and final["save_drift"] == [], "prior trial not restored")
    require(shutdown["failed"] is False and shutdown["rootbuilder_clear"] is True
            and shutdown["processes"] == 0 and shutdown["new_crashes"] == []
            and shutdown["unexpected_save_changes"] == [], "prior shutdown was incomplete")

    names = {slot + suffix for suffix in SAVE_SUFFIXES}
    archived = shutdown["saves_archived"]
    require(isinstance(archived, dict) and archived.keys() == names, "archive has the wrong filenames")
    require(names <= {entry.name for entry in run.iterdir()}, "archive filenames differ on disk")
    bindings = {}
    for name in sorted(names):
        from_guard = current[fingerprint(before["salt"], name)]
        from_shutdown = archived[name]
        require(from_shutdown["exists"] is True and type(from_guard["bytes"]) is int
                and type(from_shutdown["bytes"]) is int
                and from_guard["bytes"] == from_shutdown["bytes"] > 0
                and re.fullmatch(r"[0-9a-f]{64}", from_guard["sha256"])
                and from_guard["sha256"] == from_shutdown["sha256"].lower(),
                "archive record does not match its save-guard filename")
        bindings[name] = from_guard
    require(len({item["sha256"] for item in bindings.values()}) == 2,
            "ESS and SKSE archives have identical contents")
    for name, expected_file in bindings.items():
        archived_file(run / name, expected_file)
    return bindings


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("trial", type=Path)
    parser.add_argument("slot")
    args = parser.parse_args(argv)
    try:
        verify(args.trial, args.slot)
    except PairError as error:
        print(f"Save pair verification failed: {error}", file=sys.stderr)
        return 1
    except OSError as error:
        print(f"Save pair verification failed: {type(error).__name__} (errno {error.errno})", file=sys.stderr)
        return 1
    except (AttributeError, KeyError, TypeError, UnicodeError, ValueError):
        print("Save pair verification failed: invalid or incomplete evidence", file=sys.stderr)
        return 1
    print("Save pair verified")
    return 0


if __name__ == "__main__":
    sys.exit(main())
