"""Emit link definitions for exported APIs from the local MO2 2.5.2 installation."""
import argparse
import hashlib
from pathlib import Path

import pefile

LIBRARIES = {
    "usvfs_x64": "46A8E02B9CBD61467B7838EA742AD8D8BA048CBAF50F03CAF867665A20790CC1",
    "archive": "0630A2CAADBDC49EDF6ECDCD7B8C77F340280438FDBFC655EF448E5615B6C6CF",
    "uibase": "E2B468C7115DCB14A234A469551D8FDD68063D4901B132D7608C1C2A07867503",
}


def interface(base: Path, output: Path, name: str) -> None:
    data = (base / f"{name}.dll").read_bytes()
    if hashlib.sha256(data).hexdigest().upper() != LIBRARIES[name]:
        raise ValueError(f"Unexpected {name}.dll version")
    with pefile.PE(data=data, fast_load=True) as dll:
        dll.parse_data_directories(directories=[pefile.DIRECTORY_ENTRY["IMAGE_DIRECTORY_ENTRY_EXPORT"]])
        lines = [f"LIBRARY {name}.dll", "EXPORTS"]
        for symbol in dll.DIRECTORY_ENTRY_EXPORT.symbols:
            if name == "usvfs_x64" and not symbol.name:
                continue  # Only the public named API is used by the stock launcher.
            if not symbol.name or symbol.forwarder:
                raise ValueError(f"unhandled symbol in {name}")
            section = dll.get_section_by_rva(symbol.address)
            suffix = "" if section and section.IMAGE_SCN_CNT_CODE else " DATA"
            lines.append(f'  {symbol.name.decode("ascii")}{suffix}')
    output.mkdir(parents=True, exist_ok=True)
    path = output / (name + ".def")
    content = ("\n".join(lines) + "\n").encode("ascii")
    if path.exists():
        if path.read_bytes() != content:
            raise ValueError(f"Conflicting output at {path.name}")
        return
    with path.open("xb") as definitions:
        definitions.write(content)


def main() -> None:
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("base", type=Path)
    cli.add_argument("output", type=Path)
    args = cli.parse_args()
    for name in LIBRARIES:
        interface(args.base, args.output, name)


if __name__ == "__main__":
    main()
