"""Generate an isolated OAR build based on the existing Discovery build."""
from pathlib import Path
from hashlib import sha256
import argparse
HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
SRC = ROOT/'.local/oar/src'
OUT = ROOT/'.local/oarOut'
HASHES = {
    'ReplacerMods.cpp': 'ec9230d050e7fe848b52b6e4dabcc564cd65f3b9638e2aab9b56d8e6ddf6d228',
    'OpenAnimationReplacer.cpp': 'dc2abd92f23ca25309fd31ec146fda86df9e4ae5430fd8577e6a45f9cd9fb5c6',
    'StartupBatch.h': '18db0f14240d09019facd196cddcabe8ccdb200bf40eb0eccb942edb798b1bac',
    'ParsingDiscovery.cpp': '1830900fcb7d16fb25b9178d0a62c45a7a98884bc5836250c754e82b2bcfbc1f',
    'mainDiscovery.cpp': '14593d34d51560f29c491a6056f0608642e62e6a62c3195613f34f4c38374bc4',
}


def once(text, old, new):
    if text.count(old) != 1:
        raise ValueError(old)
    return text.replace(old, new)


def inputs():
    files = {}
    for name, expected in HASHES.items():
        data = (SRC/name).read_bytes().replace(b'\r\n', b'\n')
        if sha256(data).hexdigest() != expected:
            raise ValueError(name)
        files[name] = data.decode('utf8')
    return files


def generate():
    files = inputs()
    oar = 'OpenAnimationReplacer.cpp'
    sub = 'ReplacerMods.cpp'
    start = '#include "../../../startup/ties/Bridge.h"\n'
    body = {
        sub: start + once(files[sub], 'StartupBatch::refresh(_replacements,', '::startup::ties::update(_replacements,'),
        oar: start + once(files[oar], 'logger::info("OARB1', '::startup::ties::trace();\n\t\tlogger::info("OARB1'),
    }
    graph = (OUT/'Discovery.ninja').read_text(encoding='utf8')
    if 'COPY_OUTPUT:BOOL=OFF' not in (OUT/'CMakeCache.txt').read_text(encoding='utf8') or 'TAKEALOOK' in graph.upper():
        raise ValueError('Use local build output only')
    entries = {}
    for filename, s in body.items():
        target = filename.replace('.cpp', 'Ties.cpp')
        if graph.count(filename) < 2:
            raise ValueError(filename)
        entries[SRC/target] = s
        graph = graph.replace(filename, target)
    for ext in ('dll','lib','pdb'):
        graph = graph.replace('OpenAnimationReplacerDiscovery.'+ext, 'OpenAnimationReplacerTies.'+ext)
    entries[OUT/'Ties.ninja'] = graph
    return entries


def write(entries, verify=False):
    for path, data in entries.items():
        if path.exists():
            if path.read_text(encoding='utf8') != data:
                raise ValueError(f'Unrecognized output {path.name}')
        elif verify:
            raise ValueError(f'Missing {path.name}')
        else:
            with path.open('x', encoding='utf-8', newline='\n') as f:
                f.write(data)
    print('Verified',len(entries),'tie replay files')


if __name__=='__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--verify',action='store_true')
    write(generate(),parser.parse_args().verify)
