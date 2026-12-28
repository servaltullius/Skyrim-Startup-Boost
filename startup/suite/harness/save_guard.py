"""Read-only save inventory and ordered local evidence for a startup trial."""

import argparse
import hashlib
import json
import os
import secrets
import stat
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path


PHASES = ("before", "closed", "restored")
SAVE_SUFFIXES = (".ess", ".skse")


class GuardError(Exception):
    pass


def fingerprint(salt, value):
    return hashlib.sha256(salt.encode("ascii") + b"\0" + os.fsencode(value)).hexdigest()


def stamp(info):
    return info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns


def content_stamp(info):
    return info.st_size, info.st_mtime_ns


def inventory(folder, salt):
    paths = []
    for parent, dirs, names in os.walk(folder, onerror=_reraise):
        parent = Path(parent)
        for name in dirs:
            path = parent / name
            if path.is_symlink() or path.is_junction():
                raise GuardError("linked save directory")
        paths += [parent / name for name in names]

    def examine(path):
        file_id = fingerprint(salt, path.relative_to(folder).as_posix())
        initial = path.lstat()
        if not stat.S_ISREG(initial.st_mode) or path.is_junction():
            raise GuardError(f"non-regular save entry {file_id}")
        with path.open("rb") as stream:
            opened = os.fstat(stream.fileno())
            # On Windows the CRT descriptor and path stat can report different IDs.
            if content_stamp(initial) != content_stamp(opened):
                raise GuardError(f"save changed before hashing {file_id}")
            digest = hashlib.file_digest(stream, "sha256").hexdigest()
            if stamp(opened) != stamp(os.fstat(stream.fileno())):
                raise GuardError(f"save changed during hashing {file_id}")
        if stamp(initial) != stamp(path.lstat()):
            raise GuardError(f"save changed after hashing {file_id}")
        return file_id, {"bytes": initial.st_size, "sha256": digest}, stamp(initial)

    with ThreadPoolExecutor(4) as pool:  # The cores of one game turn.
        rows = list(pool.map(examine, paths))
    return {k: found for k, found, _ in rows}, {k: when for k, _, when in rows}


def _reraise(error):
    raise error


def expected_files(salt, new_name):
    if new_name is None:
        return []
    if (not new_name or new_name[-1] in ". "
            or any(c in '/\\:*?"<>|' or ord(c) < 32 for c in new_name)
            or (hasattr(os.path, "isreserved") and os.path.isreserved(new_name))
            or new_name.lower().endswith(SAVE_SUFFIXES)):
        raise GuardError("expected a save name without a directory or save extension")
    return sorted(fingerprint(salt, new_name + suffix) for suffix in SAVE_SUFFIXES)


def evidence_path(trial, phase):
    return trial / f"saves-{phase}.json"


def read_evidence(path, phase):
    if path.is_symlink() or path.is_junction():
        raise GuardError(f"linked {phase} evidence")
    raw = path.read_bytes()
    try:
        record = json.loads(raw)
    except (UnicodeError, ValueError):
        raise GuardError(f"invalid {phase} evidence") from None
    if not isinstance(record, dict) or record.get("phase") != phase or record.get("schema") != 1:
        raise GuardError(f"invalid {phase} evidence")
    return record, hashlib.sha256(raw).hexdigest()


def advance(phase, trial, saves, new_name=None):
    """Check the saves and keep the evidence. An interrupted recovery may ask for the restored phase again."""
    trial = trial.resolve(strict=True)
    saves = saves.resolve(strict=True)
    if not trial.is_dir() or not saves.is_dir() or trial.is_relative_to(saves):
        raise GuardError("trial must be an existing directory outside the saves directory")
    prior = PHASES[:PHASES.index(phase)]
    present = tuple(p for p in PHASES if evidence_path(trial, p).exists()
                    or evidence_path(trial, p).is_symlink())
    again = phase == "restored" and present == PHASES
    if prior != present and not again:
        raise GuardError(f"phase out of order: {phase} requires previous evidence and fresh output")

    folder_key = os.path.normcase(str(saves))
    record = {"schema": 1, "phase": phase}
    if phase == "before":
        salt = secrets.token_hex(32)
        expected = expected_files(salt, new_name)
        files, _ = inventory(saves, salt)
        if new_name is not None and any((saves / (new_name + suffix)).exists()
                                        for suffix in SAVE_SUFFIXES):
            raise GuardError("expected new save slot already exists")
        record.update(salt=salt, folder=fingerprint(salt, folder_key), expected=expected, files=files)
    else:
        before, baseline_hash = read_evidence(evidence_path(trial, "before"), "before")
        salt = before["salt"]
        expected = before["expected"]
        original = before["files"]
        if before["folder"] != fingerprint(salt, folder_key):
            raise GuardError("saves directory differs from before evidence")
        if (phase == "closed" or new_name is not None) and expected_files(salt, new_name) != expected:
            raise GuardError("expected save name differs from before evidence")
        if phase == "restored":
            closed, closed_hash = read_evidence(evidence_path(trial, "closed"), "closed")
            if closed.get("baseline_sha256") != baseline_hash:
                raise GuardError("closed evidence does not refer to the before evidence")
            record["closed_sha256"] = closed_hash
        files, metadata = inventory(saves, salt)
        if phase == "closed":
            time.sleep(1)
            if (files, metadata) != inventory(saves, salt):
                raise GuardError("save inventories changed between closed samples")
        removed = original.keys() - files.keys()
        changed = {key for key in original.keys() & files.keys() if original[key] != files[key]}
        added = files.keys() - original.keys()
        allowed = set(expected) if phase == "closed" else set()
        if removed or changed or added != allowed:
            raise GuardError(
                f"save inventory mismatch: removed={len(removed)}, changed={len(changed)}, "
                f"unexpected_added={len(added - allowed)}, expected_missing={len(allowed - added)}"
            )
        if any(files[key]["bytes"] == 0 for key in allowed):
            raise GuardError("new save pair contains an empty file")
        record.update(baseline_sha256=baseline_hash, files=files, added=sorted(added))

    path = evidence_path(trial, phase)
    if again:
        if read_evidence(path, phase)[0] != record:
            raise GuardError("restored evidence differs from the saves")
        return record
    part = path.with_suffix(".part")
    with part.open("w", encoding="utf-8", newline="\n") as stream:
        stream.write(json.dumps(record, indent=2, sort_keys=True) + "\n")
        stream.flush()
        os.fsync(stream.fileno())
    os.rename(part, path)  # Evidence is there completely or not at all.
    return record


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("phase", choices=PHASES)
    parser.add_argument("trial", type=Path)
    parser.add_argument("saves", type=Path)
    parser.add_argument("new_name", nargs="?")
    args = parser.parse_args(argv)
    try:
        record = advance(args.phase, args.trial, args.saves, args.new_name)
    except GuardError as error:
        print(f"Save guard {args.phase} failed: {error}", file=sys.stderr)
        return 1
    except OSError as error:
        print(f"Save guard {args.phase} failed: {type(error).__name__} (errno {error.errno})",
              file=sys.stderr)
        return 1
    except (KeyError, AttributeError, TypeError, ValueError):
        print(f"Save guard {args.phase} failed: malformed evidence", file=sys.stderr)
        return 1
    print(f"Save guard {args.phase} passed ({len(record['files'])} files)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
