"""Assemble and check source archives for the five optional root binaries."""

import argparse
from hashlib import sha256, sha512
from io import BytesIO
import json
import os
from pathlib import Path
import re
import subprocess
from tarfile import open as open_tar
from tempfile import TemporaryDirectory
from zipfile import ZipFile

from startup.mo2native.settings_lock import sources
from startup.usvfsOptional2p.package import encode, verify, inputs as usvfs_inputs


REPO = Path(__file__).resolve().parents[2]
BUILD = Path("G:/skyrim-build/SkyrimStartup")
EVIDENCE = REPO / "verification"
DOC = REPO / "startup/suite/docs/OptionalSources.md"
MO2_ORIGINAL = "Mod.Organizer-2.5.2-src.7z"
MO2_ASSETS = {
    MO2_ORIGINAL: "835e7b218cb7f7b6d5c89f37d5dd17384804fa6dc849fa5200fa1576b3ef1dc8",
    "libbsarch-0.0.12.tar.gz": "ccfc3d9ee6628fa0530253d41e6142e1bd3c8bac74aeb663e5e3e78b97b808d3",
    "qtbase-v6.7.1.tar.gz": "d6950597ce1fc2e1cf374c3aa70c2d72532bb74150e9853d7127af86a8a6c7b4",
    "lz4-v1.9.4.tar.gz": "0b0e3aa07c8c063ddf40b082bdf7e37a1562bda40a0ff5272957f3e987e0e54b",
}


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def digest(body):
    return sha256(body).hexdigest()


def read_json(path):
    return json.loads(path.read_bytes())


def staged(files, path, name, expected):
    body = path.read_bytes()
    require(digest(body) == expected.lower(), f"Input drift: {path.name}")
    files[name] = body


def run(*args):
    return subprocess.check_output(args)


def port_archive(trees, tree):
    for repo in trees:
        found = subprocess.run(["git", "-C", repo, "cat-file", "-t", tree],
                               capture_output=True, check=False)
        if found.stdout.strip() == b"tree":
            return run("git", "-C", repo, "archive", "--format=zip", tree)
    raise ValueError(f"Missing registry tree {tree}")


def vcpkg_sources(files, shares, vcpkg, registries):
    downloads = vcpkg / "downloads"
    for share in shares:
        package = share.parent.name
        sbom = read_json(share)
        port = next(p for p in sbom["packages"] if p["SPDXID"] == "SPDXRef-port")
        tree = port["downloadLocation"].rsplit("@", 1)[1]
        prefix = f"dependencies/vcpkg/ports/{package}/"
        with ZipFile(BytesIO(port_archive(registries, tree))) as archive:
            for item in sbom["files"]:
                if not item["SPDXID"].startswith("SPDXRef-port-file-"):
                    continue
                name = item["fileName"].removeprefix("./")
                body = archive.read(name)
                expected = item["checksums"][0]["checksumValue"]
                if digest(body) != expected:
                    body = body.replace(b"\r\n", b"\n")
                if digest(body) != expected:
                    body = body.replace(b"\n", b"\r\n")
                require(digest(body) == expected,
                        f"Registry recipe drift: {package}/{name}")
                require(files.setdefault(prefix + name, body) == body,
                        f"Architecture recipe drift: {package}/{name}")
        for resource in sbom["packages"]:
            if not resource["SPDXID"].startswith("SPDXRef-resource-"):
                continue
            url = resource["downloadLocation"]
            if url.startswith("git+https://github.com/"):
                repo, ref = url.removeprefix("git+https://github.com/").rsplit("@", 1)
                name = f"{repo.replace('/', '-')}-{ref}.tar.gz"
            else:
                name = resource["packageFileName"]
            require(Path(name).name == name, f"Unexpected archive name: {name}")
            body = (downloads / name).read_bytes()
            expected = next(c["checksumValue"] for c in resource["checksums"]
                            if c["algorithm"] == "SHA512")
            require(sha512(body).hexdigest() == expected, f"Source archive drift: {name}")
            require(files.setdefault("dependencies/vcpkg/upstream/" + name, body) == body,
                    f"Architecture source drift: {name}")
        # Keep the published snapshot independent of this computer's directory layout.
        files[prefix + "provenance.json"] = json.dumps(
            {"port": port, "resources": [p for p in sbom["packages"]
                                        if p["SPDXID"].startswith("SPDXRef-resource-")]},
            indent=2, sort_keys=True).encode() + b"\n"


