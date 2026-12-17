"""Build offline launch options from release-pinned inputs. Run from the project root."""
import argparse
from pathlib import Path
import hashlib
import json
import os
import re
import subprocess

ORIGINALS = Path(__file__).with_name("originals.json")


def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest().upper()


def release_trials():
    ids = json.loads(Path("verification/usvfsOptional2p/revision1/identity.json").read_bytes())
    mo = json.loads(Path("verification/mo2native/refresh-always.json").read_bytes())
    return {**{name: item["candidate"]["sha256"] for name, item in ids.items()},
            "ModOrganizer.exe": mo["built_sha256"]}


def load_originals(trials, root=None, *, manifest=ORIGINALS):
    data = json.loads(manifest.read_bytes())
    if set(data["files"]) != set(trials):
        raise ValueError("Originals manifest must cover the trial files")
    originals, labels = {}, {}
    for name, trial in trials.items():
        accepted = data["files"][name]
        if not accepted:
            raise ValueError(f"No originals for {name}")
        originals[name] = list(accepted.values())
        for source, digest in accepted.items():
            if not re.fullmatch("[A-F0-9]{64}", digest) or digest == trial:
                raise ValueError(f"Invalid original hash: {source}/{name}")
            label = data["sources"][source]["name"]
            if labels.setdefault(digest, label) != label:
                raise ValueError(f"Conflicting original labels: {source}/{name}")
            if root is not None and sha(root / source / name) != digest:
                raise ValueError(f"Unexpected original binary: {source}/{name}")
    return originals, labels


def pins_source(title, release, selected, originals, trials, labels):
    def array(items):
        return 'new string[]{' + ', '.join(map(json.dumps, items)) + '}'

    lines = ['using System.Collections.Generic;', 'internal static class Pins {',
             f'    public const string Title = {json.dumps(title)};',
             f'    public const string Release = {json.dumps(release)};',
             f'    public static readonly string[] Selected = {array(selected)};']
    for field, items, value_type, render in (
        ("Originals", originals, "string[]", array),
        ("Trial", trials, "string", json.dumps),
        ("OriginalNames", labels, "string", json.dumps),
    ):
        dictionary = f'Dictionary<string, {value_type}>'
        lines.append(f'    public static readonly {dictionary} {field} = new {dictionary} {{')
        lines.extend(f'        {{{json.dumps(key)}, {render(value)}}},' for key, value in items.items())
        lines.append('    };')
    return '\n'.join([*lines, '}', ''])


def build(base, out, originals_root=None, release="TEST 05"):
    trials = release_trials()
    originals, labels = load_originals(trials, originals_root)
    launcher = "ModOrganizer.exe"
    usvfs = [name for name in trials if name != launcher]
    bins = {name: base / "usvfsOptional2p1/candidate" / name for name in usvfs}
    bins[launcher] = base / "moAlways/build/modorganizer" / launcher
    for name, path in bins.items():
        if sha(path) != trials[name]:
            raise ValueError("Unexpected trial binary: " + name)
        print("Trial", name, trials[name])
    csc = Path(os.environ["WINDIR"]) / "Microsoft.NET/Framework64/v4.0.30319/csc.exe"
    managers = [("Full", "MO2 Refresh + USVFS 2P.1", list(trials)),
                ("USVFS", "USVFS 2P.1", usvfs), ("MO2", "MO2 Refresh", [launcher])]
    for key, title, selected in managers:
        dest = out / key
        dest.mkdir(exist_ok=True,parents=True)
        meta = dest / "Pins.cs"
        meta.write_text(pins_source(title, release, selected, originals, trials, labels), encoding="utf-8")
        exe = dest / "BoostManager.exe"
        subprocess.run([str(csc),"/nologo","/codepage:65001","/target:winexe","/platform:x64","/optimize+","/debug-","/out:"+str(exe),
                        *["/resource:"+str(bins[n])+","+n for n in selected],str(meta),str(Path(__file__).with_name("Boost.cs"))],check=True)
        print(key, sha(exe))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("base", type=Path, help="pinned candidate build root")
    parser.add_argument("out", type=Path, help="manager build output")
    parser.add_argument("--originals-root", type=Path, help="verify extracted files in each manifest source directory")
    parser.add_argument("--release", default="TEST 05", help="release label displayed by the manager")
    args = parser.parse_args()
    build(args.base, args.out, args.originals_root, args.release)
