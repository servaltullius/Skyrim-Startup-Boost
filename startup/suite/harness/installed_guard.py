"""Read-only installed inputs, isolated profiles and journalled recovery for live trials."""

from pathlib import Path
import hashlib
import json
import os
import re
import shutil

from . import diagnostics, save_guard


def require(ok, message):
    if not ok:
        raise ValueError(message)


def read(path):
    return json.loads(path.read_bytes())


def record(path, value):
    data = json.dumps(value, ensure_ascii=False, indent=2).encode()
    if path.exists():
        raise FileExistsError(path)
    part = path.with_name(path.name + ".part")
    with part.open("wb") as f:
        f.write(data)
        f.flush()
        os.fsync(f.fileno())
    os.rename(part, path)  # A record is there completely or not at all.


def exact(path):
    diagnostics.regular(path)
    require(path.resolve() == path.absolute(), "Indirect path")
    return path


def redirected(local):
    """Files that a packaged desktop app replaces with its own private copy.

    The game and MO2 start outside the package and keep using the real files, so a
    trial run from inside would read stale state and restore the wrong copy.
    """
    private = re.compile(r"[\\/]Packages[\\/][^\\/]+[\\/]LocalCache(?:[\\/]|$)", re.IGNORECASE)
    files = [local / "devbench/se/runtime.json"]
    for name in ("SkyrimStartup", "Skyrim Special Edition"):
        files.extend((local / name).rglob("*"))
    return [p for p in files if p.exists() and private.search(os.path.realpath(p))]


def sha(path):
    return diagnostics.digest(path)


def copy_file(src, dest):
    exact(src)
    exact(dest)
    require(src.is_file() and not dest.exists(), "Copy input or destination")
    with src.open("rb") as s, dest.open("xb") as d:
        shutil.copyfileobj(s, d)
    shutil.copystat(src, dest)
    require(not src.samefile(dest) and dest.stat().st_nlink == 1 and sha(src) == sha(dest), "Copy drift")


def profile_copy(source, staged, name, mod, save, slot):
    """Never activate two suites. Substitute the original provider at its exact priority."""
    for p in (source.parent, source, source / "saves", staged):
        exact(p)
    require(not staged.exists() and name != mod, "Existing stage or ambiguous provider")
    for s in (name, mod, save, slot):
        require(s and s not in (".", "..") and Path(s).name == s and not re.search(r'[:/\\\r\n]', s),
                "Unsafe component")
    flags = (source / "settings.ini").read_text(encoding="utf-8-sig")
    for key in ("LocalSaves", "LocalSettings"):
        require(re.findall(r"(?im)^\s*" + key + r"\s*=\s*(\S+)", flags) == ["true"], "Non-local profile")
    listing = staged / "modlist.txt"
    raw = exact(source / "modlist.txt").read_bytes().splitlines(keepends=True)
    names = [line.decode("utf-8-sig")[1:].strip().casefold() for line in raw]
    positions = [i for i, line in enumerate(raw) if line.rstrip(b"\r\n") == ("+" + name).encode()]
    require(len(positions) == names.count(name.casefold()) == 1 and mod.casefold() not in names,
            "Missing installed suite, duplicate, or QA collision")
    for ext in save_guard.SAVE_SUFFIXES:
        src = exact(source / "saves" / (save + ext))
        require(src.is_file() and src.stat().st_size and not (source / "saves" / (slot + ext)).exists(),
                "Invalid save pair or alias collision")
    staged.mkdir()
    for p in source.iterdir():
        if p.name != "saves":
            copy_file(p, staged / p.name)
    require(listing.read_bytes() == b"".join(raw), "Profile changed while copying")
    i, = positions
    raw[i] = raw[i].replace(name.encode(), mod.encode())
    listing.write_bytes(b"".join(raw))
    dst = staged / "saves"
    dst.mkdir()
    diagnostics.each(lambda f: copy_file(f, dst / f.name), list((source / "saves").iterdir()))
    for ext in save_guard.SAVE_SUFFIXES:
        src = dst / (save + ext)
        require(src.stat().st_size > 0, "Empty save pair")
        copy_file(src, dst / (slot + ext))


