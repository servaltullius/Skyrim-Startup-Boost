"""Bundle the measured Test 7 core with the published, offline Test 5 options."""
import argparse
import io
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import zipfile

from startup.suite import package_nexus as nexus, package_suite as pkg

CORE = f'Skyrim-Startup-Boost-SKSE-{nexus.TEST7}-MO2.zip'
TEST5 = {
    'Full': '132E1649E6C1F427F19056695A319DF3311A30C13F86D19BB9575BB496AFD196',
    'MO2': 'CB299FB3E121C11EFC13785462D4155EB70E0D47F3FF44A040B8F9BE9E525567',
    'USVFS': '0CBC8D4603B3FB7726A557FFD0A2CC4507C2E74C8C893E954119CE3DE7B48E7A',
}


def repackage(kind, previous, core):
    pkg.require(pkg.digest(previous) == TEST5[kind], f'Unverified Test 5 {kind} archive')
    with zipfile.ZipFile(io.BytesIO(previous)) as archive:
        files = {n: archive.read(n) for n in archive.namelist()}
    if kind == 'Full':
        del files[f'Skyrim-Startup-Boost-SKSE-{nexus.UNIVERSAL}-MO2.zip']
        files[CORE] = core
    guide = Path(__file__).with_name('Options7.md').read_bytes()
    files['README.md'] = pkg.check_document(pkg.text_bytes(guide), 'Options guide')
    del files['SHA256.txt']
    files['SHA256.txt'] = ''.join(f'{pkg.digest(b)}  {n}\n' for n, b in sorted(files.items())).encode()
    result = pkg.write_zip(files)
    with zipfile.ZipFile(io.BytesIO(result)) as archive:
        pkg.require(archive.namelist() == sorted(files) and
                    all(archive.read(n) == b for n, b in files.items()), 'Option ZIP mismatch')
    return result


def package(pair, previous, output):
    core = nexus.assemble(pair, nexus.TEST7)
    packages = {CORE: core}
    for kind in TEST5:
        old = (previous / f'Boost-{kind}-Test5.zip').read_bytes()
        packages[f'Boost-{kind}-Test7.zip'] = repackage(kind, old, core)
    for name, body in packages.items():
        path = output / name
        pkg.require(not path.exists() or path.read_bytes() == body, f'Existing archive differs: {path}')
    output.mkdir(exist_ok=True, parents=True)
    for name, body in packages.items():
        path = output / name
        if not path.exists():
            # Publish only a complete archive, without replacing a concurrent writer.
            with TemporaryDirectory(dir=output, prefix='.boost-') as folder:
                staged = Path(folder) / name
                staged.write_bytes(body)
                pkg.require(staged.read_bytes() == body, f'Incomplete archive: {name}')
                if os.name == 'nt':
                    staged.rename(path)  # Windows rename fails if the destination exists.
                else:
                    path.hardlink_to(staged)
        pkg.require(path.read_bytes() == body, f'Output differs: {path}')
        print(pkg.digest(body), name)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('pair', type=Path, help='measured DLL and INI directory')
    parser.add_argument('previous', type=Path, help='three original Boost-*-Test5.zip downloads')
    parser.add_argument('output', type=Path, help='release directory')
    args = parser.parse_args()
    package(args.pair, args.previous, args.output)
