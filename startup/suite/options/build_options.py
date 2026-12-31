"""Build offline launch options from release-pinned inputs. Run from the project root."""
import argparse
from pathlib import Path
import hashlib
import json
import os
import re
import struct
import subprocess

ORIGINALS = Path(__file__).with_name("originals.json")
MO2 = "moLock/lock1/build/modorganizer"  # The released ModOrganizer.exe below the build root.


def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest().upper()


def release_trials():
    ids = json.loads(Path("verification/usvfsOptional2p/revision1/identity.json").read_bytes())
    mo = json.loads(Path("verification/mo2native/settings-lock.json").read_bytes())
    return {**{name: item["candidate"]["sha256"] for name, item in ids.items()},
            "ModOrganizer.exe": mo["identity"]["built_sha256"]}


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


# Offset and length of the header fields that count, as in Boost.Fields.
FIELDS = (16, 4), (24, 16), (48, 4), (60, 4), (68, 2), (72, 32), (108, 20), (136, 8), (156, 4), (168, 72)


def program_hash(data):
    """SHA-256 of a 64-bit program without its resources, as Boost.ProgramHash computes it.

    A changed icon keeps this value. A change to any other section or to a header field that Windows needs to
    start the program does not. Fields that a tool may write anew and data after the last section do not count.
    Boost.ProgramHash also refuses a file whose sections do not fit together. The pinned files need no such check.
    """
    header = struct.unpack_from("<I", data, 60)[0]
    optional = header + 24
    count, size = struct.unpack_from("<H", data, header + 6)[0], struct.unpack_from("<H", data, header + 20)[0]
    resources, relocations = (struct.unpack_from("<I", data, optional + at)[0] for at in (128, 152))
    digest = hashlib.sha256(data[header:header + 12] + data[header + 22:header + 26])
    for at, length in FIELDS:
        digest.update(data[optional + at:optional + at + length])
    for section in range(optional + size, optional + size + 40 * count, 40):
        address, length, start = struct.unpack_from("<3I", data, section + 12)
        if address != resources:
            digest.update(data[section:section + 12] + data[section + 36:section + 40])
            digest.update(bytes([address == relocations]) + data[start:start + length])
    return digest.hexdigest().upper()


def load_programs(root=None, *, manifest=ORIGINALS):
    """Original hash to program hash, for the files whose icon may differ."""
    data = json.loads(manifest.read_bytes())
    programs = {}
    for name, sources in data.get("programs", {}).items():
        for source, digest in sources.items():
            if not re.fullmatch("[A-F0-9]{64}", digest):
                raise ValueError(f"Invalid program hash: {source}/{name}")
            if root is not None and program_hash((root / source / name).read_bytes()) != digest:
                raise ValueError(f"Unexpected original program: {source}/{name}")
            programs[data["files"][name][source]] = digest
    return programs


def load_boosted(trials, files=None, *, manifest=ORIGINALS):
    """Hash of a boosted file to its program hash, so that a new icon after the install does not hide the boost."""
    programs = {}
    for name, digest in json.loads(manifest.read_bytes()).get("boosted", {}).items():
        if not re.fullmatch("[A-F0-9]{64}", digest):
            raise ValueError(f"Invalid program hash: boosted {name}")
        if files is not None and program_hash(files[name].read_bytes()) != digest:
            raise ValueError(f"Unexpected boosted program: {name}")
        programs[trials[name]] = digest
    return programs


def load_earlier(trials, files=None, *, manifest=ORIGINALS):
    """The boosted files of earlier releases, which an install replaces with the ones of this release.

    Returns the hashes for each file name, and hash to program hash. files holds a copy for each hash.
    """
    data = json.loads(manifest.read_bytes()).get("earlier", {})
    if not set(data) <= set(trials):
        raise ValueError("Unknown earlier file")
    programs = {}
    for name, known in data.items():
        for digest, program in known.items():
            if not all(re.fullmatch("[A-F0-9]{64}", h) for h in (digest, program)) or digest == trials[name]:
                raise ValueError(f"Invalid earlier hash: {name}")
            if files is not None and (sha(files[digest]), program_hash(files[digest].read_bytes())) != (digest, program):
                raise ValueError(f"Unexpected earlier program: {name}")
            programs[digest] = program
    return {name: list(data.get(name, {})) for name in trials}, programs


def pins_source(title, release, selected, originals, trials, labels, programs, earlier):
    def array(items):
        return 'new string[]{' + ', '.join(map(json.dumps, items)) + '}'

    lines = ['using System.Collections.Generic;', 'internal static class Pins {',
             f'    public const string Title = {json.dumps(title)};',
             f'    public const string Release = {json.dumps(release)};',
             f'    public static readonly string[] Selected = {array(selected)};']
    for field, items, value_type, render in (
        ("Originals", originals, "string[]", array),
        ("Trial", trials, "string", json.dumps),
        ("Earlier", earlier, "string[]", array),
        ("OriginalNames", labels, "string", json.dumps),
        ("Programs", programs, "string", json.dumps),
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
    bins[launcher] = base / MO2 / launcher
    for name, path in bins.items():
        if sha(path) != trials[name]:
            raise ValueError("Unexpected trial binary: " + name)
        print("Trial", name, trials[name])
    earlier, older = load_earlier(trials)
    programs = {**load_programs(originals_root), **load_boosted(trials, bins), **older}
    csc = Path(os.environ["WINDIR"]) / "Microsoft.NET/Framework64/v4.0.30319/csc.exe"
    managers = [("Full", "MO2 Refresh + USVFS 2P.1", list(trials)),
                ("USVFS", "USVFS 2P.1", usvfs), ("MO2", "MO2 Refresh", [launcher])]
    for key, title, selected in managers:
        dest = out / key
        dest.mkdir(exist_ok=True,parents=True)
        meta = dest / "Pins.cs"
        meta.write_text(pins_source(title, release, selected, originals, trials, labels, programs, earlier),
                        encoding="utf-8")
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
