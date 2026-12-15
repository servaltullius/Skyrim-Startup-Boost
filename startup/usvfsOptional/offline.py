"""Compare both stock and candidate controllers without starting MO2 or the game."""
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
import time


def digest(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def run(exe, *args):
    return subprocess.check_output([exe, *args], text=True, encoding='utf8').strip()


def equal(rows):
    if len({r['sha256'] for r in rows}) != 1:
        raise ValueError(rows)


def replay(b):
    metadata = json.loads((b/'input.json').read_text(encoding='utf8'))
    manifest = b/'manifest.tsv'
    if digest(manifest) != metadata['manifest'] or metadata['entries'].get('skipped_links'):
        raise ValueError('incomplete manifest')
    roots = b/'roots.tsv'
    with manifest.open(encoding='utf8') as src, roots.open('w', encoding='utf8', newline='') as out:
        dest = None
        for row in src:
            kind, target, source = row.rstrip('\n').split('\t')
            if dest is None:
                dest = target
            if kind == 'D' and target == dest:
                out.write(f'D\t{target}\t{source.rstrip(chr(92))}\n')
    if len(roots.read_text(encoding='utf8').splitlines()) != metadata['enabled'] + 1:
        raise ValueError('missing root')
    fixture = b/'fixture'
    for sub in ['a', 'b', 'empty', 'target', 'virtual']:
        (fixture/sub).mkdir(parents=True, exist_ok=True)
    for i in range(16):
        sub = fixture/'a'/str(i)
        sub.mkdir(exist_ok=True)
        (sub/'File.txt').write_text(str(i))
        (sub/'Skipped.mohidden').write_text('hidden')
    (fixture/'b/0').mkdir(exist_ok=True)
    (fixture/'b/0/FILE.TXT').write_text('last')
    (fixture/'target/JunctionFile.txt').write_text('junction')
    link = fixture/'a/link'
    if not link.is_junction() or not link.samefile(fixture/'target'):
        raise ValueError('expected fixture/a/link junction to fixture/target')
    edge = b/'edge.tsv'
    edge.write_text(''.join(f'{k}\t{fixture/d}\t{fixture/s}\n' for k,d,s in [
        ('D','virtual','a'),('X','absent_parent/child','b'),
        ('D','virtual','b'),('C','virtual/empty','empty')]), encoding='utf8', newline='')
    out = dict(input=metadata, trees=[], api=[], edge=[], concurrent={})
    for arch in ('x64', 'x86'):
        build = b/arch
        out['concurrent'][arch] = run(build/'Edge.exe')
        for version in ('stock', 'candidate'):
            dump = b/f'{arch}-{version}.tree'
            stats = json.loads(run(build/f'tree_{version}.exe', manifest, '4', dump))
            out['trees'].append(dict(arch=arch, version=version, sha256=digest(dump), **stats))
            print(out['trees'][-1], flush=True)
        for version in ('installed', 'candidate', 'candidate2'):
            path = b/('installed' if version=='installed' else 'candidate')
            tool = path/f'Controller_{arch}.exe'
            if version != 'candidate2':
                shutil.copyfile(build/'Controller.exe', tool)
            for name, commands in [('edge',edge),('api',roots)]:
                dump = b/f'{arch}-{version}.{name}'
                start = time.perf_counter()
                result = run(tool, commands, dump)
                elapsed = round(time.perf_counter()-start,4)
                if name == 'edge':
                    data = dump.read_bytes()
                    if b'JunctionFile.txt' not in data or b'mohidden' in data or b'\\b\\0\\FILE.TXT' not in data or b'empty' not in data:
                        raise ValueError(data[:600])
                row = dict(arch=arch,version=version,sha256=digest(dump),elapsed_s=elapsed, result=result)
                out[name].append(row)
                print(name,row,flush=True)
                equal(out[name])
    equal(out['trees'])
    return out


if __name__ == '__main__':
    result = replay(Path(sys.argv[1]))
    Path(sys.argv[2]).write_text(json.dumps(result, indent=2)+'\n', encoding='utf8')
