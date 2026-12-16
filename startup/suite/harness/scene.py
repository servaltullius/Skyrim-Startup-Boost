"""Prepare a fresh, hash-pinned local compatibility run. No game or MO2 writes."""

import argparse
import hashlib
from pathlib import Path
import re

from .materialize import render

OLD = {
    "dll": ("6BD1A0BC1E09EEFF7BE454B5F0362845A4AF5C426E0DE7F5A4FE861B4D0BB005", 1488384),
    "ini": ("33D143D7422203973E3948CAD8BD0569EF831AB8B543BC8F5DD0CDBD38D5A493", 1126),
}


def prepare(tag, folder, dll_sha, enabled, resave=False, personal=False, prior=None, reload=None):
    if not re.fullmatch(r"B[1-9][0-9]+", tag):
        raise ValueError("Expected a numbered trial")
    dst = Path(".local") / ("opt2p1" + tag)
    template = "B19" if resave else "B17"
    original = (Path(__file__).parents[1] / "NexusTrial.ini").read_bytes()
    if enabled:
        original = original.replace(b"[General]", b"[General]\r\nSceneRegistry=1", 1)
    files = render(template)
    for path, data in files.items():
        if path.parent == Path("."):
            data = data.replace(("opt2p1" + template).encode(), ("opt2p1" + tag).encode())
            data = data.replace(("SPS_Settings_" + template).encode(), ("SPS_Settings_" + tag).encode())
            data = data.replace(("-Name " + template + " ").encode(), ("-Name " + tag + " ").encode())
            data = data.replace(("'" + template + "'").encode(), ("'" + tag + "'").encode())
            files[path] = data
    from .protect import protect

    if personal:
        from .overlay import overlay

        overlay(files, folder, prior)
        if (folder / "OpenAnimationReplacer.dll").exists():
            from startup.mo2native.hybrid_inputs import disable_oar

            original = disable_oar(original)
    elif prior:
        raise ValueError("Receipt without personal override")
    protect(files, tag, resave, reload)
    for ext, (prev, size) in OLD.items():
        data = (folder / ("ActiveStartupSuite." + ext)).read_bytes()
        sha = hashlib.sha256(data).hexdigest().upper()
        if (ext == "dll" and sha != dll_sha.upper()) or (ext == "ini" and data != original):
            raise ValueError("Wrong trial " + ext)
        for name in ("check.py", "common.ps1"):
            body = files[Path(name)]
            if body.count(prev.encode()) != 1:
                raise ValueError("Missing build pin")
            body = body.replace(f'{prev}", {size})'.encode(), f'{sha}", {len(data)})'.encode())
            files[Path(name)] = body.replace(prev.encode(), sha.encode())
    dst.mkdir(exist_ok=False)
    for path, data in files.items():
        if path.name == "round.ps1":
            data = data.replace(
                b"foreach($ln in @($suiteLog))", b"foreach($ln in @($suiteLog,'SexLabUtil.log'))"
            )
        if path.name == "common.ps1":
            data = re.sub(
                rb"(?m)^\$purpose=.*$",
                b"$purpose='Suite scene compatibility "
                + tag.encode()
                + (b" plus separate save and reload'" if resave else b" first load only'"),
                data,
            )
        output = dst / path
        output.parent.mkdir(exist_ok=True)
        with output.open("xb") as file:
            file.write(data)
    return dst


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("tag")
    p.add_argument("folder", type=Path)
    p.add_argument("dll_sha")
    p.add_argument("--enabled", action="store_true")
    p.add_argument("--resave", action="store_true")
    p.add_argument("--personal", action="store_true")
    p.add_argument("--prior")
    p.add_argument("--reload")
    print(prepare(**vars(p.parse_args())))
