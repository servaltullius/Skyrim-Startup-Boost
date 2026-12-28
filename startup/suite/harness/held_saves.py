"""Let the saves that finished trials keep share one copy on disk."""

import os

from .diagnostics import digest, each
from .installed_guard import exact

NEAREST = 5  # A trial that stopped early may hold no saves, so look at a few.


def earlier(trial):
    """The kept saves of the nearest earlier trials that gave the profile back."""
    number = int(trial.name[1:])
    found = [(int(p.name[1:]), p / "held/profile/saves") for p in trial.parent.glob("T*")
             if p.name[1:].isdigit() and int(p.name[1:]) < number and (p / "saves-restored.json").is_file()]
    return [saves for _, saves in sorted(found, reverse=True) if saves.is_dir()][:NEAREST]


def replace(path, old, spare):
    """Make path a link to old if both are the same save. Otherwise, or on any failure, path stays as it is."""
    try:
        a, b = exact(path).stat(), exact(old).stat()
        if ([a.st_size, a.st_mtime_ns, a.st_mode] != [b.st_size, b.st_mtime_ns, b.st_mode] or
                digest(path) != digest(old)):
            return False
        os.link(old, spare)
    except (OSError, ValueError):  # Missing, unreadable or at the NTFS link limit.
        return False
    try:
        os.replace(spare, path)
    except OSError:
        spare.unlink()
        return False
    return True


def share(trial):
    """Nothing writes to these files again. The live saves and their recovery copies are never linked."""
    saves = exact(trial / "held/profile/saves")
    counts = {"linked": 0, "linked_bytes": 0, "own": 0, "own_bytes": 0}
    if not saves.is_dir():  # The trial failed before its profile went live.
        return counts
    before = earlier(trial)

    def linked(path):
        size = path.stat().st_size
        spare = saves.with_name(path.name + ".link")
        return ("linked" if any(replace(path, old / path.name, spare) for old in before) else "own"), size

    for kind, size in each(linked, list(saves.iterdir())):
        counts[kind] += 1
        counts[kind + "_bytes"] += size
    return counts
