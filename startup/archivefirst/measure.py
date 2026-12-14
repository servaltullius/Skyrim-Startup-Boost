"""One new, valid, synthetic archive per observation. No cache purge or third-party inputs."""
from pathlib import Path
import argparse
import json
import tempfile
from statistics import mean, median
import subprocess
import sys
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from startup.bsaindex.benchmark import compare, require, digest, SEQUENCE
from startup.bsaindex.census import census


def sample(folder, mode):
    for name in ('ArchiveFixture.exe', 'ArchiveIndex.exe'):
        p = folder/name
        require(p.is_file() and not p.is_symlink() and p.resolve() == p, 'tool')
    temp = Path(tempfile.mkdtemp(prefix='archive-read-', dir=folder))
    require(temp.is_dir() and temp.resolve() == temp and temp.parent == folder, 'private output')
    file = temp/'listing-fixture.bsa'
    require(not file.exists(), 'occupied')
    created = False
    try:
        info = subprocess.check_output([folder/'ArchiveFixture.exe', file.name], cwd=temp, timeout=60)
        created = True
        n, decoded, logical, padded = map(int, info.split())
        stat = file.stat()
        require(file.resolve() == file and file.is_file() and stat.st_size == padded and
                0 <= padded-logical < 65536 and 100<<20 <= logical <= 150<<20, 'fixture')
        first = compare(folder/'ArchiveIndex.exe', [file], mode)
        repeat = compare(folder/'ArchiveIndex.exe', [file], mode)
        control = compare(folder/'ArchiveIndex.exe', [file], 'check')
        require(first['digest'] == repeat['digest'] == control['digest'] and
                first['files'] == repeat['files'] == control['checked'] == control['compressed'] == n and
                control['decoded'] == control['decoded_compressed'] == 1 and control['decoded_bytes'] == decoded and
                first['indexed'] == repeat['indexed'] == int(mode == 'fast'), 'invalid index result')
        with file.open('rb', buffering=0) as src:
            fmt, count, _ = census(src, stat.st_size)
        return dict(mode=mode, first_ms=first['ms'], repeat_ms=repeat['ms'],
                    first_faults=first['faults'], repeat_faults=repeat['faults'],
                    hash=digest(file), listing=first['digest'], fmt=fmt, layout=count,
                    checked=control['checked'], decoded_bytes=decoded, logical=logical)
    finally:
        # Remove only the exact private scratch file created in this test.
        if created and file.exists() and file.resolve() == file and file.parent == temp and file.is_file():
            file.unlink()
        if temp.resolve() == temp and temp.parent == folder and not any(temp.iterdir()):
            temp.rmdir()


def summarize(rows):
    require(tuple(x['mode'] for x in rows)==SEQUENCE, 'trial order')
    for key in ('hash','listing','fmt','layout','checked','decoded_bytes','logical'):
        require(all(x[key] == rows[0][key] for x in rows), 'fixture drift')
    stats = {}
    for k in ('first_ms','repeat_ms','first_faults','repeat_faults'):
        a,b = [[x[k] for x in rows if x['mode']==mode] for mode in ('native','fast')]
        stats[k] = dict(native_mean=mean(a), fast_mean=mean(b), native_median=median(a),
                        fast_median=median(b), paired=[round(y-x,5) for x,y in zip(a,b)])
    return stats


if __name__ == '__main__':
    p = argparse.ArgumentParser()
    p.add_argument('folder')
    p.add_argument('report', type=Path)
    args = p.parse_args()
    base = ROOT/'.local'/args.folder
    require(base.parent == ROOT/'.local' and base.resolve() == base and
            Path(args.folder).name == args.folder and not args.report.exists(), 'path or output')
    tests = [sample(base, mode) for mode in SEQUENCE]
    stats = summarize(tests)
    with args.report.open('x', encoding='utf8') as fp:
        json.dump(dict(data=tests, stats=stats, reader=digest(base/'ArchiveIndex.exe'),
                       generator=digest(base/'ArchiveFixture.exe')), fp, indent=2)
        fp.write('\n')
    print(stats)
