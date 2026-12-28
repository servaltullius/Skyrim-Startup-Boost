"""Content-addressed recovery copies for the four rotating diagnostic directories."""

from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import hashlib
import os
import json
import shutil
import sys


def regular(path):
    if path.is_symlink() or path.is_junction():
        raise ValueError("Linked diagnostic path")


def digest(path):
    regular(path)
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


WORKERS = 4  # The cores of one game turn. Reading and hashing leave the interpreter free.


def each(function, items):
    """The results in order. The first failure is raised, so no item can be left out unnoticed."""
    with ThreadPoolExecutor(WORKERS) as pool:
        return list(pool.map(function, items))


DIRECT_BLOCK = 1024 * 1024


def direct_digest(path, size):
    """Full SHA-256 without admitting multi-GiB dump sets to the launch file cache."""
    import mmap
    import win32con
    import win32file

    regular(path)
    info = path.stat()
    if info.st_size != size:
        raise ValueError("Diagnostic size changed")
    if size < DIRECT_BLOCK:
        return digest(path)
    # Page-aligned buffer, sector-multiple requests including the last one.
    # Hash only the returned bytes. Reject short reads or a changing file.
    flags = win32con.FILE_FLAG_NO_BUFFERING | win32file.FILE_FLAG_OPEN_REPARSE_POINT
    handle = win32file.CreateFile(str(path), win32con.GENERIC_READ, win32con.FILE_SHARE_READ,
                                  None, win32con.OPEN_EXISTING, flags, None)
    try:
        if (win32file.GetFileInformationByHandle(handle)[0] & win32con.FILE_ATTRIBUTE_REPARSE_POINT
                or win32file.GetFileSize(handle) != size or not os.path.samestat(info, path.stat())):
            raise ValueError("Different diagnostic file")
        value = hashlib.sha256()
        with mmap.mmap(-1, DIRECT_BLOCK) as block:
            for offset in range(0, size, DIRECT_BLOCK):
                status, part = win32file.ReadFile(handle, block)
                if status or len(part) != min(DIRECT_BLOCK, size - offset):
                    raise ValueError("Incomplete diagnostic read")
                value.update(part)
                del part
        if win32file.GetFileSize(handle) != size or path.stat().st_mtime_ns != info.st_mtime_ns:
            raise ValueError("Diagnostic changed during read")
        return value.hexdigest()
    finally:
        handle.Close()


def files(base):
    regular(base)
    for p in base.rglob("*"):
        regular(p)
        if p.is_file():
            yield p


def mirror(action, trial, archive, roots, *, direct=False):
    regular(archive)
    archive.mkdir(exist_ok=True)
    manifest = trial / "diagnostic-backup.json"
    if action == "before":
        def hashed(path, size):
            return direct_digest(path, size) if direct else digest(path)

        found = []
        for label, base in roots.items():
            if not base.is_dir():
                raise ValueError("Missing diagnostics")
            found += [(label + "/" + p.relative_to(base).as_posix(), p, p.stat()) for p in files(base)]
        hashes = each(lambda x: hashed(x[1], x[2].st_size), found)
        # Files with the same content share one copy, so only one thread makes them.
        for (_, p, _), sha in zip(found, hashes):
            q = archive / sha
            if not q.exists():
                with p.open("rb") as src, q.open("xb") as dst:
                    shutil.copyfileobj(src, dst)

        def verify(item):
            (_, p, st), sha = item
            q = archive / sha
            if hashed(q, st.st_size) != sha or q.samefile(p) or p.stat().st_mtime_ns != st.st_mtime_ns:
                raise ValueError("Backup changed")

        each(verify, zip(found, hashes))
        index = {key: [sha, st.st_mtime_ns, st.st_size] for (key, _, st), sha in zip(found, hashes)}
        with manifest.open("x") as output:
            json.dump(index, output)
        print("Diagnostics backed up", len(index))
        return
    if action != "recover":
        raise ValueError(action)
    index = json.loads(manifest.read_bytes())
    restored = []
    changed = {}
    if "fg" in roots:
        for f in roots["fg"].glob("nr_fg-*.dmp"):
            if (
                "fg/" + f.name in index
                or not f.with_suffix(".log").is_file()
                or "fg/" + f.with_suffix(".log").name in index
            ):
                continue
            fp = digest(f)
            stored = trial / "held" / f.name
            if stored.exists():
                raise ValueError("Archive collision")
            f.rename(stored)
            if digest(stored) != fp:
                raise ValueError("Dump archive changed")
    for key, (sha, stamp, size) in index.items():
        label, relative = key.split("/", 1)
        base = roots[label]
        p = base / relative
        regular(p)
        if not p.resolve().is_relative_to(base.resolve()):
            raise ValueError("Outside root")
        if p.exists():
            if p.stat().st_mtime_ns != stamp or p.stat().st_size != size:
                updated = digest(p)
                if updated != sha:
                    if digest(archive / sha) != sha:
                        raise ValueError("Original diagnostic copy lost")
                    changed[key] = updated
            continue
        q = archive / sha
        if digest(q) != sha:
            raise ValueError("Recovery object mismatch")
        p.parent.mkdir(exist_ok=True, parents=True)
        with q.open("rb") as src, p.open("xb") as dst:
            shutil.copyfileobj(src, dst)

        os.utime(p, ns=(stamp, stamp))
        if digest(p) != sha or p.stat().st_mtime_ns != stamp:
            raise ValueError("File not restored")
        restored.append(key)
    with (trial / "diagnostics-restored.json").open("x") as output:
        json.dump(restored, output)
    (trial / "diagnostic-updated.json").write_text(json.dumps(changed))
    print("Diagnostics recovered", len(restored))


if __name__ == "__main__":
    action, trial, archive, root, logs = sys.argv[1:]
    m = Path(root)
    mirror(
        action,
        Path(trial),
        Path(archive),
        dict(
            skse=Path(logs),
            mo=m / "logs",
            tullius=m / "overwrite/SKSE/Plugins/Tullius Ctd Logs",
            fg=m / "overwrite/UpscalerBasePlugin/Apex Neural Rendering FG/dlssg",
        ),
    )
