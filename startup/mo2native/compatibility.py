"""Check that both 2.5.2 executables can resolve their direct app imports."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

import pefile

APP_LIBS = ("archive.dll", "uibase.dll", "libbsarch.dll", "usvfs_x64.dll", "liblz4.dll")


def signature(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest().upper()


def imports(path: Path):
    with pefile.PE(str(path), fast_load=True) as pe:
        pe.parse_data_directories(directories=[1, 2])
        if pe.FILE_HEADER.Machine != 0x8664:
            raise ValueError(path.name + " is not an x64 app")
        resources = pe.DIRECTORY_ENTRY_RESOURCE.entries
        entries = [r for r in resources if r.id == pefile.RESOURCE_TYPE["RT_MANIFEST"]]
        manifest = entries[0].directory.entries[0].directory.entries[0].data.struct
        xml = pe.get_data(manifest.OffsetToData, manifest.Size).decode("utf-8")
        if 'name="dlls"' not in xml and "name='dlls'" not in xml:
            raise ValueError("missing dlls manifest")
        return {
            imp.dll.decode("ascii").lower(): {x.name or x.ordinal for x in imp.imports}
            for imp in pe.DIRECTORY_ENTRY_IMPORT
        }


def validate(stock: Path, candidate: Path):
    original = imports(stock)
    current = imports(candidate)
    report = {}
    for name in sorted(current.keys() | original.keys()):
        before, after = original.get(name, set()), current.get(name, set())
        if not (name.startswith("qt6") or name in APP_LIBS):
            continue
        if not before or not after:
            raise ValueError("app DLL dependency changed: " + name)
        choices = [p for p in (stock.parent / "dlls" / name, stock.parent / name) if p.is_file()]
        if not choices:
            raise FileNotFoundError(name)
        for path in choices:
            # Qt6Gui alone exposes 10,235 names in this SDK.
            with pefile.PE(str(path), fast_load=True, max_symbol_exports=32768) as dll:
                dll.parse_data_directories(directories=[0])
                table = dll.DIRECTORY_ENTRY_EXPORT
                if sum(bool(x.name) for x in table.symbols) != table.struct.NumberOfNames:
                    raise ValueError(f"{name} export list incomplete")
                exported = {v for x in dll.DIRECTORY_ENTRY_EXPORT.symbols for v in (x.name, x.ordinal)}
                if missing := (before | after) - exported:
                    raise ValueError(f"{name} missing {len(missing)} imports")
        report[name] = dict(stock=len(before), built=len(after), added=len(after - before),
                            removed=len(before - after), checked_copies=len(choices))
    return dict(stock_sha256=signature(stock), built_sha256=signature(candidate),
                new_system_libraries=sorted(current.keys() - original.keys()),
                removed_system_libraries=sorted(original.keys() - current.keys()),
                direct_application_dependencies=report)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("stock", type=Path)
    cli.add_argument("candidate", type=Path)
    args = cli.parse_args()
    print(json.dumps(validate(args.stock, args.candidate), indent=2))
