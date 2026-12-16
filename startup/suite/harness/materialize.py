"""Reconstruct one normalized historical harness without accessing game files."""

import argparse
import hashlib
import json
from pathlib import Path


ROOT = Path(__file__).resolve().parent


def rounds():
    return json.loads((ROOT / "rounds.json").read_text(encoding="utf-8"))


def render(tag):
    files = {}
    for name, record in rounds()[tag].items():
        lines = (ROOT / "historical" / name).read_text(encoding="utf-8").splitlines(keepends=True)
        for start, end, replacement in reversed(record["edits"]):
            lines[start:end] = [replacement]
        script = "".join(lines).replace("@ROUND@", tag).encode("utf-8")
        if hashlib.sha256(script).hexdigest() != record["rendered_sha256"]:
            raise ValueError(f"{tag} {name}: reconstructed script fingerprint differs")
        files[Path(name)] = script
    for source in sorted((ROOT / "support").iterdir()):
        if source.is_file():
            files[Path("support") / source.name] = source.read_bytes()
    return files


def materialize(tag, checkout):
    dest = checkout / ".local" / f"opt2p1{tag}"
    files = render(tag)
    dest.mkdir(parents=True, exist_ok=False)
    for name, script in files.items():
        path = dest / name
        path.parent.mkdir(exist_ok=True)
        with path.open("xb") as stream:
            stream.write(script)
    return dest


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("round", choices=rounds())
    parser.add_argument("--checkout", type=Path, required=True)
    args = parser.parse_args()
    if not (args.checkout / "startup" / "dispatch" / "observe.py").is_file():
        parser.error("--checkout must be a separate project checkout with the observer")
    print(materialize(args.round, args.checkout))


if __name__ == "__main__":
    main()
