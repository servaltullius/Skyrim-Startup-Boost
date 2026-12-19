"""Estimate OAR hash work from a restored MO2 inventory. No game files are opened.

python -B -X utf8 -m startup.oar.hash_inputs ROOT T041 T044
"""
from argparse import ArgumentParser
import gzip
import json
from pathlib import Path
import re

from startup.suite.harness.installed_guard import exact, fingerprint, require

ROOTS = ("openanimationreplacer", "dynamicanimationreplacer")


def candidates(order, records):
    """MO2 modlist.txt puts the preferred loose provider first. Overwrite beats both."""
    enabled = [line[1:] for line in order.splitlines() if line.startswith("+")]
    rank = {mod.casefold(): index for index, mod in enumerate(enabled, start=1)}
    require(enabled and len(enabled) == len(rank) and
            all(name and name not in (".", "..") and not set(name).intersection("/\\:")
                for name in enabled), "Ambiguous mod order")
    selected = {}
    shadowed = 0
    for source, value in records.items():
        if not source.casefold().endswith(".hkx"):
            continue
        if source.startswith("mods/"):
            _, provider, relative = source.split("/", 2)
            priority = rank.get(provider.casefold())
            if priority is None:
                continue
        elif source.startswith("overwrite/"):
            priority, relative = 0, source[len("overwrite/"):]
        else:
            continue
        key = relative.casefold()
        pieces = key.split("/")
        # The original scanner descends through two directories beneath
        # the first OAR/DAR root, then scans the whole subtree for hashes.
        if pieces[0] != "meshes" or ".mohidden" in key:
            continue
        root = next((i for i, s in enumerate(pieces[1:-1], 1)
                     if s in ROOTS or s.rsplit(".", 1)[0] in ROOTS), None)
        if root is None:
            continue
        require(not set(source).intersection("\\:") and not {"", ".", ".."}.intersection(source.split("/"))
                and pieces[-1] != ".hkx" and relative.isascii(), "Ambiguous HKX path")
        size, modified = value[:2]
        require(type(size) is int and size >= 0 and type(modified) is int, "Invalid file metadata")
        if key in selected:
            shadowed += 1
            require(priority != selected[key][0], "Duplicate HKX path")
            if priority > selected[key][0]:
                continue
        selected[key] = priority, source, size, modified, root
    paths = []
    shallow = empty = 0
    for key, (_, source, size, modified, root) in sorted(selected.items()):
        if len(key.split("/")) - root < 4:
            shallow += 1
        elif size == 0:
            # CalculateHash is called even if a mapping of an empty file fails.
            empty += 1
        else:
            paths.append((source, size, modified))
    return paths, dict(files=len(paths), bytes=sum(row[1] for row in paths), empty=empty,
                       shallow=shallow, shadowed=shadowed, expected=len(paths)+empty,
                       signature=fingerprint(paths))


def inventory(folder, profile):
    order = exact(profile / "modlist.txt").read_text(encoding="utf-8-sig")
    with gzip.open(exact(folder / "before.gz"), "rt", encoding="utf-8") as f:
        return candidates(order, json.load(f))


def replay(root, tag):
    require(re.fullmatch(r"T[0-9]{3}", tag), "Invalid trial")
    folder = root / tag
    _, totals = inventory(folder, folder / "held/profile")
    log = (folder / "logs/OpenAnimationReplacer.log").read_text(encoding="utf-8-sig", errors="replace")
    reported, = re.findall(r"\] Directory cache complete: .*?, (\d+) animation hashes \(\d+ms\)", log)
    return dict(tag=tag, **totals, reported=int(reported), count_matches=int(reported) == totals["expected"])


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("tags", nargs="+")
    args = parser.parse_args()
    for name in args.tags:
        result = replay(args.root, name)
        print(json.dumps(result))
        require(result["count_matches"], "HKX count differs from cache log")
