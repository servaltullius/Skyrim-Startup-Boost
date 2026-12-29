"""Download and unpack a file of the release that this source belongs to, for the CI workflow.
Usage: public_release.py dependencies|core FOLDER
The packaging scripts pin the files, so the workflow follows each new version without an edit.
"""
import hashlib
from http.client import HTTPException
import io
from pathlib import Path
import sys
import time
from urllib.request import urlopen
import zipfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from startup.suite import package_nexus as nexus
from startup.suite.options import package_full as full

RELEASES = 'https://github.com/servaltullius/Skyrim-Startup-Boost/releases/download'
DEPENDENCIES, = (name for name in full.INPUTS if name.startswith('Boost-Dependencies-'))
FILES = {'dependencies': DEPENDENCIES, 'core': full.CORE}


def fetch(name, wait=600):
    # A new version is pushed before its release is public. An older release can hold the same file.
    tags = dict.fromkeys([full.FULL.removeprefix('Boost-Full-').removesuffix('.zip'), *reversed(nexus.RCS)])
    end = time.monotonic() + wait
    while True:
        for tag in tags:
            url = f'{RELEASES}/v{tag}/{name}'
            try:
                with urlopen(url, timeout=60) as reply:
                    data = reply.read()
            except (OSError, HTTPException) as error:
                print(url, error, flush=True)
                continue
            if hashlib.sha256(data).hexdigest() != full.INPUTS[name]:
                sys.exit(f'Unexpected SHA-256 for {url}')
            print(url, 'verified', flush=True)
            return data
        if time.monotonic() > end:
            sys.exit(f'No public release has {name}')
        time.sleep(30)


if __name__ == '__main__':
    kind, folder = sys.argv[1:]
    with zipfile.ZipFile(io.BytesIO(fetch(FILES[kind]))) as archive:
        archive.extractall(folder)
