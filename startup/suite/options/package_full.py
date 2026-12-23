"""Build the offline RC 9 installer and publishable Full kit from pinned packages.
Run from repo root with Python -m startup.suite.options.package_full BASE OUT.
RC 9 ships the unchanged RC 8 core 1.2.3.8 with Setup 6. The core is read from fullRC8/release, the kit is written to fullRC9/release.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import zipfile

from startup.suite import package_nexus as nexus
from startup.suite.options import build_options as opts

SOURCE = Path(__file__).parent
EXE = "설치 시작 - Start Setup.exe"
FULL = "Boost-Full-1.2.3.8-rc.9.zip"
CORE = "Skyrim-Startup-Boost-SKSE-1.2.3.8-rc.8-MO2.zip"
CS = ("Boost.cs", "Setup.cs", "SetupPlan.cs", "RunResults.cs", "SetupScene.cs", "SetupWindow.cs")
ASSETS = ("SetupWindow.xaml", "Setup.ico")  # Embedded in the EXE.
INPUTS = {
    CORE: "91b582ba2bfd39a9dc0d953379aa833fa89956a9765ec1f86f7418e9272f7b20",
    "Boost-1.2.3.8-rc.8-Sources.zip": "5aa3afac848490a558d72f248c4f4453711d2c08503998d584cea228d56103f8",
    "Boost-Dependencies-1.2.3.1.zip": "19b4c857ad3edfb7685a91a6872fce144eed72f36e4671a5d745fc6f95e74605",
    "MO2-Refresh-Sources-B431433C54.zip": "b431433c54e90901230d875a975a3dd247d7162fafdf4619fd8882c53aaed8f8",
    "USVFS-2P.1-Sources-CDA6FB205B.zip": "cda6fb205b5080a4fb4980ae60c7ae2cdbafdf04accae94329d82a6d72eaca57",
}
OLD = "6610efd8b8f568b35a786808bd3a33c8c175c2de503bb53edf9653396e63f54e"


def digest(data):
    return hashlib.sha256(data).hexdigest()


def require(ok, message):
    if not ok:
        raise ValueError(message)


def pins(core):
    require(opts.sha(core).lower() == INPUTS[CORE], "Core package drift")
    trials = opts.release_trials()
    originals, labels = opts.load_originals(trials)
    head = opts.pins_source("MO2 Refresh + USVFS 2P.1", "1.2.3.8 RC 9",
                            list(trials), originals, trials, labels, opts.load_programs())
    with zipfile.ZipFile(core) as archive:
        files = {n: digest(archive.read(n)).upper() for n in archive.namelist()}
    previous = [nexus.BUILDS[v] + " " + ini for v, ini in (
        (nexus.RC4, nexus.TEST7_INI), (nexus.RC3, nexus.TEST7_INI), (nexus.RC2, nexus.TEST7_INI), (nexus.TEST7, nexus.TEST7_INI), (nexus.RC1, nexus.TEST7_INI),
        (nexus.TEST6, nexus.TEST6_INI),
        (nexus.UNIVERSAL, "147A008B171A45A58A49C24DD7CF5A8E07D7AE028A995C311AC5E79F95FBF23C"))]
    fixtures = json.loads(Path("verification/suitePhase3/rc2.json").read_bytes())["fixtures"]
    games = {}
    for key, runtime, skse in (("se", "1.5.97", "2.0.20"), ("prev", "1.6.1170", "2.2.8"),
                                ("ae", "1.7.104", "2.3.1")):
        game = fixtures[key]
        library = next(n for n in game if n.startswith("version") and n.endswith(".bin"))
        library_dll = "skse64_" + runtime.replace(".", "_") + ".dll"
        games[game["SkyrimSE.exe"].upper()] = [runtime, game["skse64_loader.exe"].upper(),
                                               game[library_dll].upper(), library, game[library].upper(), skse]

    def array(items):
        return "new string[]{" + ", ".join(map(json.dumps, items)) + "}"

    lines = [head, 'internal static class FullPins {',
             '    public static readonly string[] Previous = ' + array(previous) + ';']
    for name, values, kind, fmt in (("Files", files, "string", json.dumps),
                                    ("Games", games, "string[]", array)):
        t = f"Dictionary<string,{kind}>"
        lines.append(f"    public static readonly {t} {name} = new {t} {{")
        lines.extend(f'        {{"{k}",{fmt(v)}}},' for k, v in values.items())
        lines.append("    };")
    return "\n".join([*lines, "}", ""])


def build(base, dest, core):
    dest.mkdir(exist_ok=True, parents=True)
    trials = opts.release_trials()
    opts.load_originals(trials, base / "manager5/originals")
    opts.load_programs(base / "manager5/originals")
    resources = {n: base / ("moAlways/build/modorganizer" if n == "ModOrganizer.exe"
                             else "usvfsOptional2p1/candidate") / n for n in trials}
    for name, file in resources.items():
        require(opts.sha(file) == trials[name], name)
    resources["Core.zip"] = core
    resources.update({n: SOURCE / n for n in ASSETS})
    generated = dest / "Pins.cs"
    generated.write_bytes(pins(core).encode())
    framework = Path(os.environ["WINDIR"]) / "Microsoft.NET/Framework64/v4.0.30319"
    subprocess.run([str(framework / "csc.exe"), "/nologo", "/codepage:65001", "/target:winexe", "/platform:x64",
                    "/optimize+", "/debug-", "/define:FULL_SETUP", "/r:System.IO.Compression.dll",
                    "/lib:" + str(framework / "WPF"), "/r:PresentationFramework.dll,PresentationCore.dll,WindowsBase.dll,System.Xaml.dll",
                    "/win32icon:" + str(SOURCE / "Setup.ico"),
                    "/out:" + str(dest / EXE), *[f"/resource:{p},{n}" for n, p in resources.items()],
                    str(generated), *[str(SOURCE / n) for n in CS]], check=True)
    (dest / "build.json").write_text(json.dumps({p.name: opts.sha(p) for p in
        [dest / EXE, generated, *[SOURCE / n for n in (*CS, *ASSETS)]]}), encoding="utf8")
    print(EXE, opts.sha(dest / EXE))


def package(base, dest, release):
    prior = base / "release7/publish"
    out = base / "fullRC9/release/github"
    out.mkdir(parents=True, exist_ok=True)
    require({p.name for p in out.iterdir()} <= {*INPUTS, FULL, "SHA256.txt"}, "Unexpected public files")
    for n, expected in INPUTS.items():
        src = (prior if n.startswith(("MO2-", "USVFS-")) else release / "publish") / n
        require(opts.sha(src).lower() == expected, n)
        if not (out / n).exists():
            shutil.copyfile(src, out / n)
        require(opts.sha(out / n).lower() == expected, "Public copy drift: " + n)
    old = prior / "Boost-Full-Test7.zip"
    require(opts.sha(old).lower() == OLD, old)
    require((dest / "Pins.cs").read_bytes() == pins(out / CORE).encode(), "Pin drift")
    require(json.loads((dest / "build.json").read_bytes()) == {p.name: opts.sha(p) for p in
            [dest / EXE, dest / "Pins.cs", *[SOURCE / n for n in (*CS, *ASSETS)]]}, "Recompile installer")
    with zipfile.ZipFile(old) as archive:
        payload = {n: archive.read(n) for n in archive.namelist()
                   if n.startswith("Docs/") and not n.startswith("Docs/Manager/")}
    payload.update({"Docs/Manager/" + n: (SOURCE / n).read_bytes()
                    for n in (*CS, *ASSETS, "originals.json", "build_options.py", "package_full.py", "qa_full.ps1")})
    payload["Docs/Manager/Pins.cs"] = (dest / "Pins.cs").read_bytes()
    payload["Manual/" + CORE] = (out / CORE).read_bytes()
    payload["Docs/RC8.md"] = (SOURCE.parent / "docs/RC8.md").read_bytes()
    payload["README.md"] = (SOURCE / "Full.md").read_bytes()
    payload[EXE] = (dest / EXE).read_bytes()
    payload["SHA256.txt"] = "".join(digest(payload[n]) + "  " + n + "\n" for n in sorted(payload)).encode()
    with zipfile.ZipFile(out / FULL, "w") as z:
        for name in [EXE, *sorted(set(payload) - {EXE})]:
            z.writestr(zipfile.ZipInfo(name, (2026, 12, 23, 0, 0, 0)), payload[name], zipfile.ZIP_DEFLATED, 9)
    with zipfile.ZipFile(out / FULL) as z:
        require(len(z.infolist()) == len(payload) and all(z.read(n) == data for n, data in payload.items()),
                "Full payload mismatch")
    (out / "SHA256.txt").write_bytes("".join(opts.sha(out / n).lower() + "  " + n + "\n"
                                              for n in sorted([FULL, *INPUTS])).encode())
    print(FULL, opts.sha(out / FULL))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("base", type=Path)
    parser.add_argument("dest", type=Path)
    parser.add_argument("--package-only", action="store_true")
    parser.add_argument("--compile-only", action="store_true")
    args = parser.parse_args()
    directory = args.base / "fullRC8/release"
    if not args.package_only:
        build(args.base, args.dest, directory / "publish" / CORE)
    if not args.compile_only:
        package(args.base, args.dest, directory)