def usvfs(root, vcpkg, registries):
    local = usvfs_inputs(root)
    files = {name: body for name, body in local.items()
             if not name.startswith("manual/") and name != "SHA256SUMS"}
    files["binary-identity.json"] = (
        EVIDENCE / "usvfsOptional2p/revision1/package.json").read_bytes()
    shares = sorted(root.glob("x*/vcpkg_installed/*/share/*/vcpkg.spdx.json"))
    require(len({s.parent.name for s in shares}) >= 65, "Incomplete vcpkg package manifests")
    vcpkg_sources(files, shares, vcpkg, registries)
    for arch in ("x86", "x64"):
        files[f"dependencies/vcpkg/{arch}-status.txt"] = (
            root / arch / "vcpkg_installed/vcpkg/status").read_bytes()
    return files


def file_tree(root):
    return {p.relative_to(root).as_posix(): p.read_bytes()
            for p in root.rglob("*") if p.is_file()}


def mo2(root, assets, vcpkg, registries):
    local = REPO / ".local/moBuild138"
    upstream = local / "out/modorganizer_super"
    original = assets / MO2_ORIGINAL
    identity = read_json(EVIDENCE / "mo2native/settings-lock.json")["identity"]
    exe = root / "build/modorganizer/ModOrganizer.exe"
    files = {"binary-identity.json": json.dumps(identity, indent=2).encode() + b"\n"}
    require(digest(exe.read_bytes()) == identity["built_sha256"].lower(),
            "MO2 executable drift")
    for name in ("qtbase-v6.7.1.tar.gz", "lz4-v1.9.4.tar.gz"):
        expected = MO2_ASSETS[name]
        staged(files, assets / name, f"dependencies/{name}", expected)
    for name in (MO2_ORIGINAL, "libbsarch-0.0.12.tar.gz"):
        require(digest((assets / name).read_bytes()) == MO2_ASSETS[name],
                f"Input drift: {name}")
    with open_tar(assets / "libbsarch-0.0.12.tar.gz") as archive:
        for item in archive:
            if item.isfile() and not item.name.endswith(".dll"):
                relative = item.name.split("/", 1)[1]
                files["dependencies/libbsarch-0.0.12/" + relative] = archive.extractfile(item).read()
    staged(files, local / "boost_1_85_0.7z", "dependencies/boost_1_85_0.7z",
           "16d16b9658753117c1434e5450c5eac194957f4b6d0b390b9d07900d37c115a4")
    staged(files, vcpkg / "downloads/Microsoft-DirectXTex-oct2025.tar.gz",
           "dependencies/DirectXTex-oct2025.tar.gz",
           "d3de2f2de6209dcd468e3d29612488034601cdcc22f6f9976a836ace75f84991")
    # The package that this build linked.
    linked = re.search(r"^ZROOT:PATH=(.+)$", (root / "build/CMakeCache.txt").read_text(encoding="utf8"), re.M)[1]
    zlib = Path(linked) / "share/zlib"
    vcpkg_sources(files, [zlib / "vcpkg.spdx.json"], vcpkg, registries)
    files["notices/zlib.txt"] = (zlib / "copyright").read_bytes()
    files["notices/Boost.txt"] = (local / "deps/boost/LICENSE_1_0.txt").read_bytes()
    for name, pattern, title in (
            ("libbsarch-0.0.12.tar.gz", "*/LICENSE", "libbsarch.txt"),
            ("qtbase-v6.7.1.tar.gz", "*/LICENSES/BSD-3-Clause.txt", "Qt-BSD-3-Clause.txt"),
            ("qtbase-v6.7.1.tar.gz", "*/LICENSES/LGPL-3.0-only.txt", "Qt-LGPL-3.0.txt"),
            ("lz4-v1.9.4.tar.gz", "*/lib/LICENSE", "LZ4.txt")):
        files["notices/" + title] = run("tar", "-xOf", assets / name, pattern)
    with TemporaryDirectory(dir=assets) as pristine:
        components = ("modorganizer", "uibase", "archive", "githubpp", "bsatk", "esptk", "lootcli")
        run("tar", "-xf", original, "-C", pristine, *components)
        for component in components:
            source = file_tree(Path(pristine) / component)
            require(source and source == file_tree(upstream / component),
                    f"MO2 upstream drift: {component}")
            for name, body in source.items():
                require(Path(name).suffix.lower() not in {".dll", ".exe", ".pyd", ".pyc", ".lib"},
                        f"Unexpected binary in MO2 source: {component}/{name}")
                files[f"upstream/{component}/{name}"] = body
        files["LICENSE"] = (Path(pristine) / "modorganizer/LICENSE").read_bytes()
        source = Path(pristine) / "modorganizer/src"
        changed = sources(source)
        expected = file_tree(source)
        for name, generated in changed.items():
            expected[name] = generated.replace("\n", "\r\n").encode()
            files[f"changes/{name}"] = expected[name]
        require(expected == file_tree(root / "src"), "MO2 generated source drift")
    for name in ("CMakeLists.txt", "build-refresh.ps1", "settings_lock.py", "refresh.py",
                 "prepare.py", "generate.py", "definitions.py"):
        name = "startup/mo2native/" + name
        files["build/" + name] = (REPO / name).read_bytes()
    for name in ("archive.def", "uibase.def", "usvfs_x64.def"):
        files["build/imports/" + name] = (local / "imports" / name).read_bytes()
    headers = REPO / ".local/earlyViews128b/include/usvfs"
    for name, body in file_tree(headers).items():
        files["build/usvfs/include/usvfs/" + name] = body
    return files


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("build", "verify"))
    parser.add_argument("part", choices=("USVFS", "MO2"),
                        help="the published USVFS archive holds the notice of its own date, so a new build of it gets another name")
    parser.add_argument("--build-root", type=Path, default=BUILD)
    parser.add_argument("--assets", type=Path)
    parser.add_argument("--vcpkg", type=Path, default=Path.home() / "vcpkg")
    parser.add_argument("--registry-cache", type=Path,
                        default=Path(os.environ["LOCALAPPDATA"]) / "vcpkg/registries/git")
    args = parser.parse_args()
    root = args.build_root
    assets = args.assets or root / "boost/options/sources"
    registries = (args.vcpkg, args.registry_cache)
    if args.part == "USVFS":
        name, files = "USVFS-2P.1-Sources", usvfs(root / "usvfsOptional2p1", args.vcpkg, registries)
    else:
        name, files = "MO2-Refresh-Sources", mo2(root / "moLock/lock1", assets, args.vcpkg, registries)
    files["NOTICE.md"] = DOC.read_bytes()
    files["SHA256SUMS"] = "".join(f"{digest(body)}  {path}\n"
                                  for path, body in sorted(files.items())).encode()
    data = encode(files)
    output = assets / f"{name}-{digest(data)[:10].upper()}.zip"
    if args.mode == "build" and not output.exists():
        with output.open("xb") as destination:
            destination.write(data)
    require(digest(output.read_bytes()) == digest(data), f"Zip drift: {output.name}")
    verify(output.read_bytes(), files)
    print(f"{output.name} {digest(data)} {len(data)} bytes {len(files)} entries", flush=True)


if __name__ == "__main__":
    main()
