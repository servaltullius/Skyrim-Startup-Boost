"""Build the offline RC 18 installer and publishable Full kit from pinned packages.
Run from repo root with Python -m startup.suite.options.package_full BASE OUT.
RC 18 ships the core 1.2.4.0 of RC 17 with Setup 15 and a new ModOrganizer.exe. The core packages come from
fullRC17/release, the result goes to fullRC18/release.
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
FULL = "Boost-Full-1.2.4.0-rc.18.zip"
CORE = "Skyrim-Startup-Boost-SKSE-1.2.4.0-rc.17-MO2.zip"
CS = ("Boost.cs", "Setup.cs", "SetupPlan.cs", "RunResults.cs", "SetupScene.cs", "SetupWindow.cs")
ASSETS = ("SetupWindow.xaml", "Setup.ico")  # Embedded in the EXE.
INPUTS = {
    CORE: "f8296f8c5a8a8a429b30fe9a2166b2da59027c6b894d9d323b059b514c45196f",
    "Boost-1.2.4.0-rc.17-Sources.zip": "6e40030cc79864b098c2a38bb38b1f6850acd1b69adbd7f1e4792fa1235b5a5d",
    "Boost-Dependencies-1.2.3.14.zip": "42726d5dfce844329c7ffdc6f58ca026568081526e8eae737d8b114aef957a8e",
    "MO2-Refresh-Sources-A6FFB9E9E9.zip": "a6ffb9e9e94f5e80b30addca358c65204b96ab5b38dab73474aa14c25d147c8a",
    "USVFS-2P.1-Sources-CDA6FB205B.zip": "cda6fb205b5080a4fb4980ae60c7ae2cdbafdf04accae94329d82a6d72eaca57",
}
OLDER_MO2 = {"73F34ADE32E5100B83116F0837B90EB080FCB726F8FAFD2AC93757FA1371C1A8": "moAlways/build/modorganizer/ModOrganizer.exe"}
OLD = "6610efd8b8f568b35a786808bd3a33c8c175c2de503bb53edf9653396e63f54e"


def digest(data):
    return hashlib.sha256(data).hexdigest()


def require(ok, message):
    if not ok:
        raise ValueError(message)

# SKSE releases that Setup accepts next to the recommended one, as version, loader and DLL.
OLDER_SKSE = {"1.6.1170": [("2.2.6", "730C2743F6871FBAEB8606C1D3B7A55FECA045C3D74858A41B0C6D03CD989FBC",
                            "C9A2C8A80DF6BF2372C5F49468BB2E5AB67786157265B6F29ECE9F4EAC075D54")]}


def pins(core):
    require(opts.sha(core).lower() == INPUTS[CORE], "Core package drift")
    trials = opts.release_trials()
    originals, labels = opts.load_originals(trials)
    earlier, older = opts.load_earlier(trials)
    head = opts.pins_source("MO2 Refresh + USVFS 2P.1", "1.2.4.0 RC 18", list(trials), originals, trials, labels,
                            {**opts.load_programs(), **opts.load_boosted(trials), **older}, earlier)
    with zipfile.ZipFile(core) as archive:
        files = {n: digest(archive.read(n)).upper() for n in archive.namelist()}
    previous = [nexus.BUILDS[v] + " " + ini for v, ini in (
        (nexus.RC16, nexus.RC14_INI), (nexus.RC15, nexus.RC14_INI), (nexus.RC14, nexus.RC14_INI), (nexus.RC13, nexus.TEST7_INI), (nexus.RC12, nexus.TEST7_INI), (nexus.RC10, nexus.TEST7_INI), (nexus.RC8, nexus.TEST7_INI), (nexus.RC4, nexus.TEST7_INI), (nexus.RC3, nexus.TEST7_INI), (nexus.RC2, nexus.TEST7_INI), (nexus.TEST7, nexus.TEST7_INI), (nexus.RC1, nexus.TEST7_INI),
        (nexus.TEST6, nexus.TEST6_INI),
        (nexus.UNIVERSAL, "147A008B171A45A58A49C24DD7CF5A8E07D7AE028A995C311AC5E79F95FBF23C"))]
    fixtures = json.loads(Path("verification/suitePhase3/rc2.json").read_bytes())["fixtures"]
    games = {}
    for key, runtime, skse in (("se", "1.5.97", "2.0.20"), ("prev", "1.6.1170", "2.2.8"),
                                ("ae", "1.7.104", "2.3.1")):
        game = fixtures[key]
        library = next(n for n in game if n.startswith("version") and n.endswith(".bin"))
        library_dll = "skse64_" + runtime.replace(".", "_") + ".dll"
        releases = [(skse, game["skse64_loader.exe"].upper(), game[library_dll].upper()), *OLDER_SKSE.get(runtime, [])]
        games[game["SkyrimSE.exe"].upper()] = [runtime, library, game[library].upper(), *(x for r in releases for x in r)]

    def array(items):
        return "new string[]{" + ", ".join(map(json.dumps, items)) + "}"

    lines = [head, 'internal static class FullPins {',
             '    public static readonly string[] Previous = ' + array(previous) + ';',
             # The ones that start with FasterSaveAndStartupLoading 2.1.0 and Modex.
             '    public static readonly string[] Sound = ' + array([nexus.BUILDS[v] + " " + nexus.RC14_INI for v in (nexus.RC16, nexus.RC15)]) + ';']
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
    resources = {n: base / (opts.MO2 if n == "ModOrganizer.exe" else "usvfsOptional2p1/candidate") / n for n in trials}
    for name, file in resources.items():
        require(opts.sha(file) == trials[name], name)
    opts.load_boosted(trials, resources)
    opts.load_earlier(trials, {digest: base / file for digest, file in OLDER_MO2.items()})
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
    out = base / "fullRC18/release/github"
    out.mkdir(parents=True, exist_ok=True)
    require({p.name for p in out.iterdir()} <= {*INPUTS, FULL, "SHA256.txt"}, "Unexpected public files")
    for n, expected in INPUTS.items():
        src = (base / "boost/options/sources" if n.startswith(("MO2-", "USVFS-")) else release / "publish") / n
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
    payload["Docs/RC17.md"] = (SOURCE.parent / "docs/RC17.md").read_bytes()
    payload["Docs/NOTICE.md"] = (SOURCE.parent / "docs/OptionalSources.md").read_bytes()
    payload["README.md"] = (SOURCE / "Full.md").read_bytes()
    payload[EXE] = (dest / EXE).read_bytes()
    payload["SHA256.txt"] = "".join(digest(payload[n]) + "  " + n + "\n" for n in sorted(payload)).encode()
    with zipfile.ZipFile(out / FULL, "w") as z:
        for name in [EXE, *sorted(set(payload) - {EXE})]:
            z.writestr(zipfile.ZipInfo(name, (2026, 12, 31, 0, 0, 0)), payload[name], zipfile.ZIP_DEFLATED, 9)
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
    directory = args.base / "fullRC17/release"
    if not args.package_only:
        build(args.base, args.dest, directory / "publish" / CORE)
    if not args.compile_only:
        package(args.base, args.dest, directory)
