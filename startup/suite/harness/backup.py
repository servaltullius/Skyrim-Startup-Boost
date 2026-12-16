"""Verify one reusable, private full copy against this trial's baseline."""
import json
from pathlib import Path
import shutil
import sys

from .save_guard import inventory, GuardError, read_evidence


def safeguard(trial, saves, backup):
    before, _ = read_evidence(trial / "saves-before.json", "before")
    if saves.is_symlink() or saves.is_junction() or backup.is_symlink() or backup.is_junction():
        raise GuardError("Linked save or backup directory")
    if saves.resolve().is_relative_to(backup.resolve()) or backup.resolve().is_relative_to(saves.resolve()):
        raise GuardError("Overlapping directories")
    if not backup.exists():
        shutil.copytree(saves, backup, symlinks=True)
    if inventory(backup, before["salt"])[0] != before["files"]:
        raise GuardError("Recovery copy and session baseline differ")
    with (trial / "verified-backup.json").open("x") as out:
        json.dump(dict(files=len(before["files"]), verified=True), out)


if __name__ == "__main__":
    safeguard(*(Path(arg) for arg in sys.argv[1:]))
