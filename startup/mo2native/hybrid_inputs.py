"""Reconstruct the private 128 experiment in an empty directory. No installation."""
import argparse
import hashlib
from pathlib import Path
import zipfile

from startup.usvfsOptional2p.compare import COMBO, EXTRA, GRAPHICS, load, require

ROOT = Path(__file__).resolve().parents[2]
VFS = {f'usvfs_{suffix}' for arch in ('x64', 'x86')
       for suffix in (arch+'.dll', 'proxy_'+arch+'.exe')}
PERSONAL = VFS | {
    'OpenAnimationReplacer.dll', 'OARStartup.fastAhead', 'OARStartup.fastSort',
    'Modex.dll', 'ModexRecords.fast', 'PGLite.dll', 'SkyrimStartupBulk.dll',
} | {'SkyrimStartup'+key+'.fast' for key in (
    'Branches', 'Bulk', 'Early', 'Groups', 'Ordered', 'Patterns',
    'Proof', 'Reuse', 'SharedStrings', 'Storage')}


def digest(data):
    return hashlib.sha256(data).hexdigest().upper()


def disable_oar(data):
    for section in (b'OarProjects', b'OarBatch'):
        key = b'['+section+b']'
        choices = [key+newline+b'Enabled=1' for newline in (b'\r\n', b'\n')]
        require(data.count(key)==1 and sum(data.count(k) for k in choices)==1,
                'Unexpected OAR configuration')
        for k in choices:
            data = data.replace(k, k[:-1]+b'0')
    return data


def inputs(rc):
    files = {}
    for name, sha in (COMBO | EXTRA | GRAPHICS).items():
        raw = (rc/name).read_bytes()
        require(digest(raw)==sha, 'RC drift '+name)
        files[name] = disable_oar(raw) if name=='ActiveStartupSuite.ini' else raw
    info = load(ROOT/'verification/earlyViews/package.json')
    path = ROOT/'dist'/info['archive']
    require(digest(path.read_bytes())==info['sha256'], 'Wrong 128 archive')
    with zipfile.ZipFile(path) as package:
        for item in package.infolist():
            name = Path(item.filename).name
            if item.filename.startswith('payload/') and name in PERSONAL:
                require(name not in files, 'Duplicate '+name)
                files[name] = package.read(item)
    require(PERSONAL <= files.keys(), 'Incomplete 128 inputs')
    return files


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('rc', type=Path)
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    files = inputs(args.rc)
    args.output.mkdir()
    for name, raw in files.items():
        with (args.output/name).open('xb') as out:
            out.write(raw)