def verify_pair(source, clone, save, slot):
    pair = {}
    for ext in save_guard.SAVE_SUFFIXES:
        s = exact(source / "saves" / (save + ext))
        p = exact(clone / "saves" / (slot + ext))
        require(p.stat().st_nlink == 1 and p.stat().st_size and not s.samefile(p) and sha(s) == sha(p),
                "Isolated save changed or linked")
        pair[ext] = sha(p)
    return pair


def normal_ini(before, after, profile, clone):
    """Only the selected QA profile and one EndorseAll counter increment are ours."""
    selector = b"selected_profile=@ByteArray(" + profile.encode() + b")"
    other = b"selected_profile=@ByteArray(" + clone.encode() + b")"
    selection = re.compile(rb"(?m)^selected_profile=[^\r\n]*(?=\r?$)")
    if selection.findall(before) != [selector] or selection.findall(after) not in ([selector], [other]):
        return False
    after = selection.sub(lambda _: selector, after)
    rx = re.compile(rb"(?m)^EndorseAll\\launchCount=([0-9]+)(?=\r?$)")
    a, = rx.finditer(before)
    b, = rx.finditer(after)
    return (int(b[1]) - int(a[1]) in (0, 1) and
            after[:b.start(1)] + a[1] + after[b.end(1):] == before)


def observed_file(path):
    exact(path)
    if not path.exists():
        return None
    old = path.stat()
    value = sha(path)
    st = path.stat()
    require((old.st_size, old.st_mtime_ns, old.st_ino) == (st.st_size, st.st_mtime_ns, st.st_ino)
            and st.st_nlink == 1, "Concurrent or linked runtime file")
    return [st.st_size, st.st_mtime_ns, value, st.st_ino]


def install_recovery(path, tmp, displaced, expected):
    """On Windows rename refuses a pre-existing target. Pin the actual displaced file before publishing."""
    if path.exists():
        require(not displaced.exists() and observed_file(path) == expected, "Concurrent write")
        path.rename(displaced)
    if displaced.exists():
        if observed_file(displaced) != expected:
            if not path.exists():
                displaced.rename(path)
            raise ValueError("Concurrent write while moving")
    else:
        require(expected is None, "Original file not retained")
    require(not path.exists(), "New writer at restore target")
    tmp.rename(path)


def restore_file(path, original, backup, observed, held):
    """Restore a pinned first observation, preserving a verified copy of the entire runtime change."""
    exact(path)
    require(sha(backup) == original[0], "Bad backup")
    current = observed_file(path)
    if current and current[2] == original[0] and current[1] == original[1]:
        return
    tmp = exact(path.with_name(".boost-" + held.name + ".restore") if held.drive != path.drive
                else held.with_suffix(".restore"))
    displaced = exact(tmp.with_suffix(".displaced"))
    previous = observed_file(displaced) if displaced.exists() else current
    if isinstance(observed, str):
        require(previous and previous[2] == observed, "Concurrent write")
        observed = previous
    require(previous == observed, "Concurrent write")
    if not previous or previous[2] != original[0] or displaced.exists():
        if previous:
            if not held.exists():
                copy_file(displaced if displaced.exists() else path, held)
            require(sha(held) == previous[2], "Changed recovery copy")
        if not tmp.exists():
            copy_file(backup, tmp)
        require(sha(tmp) == original[0] and tmp.stat().st_nlink == 1, "Restore drift")
        os.utime(tmp, ns=(tmp.stat().st_atime_ns, original[1]))
        install_recovery(path, tmp, displaced, observed)
        if displaced.exists():
            require(observed_file(displaced) == observed and sha(held) == observed[2], "Verify displaced file")
            displaced.unlink()  # identical, isolated recovery duplicate
    else:
        require(observed_file(path) == observed, "Timestamp changed")
        os.utime(path, ns=(path.stat().st_atime_ns, original[1]))
    require(sha(path) == original[0] and path.stat().st_mtime_ns == original[1], "Failed restoration")


