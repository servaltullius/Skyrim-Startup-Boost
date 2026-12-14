"""Replay a local, ordered list of MO2 tree operations using two alpha.9 builds."""
from pathlib import Path
from statistics import median
from tempfile import TemporaryDirectory
import argparse
import hashlib
import json
import subprocess

ROOT = Path(__file__).resolve().parents[2]
BUILD = ROOT / '.local' / 'vfsBuild'
VARIANTS = [('stock',4), ('stock',256), ('candidate',4), ('candidate',256)]
# Each condition occupies each position once and follows each other condition once.
ORDERS = [(0,1,3,2), (1,2,0,3), (2,3,1,0), (3,0,2,1)]


def digest(path):
    with path.open('rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()


def run(exe, mib, paths, output):
    proc = subprocess.run([str(BUILD / f'tree_{exe}.exe'), paths, str(mib), output],
                          check=True, capture_output=True, text=True, timeout=90)
    result = json.loads(proc.stdout)
    if result['reported'] != 2*result['unique']-1 or result['mib'] != mib:
        raise RuntimeError(result)
    return dict(result, parser=exe, sha256=digest(output))


def compare(manifest, output):
    manifest = manifest.resolve()
    with TemporaryDirectory(dir=manifest.parent) as td:
        tmp = Path(td)
        dump = tmp / 'tree.tsv'
        small = tmp / 'short.tsv'
        lines = [
            ('D', 'G:\\data', 'First\\'), ('D','G:\\data','Second\\'),
            ('F','G:\\data\\books\\read.me','Original'),
            ('F','g:/DATA//./books/Read.me', 'Override'),
            ('F','G:\\data\\책\\긴 이름.txt', '한글'),
            ('F','G:\\data\\xx\\\\a\\.', 'Dots'),
            ('F','G:\\data\\'+'a\\'*17+'leaf','Deep'),
            ('F','G:\\data\\last\\', 'Tail')]
        small.write_text(''.join('\t'.join(row)+'\n' for row in lines), encoding='utf8', newline='\n')
        tests = [run(exe, mib, small, dump) for exe,mib in VARIANTS]
        data = dump.read_text(encoding='utf8')
        if len({x['sha256'] for x in tests}) != 1 or not all(x in data for x in (
            '\tOverride\n', '\tFirst\\\n', '\t한글\n', '\tDots\n', '\tDeep\n', '\tTail\n')):
            raise RuntimeError('Directory precedence or path handling changed')
        runs = []
        for order in ORDERS:
            for i in order:
                r = run(*VARIANTS[i], manifest, dump)
                if runs and (r['sha256'],r['ops'],r['unique']) != (
                        runs[0]['sha256'],runs[0]['ops'],runs[0]['unique']):
                    raise RuntimeError('Tree mismatch')
                runs.append(r)
                print(r['parser'], r['mib'], r['growth'], r['build_ms'], r['growth_ops_ms'], flush=True)
        metrics = []
        for exe, mib in VARIANTS:
            subset = [r for r in runs if (r['parser'],r['mib']) == (exe,mib)]
            metrics.append(dict(parser=exe, mib=mib, n=len(subset),
                                build_ms=median(r['build_ms'] for r in subset),
                                growth_ops_ms=median(r['growth_ops_ms'] for r in subset)))
        result = dict(manifest=digest(manifest), edge_cases=len(lines), summary=metrics, runs=runs)
        output.write_text(json.dumps(result,indent=2)+'\n', encoding='utf8')
        print(metrics)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('manifest', type=Path)
    parser.add_argument('output', type=Path)
    args=parser.parse_args()
    compare(args.manifest,args.output)
