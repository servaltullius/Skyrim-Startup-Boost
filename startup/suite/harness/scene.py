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


def prepare(
    tag,
    folder,
    dll_sha,
    enabled,
    resave=False,
    personal=False,
    prior=None,
    reload=None,
    stock=False,
    stability=False,
    public=None,
    source=None,
):
    if not re.fullmatch(r"B[1-9][0-9]+", tag):
        raise ValueError("Expected a numbered trial")
    dst = Path(".local") / ("opt2p1" + tag)
    template = "B19" if resave else "B17"
    original = (Path(__file__).parents[1] / "NexusTrial.ini").read_bytes()
    if public and not (enabled or personal):
        unified = (Path(__file__).parents[1] / "Universal.ini").read_bytes()
        candidate = folder / "ActiveStartupSuite.ini"
        if candidate.is_file() and candidate.read_bytes() == unified:
            if unified.splitlines()[1:] != original.splitlines()[1:]:
                raise ValueError("Unexpected universal settings drift")
            original = unified
    if enabled:
        original = original.replace(b"[General]", b"[General]\r\nSceneRegistry=1", 1)
    files = render(template)
    if stock:
        if enabled or personal:
            raise ValueError("Stock run cannot enable overrides")
        archive = render("A9")
        for name in ("round.ps1", "run.ps1"):
            files[Path(name)] = archive[Path(name)].replace(b"'A9'", ("'" + tag + "'").encode())
        key = Path("run.ps1")
        lines = files[key].splitlines(keepends=True)
        assert sum(b"vfs.ps1" in x and b" install" in x for x in lines) == 1
        files[key] = b"".join(x for x in lines if not (b"vfs.ps1" in x and b" install" in x))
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
    if stock:
        key = Path("round.ps1")
        files[key] = files[key].replace(
            b"if($match.Count -ne 1 -or (Get-Digest $match[0].FileName) -ne $files[$n])",
            b"if($match.Count -eq 0){continue}; if($match.Count -gt 0)",
        )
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
    if stability:
        if not stock:
            raise ValueError("General load restricted to stock root trials")
        path = dst / "round.ps1"
        body = path.read_text()
        gate = "if($history[-1].within_two_cores){break}"
        if body.count(gate) != 1:
            raise ValueError("Missing CPU gate")
        path.write_bytes(
            body.replace(
                gate,
                "if($history[-1].within_two_cores -or ($history.Count -ge 3 -and $history[-1].background_cores -le 6)){break}",
            ).encode()
        )
        (dst / "stability-only.txt").write_text("Exclude from G2; general load stability only.")
    if public:
        from .public import isolate

        if not stock or reload or resave:
            raise ValueError("Use stock roots and isolated public modes")
        isolate(dst, tag, public, source)
    return dst


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("tag")
    p.add_argument("folder", type=Path)
    p.add_argument("dll_sha")
    p.add_argument("--enabled", action="store_true")
    p.add_argument("--resave", action="store_true")
    p.add_argument("--personal", action="store_true")
    p.add_argument("--stock", action="store_true")
    p.add_argument("--stability", action="store_true")
    p.add_argument("--public")
    p.add_argument("--source")
    p.add_argument("--prior")
    p.add_argument("--reload")
    print(prepare(**vars(p.parse_args())))