def owned_move(src, dest, identity):
    exact(src)
    exact(dest)
    if not src.exists():
        require(dest.is_dir() and dest.stat().st_ino == identity, "Missing owned folder")
        return
    require(src.is_dir() and src.stat().st_ino == identity and not dest.exists(), "Foreign directory")
    src.rename(dest)
    require(dest.stat().st_ino == identity, "Move verification failed")


def stamp(p):
    return [sha(p), p.stat().st_mtime_ns]


def without_wsl(paths):
    """Drop the WSL shares that an editable install puts on the module path.

    A stopped distribution fails every later import, also the ones that end the game (T436).
    """
    return [p for p in paths if not p.lower().startswith(("\\\\wsl.localhost\\", "\\\\wsl$\\"))]


def fingerprint(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True).encode()).hexdigest()


MISSING = frozenset({"rimimpactofplayer.esp", "rimimpactofmob.esp", "maxsupoise.esp"})
WARNING = ("다음의 콘텐츠가 존재하지 않습니다.\n\nrimimpactofplayer.esp\nrimimpactofmob.esp\nMaxsuPoise.esp\n\n"
           "이용 불가능한 객체가 생길 수 있습니다. 계속하시겠습니까?")


def exact_warning(prompt):
    return (prompt.get("messageBoxOpen") is True and prompt.get("buttons") == ["네", "아니오"] and
            prompt.get("bodyText", "").replace("\r\n", "\n") == WARNING)


def missing_plugins(save, profile, game):
    """Read the Skyrim SE save masters in memory. Never rewrite the ESS or co-save."""
    import struct
    import lz4.block

    data = exact(save).read_bytes()
    require(data[:13] == b"TESV_SAVEGAME", "Invalid ESS")
    header, version = struct.unpack_from("<II", data, 13)
    require(40 <= header <= 65536 and version == 12, "Unexpected ESS format")
    end = 17 + header
    width, height, compression = struct.unpack_from("<IIH", data, end - 10)
    payload = end + width * height * 4
    require(compression == 2 and payload + 8 <= len(data), "Expected LZ4 screenshot header")
    size, packed = struct.unpack_from("<II", data, payload)
    require(0 < size <= 256 * 1024**2 and 0 < packed <= len(data) - payload - 8, "Invalid ESS block")
    body = lz4.block.decompress(data[payload + 8:payload + 8 + packed], uncompressed_size=size)
    require(len(body) == size and body[0] >= 78, "Unexpected ESS body")
    limit = struct.unpack_from("<I", body, 1)[0] + 5
    require(5 < limit <= len(body), "Incomplete plugin table")
    offset = 5
    listed = set()
    for fmt in ("<B", "<H"):
        count = struct.unpack_from(fmt, body, offset)[0]
        offset += struct.calcsize(fmt)
        for _ in range(count):
            n = struct.unpack_from("<H", body, offset)[0]
            offset += 2
            require(n and offset + n <= limit, "Truncated master name")
            name = body[offset:offset+n]
            try:
                text = name.decode("utf-8")
            except UnicodeDecodeError:
                text = name.decode("cp1252")
            listed.add(text.casefold())
            offset += n
    require(offset == limit, "Unexpected master format")
    active = {"skyrim.esm", "update.esm", "dawnguard.esm", "hearthfires.esm", "dragonborn.esm"}
    active.update(s.strip().casefold() for s in exact(game / "Skyrim.ccc").read_text(encoding="utf-8-sig").splitlines()
                  if s.strip())
    active.update(s[1:].strip().casefold() for s in exact(profile / "plugins.txt").read_text(
        encoding="utf-8-sig").splitlines() if s.startswith("*"))
    return listed - active
