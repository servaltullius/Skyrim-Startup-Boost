"""Content-addressed recovery copies for the four rotating diagnostic directories."""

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


def files(base):
    regular(base)
    for p in base.rglob("*"):
        regular(p)
        if p.is_file():
            yield p


def mirror(action, trial, archive, roots):
    regular(archive)
    archive.mkdir(exist_ok=True)
    manifest = trial / "diagnostic-backup.json"
    if action == "before":
        index = {}
        for label, base in roots.items():
            if not base.is_dir():
                raise ValueError("Missing diagnostics")
            for p in files(base):
                st = p.stat()
                sha = digest(p)
                q = archive / sha
                if not q.exists():
                    with p.open("rb") as src, q.open("xb") as dst:
                        shutil.copyfileobj(src, dst)
                if digest(q) != sha or q.samefile(p) or p.stat().st_mtime_ns != st.st_mtime_ns:
                    raise ValueError("Backup changed")
                index[label + "/" + p.relative_to(base).as_posix()] = [sha, st.st_mtime_ns, st.st_size]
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
