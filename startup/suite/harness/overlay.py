"""Optional local, hash-pinned MO2 overrides for the measured personal setup."""

import hashlib
from pathlib import Path
import re

STOCK = {
    "modex.dll": "F8DC4AF473B89131EECBDBE1FF19E33149B22FF73FCBB035FE5BBCE0DD4BD712",
    "pglite.dll": "51595D65A3853C30BEC3DACC7AA792F23ACE5BFDDA476CC801438FA888E1107D",
}
MARK = "2A92174B1122E287EDB7FC24536CF716814DB2125EE83D00B7AF3A74900E5EAD"
PINS = {
    "Modex.dll": "773841B1A9E9923739250E03D35A738F4E5F41F01D9B59615B2C19CC68E8F927",
    "PGLite.dll": "DBB803483EF593AD18C8B1267B38B3D4F3D248A0BF4A1A70CAFB6D41EBB1253E",
    "ModexRecords.fast": MARK,
    **{"SkyrimStartup" + k + ".fast": MARK for k in ("Proof", "Groups", "Ordered", "Patterns", "Reuse")},
}


OAR = {
    "OpenAnimationReplacer.dll": "3935B6603A17E1FADC33FAE125720B77BDF175C3EE97C1E7D0BEBA10B0780478",
    "OARStartup.fastAhead": MARK,
    "OARStartup.fastSort": MARK,
}


def payload(folder):
    if any((folder / name).exists() for name in OAR):
        return PINS | OAR
    return PINS


def overlay(files, folder, prior):
    expected_files = payload(folder)
    originals = STOCK.copy()
    if "OpenAnimationReplacer.dll" in expected_files:
        originals["openanimationreplacer.dll"] = (
            "A433CF83AF7878DCAD14177FD6FF209FBE5DBA5059741F18B4DF82E24400AF4E"
        )
    if prior and not re.fullmatch(r"B[1-9][0-9]+", prior):
        raise ValueError("Invalid prior run")
    pins = {}
    for name, expected in expected_files.items():
        raw = (folder / name).read_bytes()
        if hashlib.sha256(raw).hexdigest().upper() != expected:
            raise ValueError("Override identity drift: " + name)
        pins[name] = (expected, len(raw))

    def edit(name, before, after):
        key = Path(name)
        body = files[key].decode()
        if body.count(before) != 1:
            raise ValueError("Harness mismatch: " + name)
        files[key] = body.replace(before, after).encode()

    edit("check.py", "FILES = {", "FILES = {**" + repr(pins) + ",")
    edit(
        "check.py",
        "    present = sorted(forbidden.intersection(prov))",
        f"""
    originals = {originals!r}
    for name, expected in originals.items():
        assert len(prov[name])==1 and prov[name][0]['sha256']==expected, name
        assert not (ROOT/'overwrite/SKSE/Plugins'/name).exists()
    present = sorted(forbidden.intersection(prov)-originals.keys())""",
    )
    edit(
        "common.ps1",
        "$files=[ordered]@{",
        "$files=[ordered]@{"
        + "".join(f"\n    '{name}'='{sha}'" for name, sha in expected_files.items()),
    )
    # The Modex receipt is produced by the previous run. Back up the user's log
    # and restore it on exit, including failed runs, exactly as for the loader.
    for name, end in (("init.ps1", "$registered=@("), ("finish.ps1", "$delta=Get-IniDelta")):
        body = files[Path(name)].decode()
        start = body.index('$optional="ActiveStartupSuite.Loader.log"')
        block = body[start : body.index(end, start)]
        edit(
            name,
            end,
            block.replace("ActiveStartupSuite.Loader", "Modex")
            .replace("optional-before", "Modex-before")
            .replace("optional-after", "Modex-after")
            + end,
        )
    if prior:
        edit(
            "round.ps1",
            "    $history=@()",
            r"""
    $beforeModex=Read-Record "$t\Modex-before.json"
    $last=".local/opt2p1PRIOR/B1"
    if (!$beforeModex.exists -or (Get-Digest "$logdir\Modex.log") -ne $beforeModex.sha256 -or
        (Get-Digest "$last/logs/Modex.log") -ne (Read-Record "$last/hashes.json").Modex -or
        !(Read-Record "$last/complete.json").ready) {throw 'Unverified Modex input'}
    [IO.File]::Copy("$last/logs/Modex.log","$logdir\Modex.log",$true)
    $history=@()""".replace("PRIOR", prior),
        )
    edit(
        "round.ps1",
        '    Write-Record "$d\\logs.json" $archive',
        r"""
    if(!$archive['PGLite.log'].current){throw 'Missing PGLite log'}
    $protected=[Security.Cryptography.ProtectedData]::Protect([IO.File]::ReadAllBytes("$logdir\PGLite.log"),$null,'CurrentUser')
    [IO.File]::WriteAllBytes("$d\logs\PGLite.log.dpapi",$protected)
    Write-Record "$d\logs.json" $archive""",
    )
