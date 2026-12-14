"""Re-run the directory benchmark and compare each physical mapping with rsm-bsa."""
import argparse
import json
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from startup.bsaindex.census import require, resolve, summary
from startup.compiler.rebuild import digest

TOOL = ROOT/'.local/bsa132/ArchiveIndex.exe'
SEQUENCE = ('native','fast','fast','native') * 2


def compare(tool, paths, mode):
    require(mode in ('native', 'fast', 'check'), 'mode')
    require(tool.is_file() and not tool.is_symlink() and tool.resolve() == tool, 'tool')
    require(paths and all('\n' not in str(p) and '\r' not in str(p) for p in paths), 'input')
    names = ''.join(str(path) + '\n' for path in paths).encode('utf8')
    proc = subprocess.run([tool, mode], input=names, capture_output=True, timeout=480)
    require(proc.returncode == 0, 'reader failed ' + proc.stderr.decode('utf8','replace')[:150])
    result = json.loads(proc.stdout)
    require(result['mode'] == mode and result['archives'] == len(paths)
            and result['indexed'] + result['fallback'] == len(paths), 'reader coverage')
    return result


def validate(census, audit, bench):
    require([row['mode'] for row in audit] == ['fast', 'check'], 'order')
    require(tuple(row['mode'] for row in bench) == SEQUENCE, 'benchmark order')
    stats = census['total']
    verified = audit[1]
    require(verified['indexed'] and verified['checked'] == verified['files'] == verified['offsets']
            and verified['compressed'] == stats['compressed'], 'audit')
    for row in audit + bench:
        require(all(stats[k] == row[k] for k in ('archives', 'directories', 'files'))
                and row['digest'] == verified['digest'], 'listing')
        if row['mode'] == 'native':
            require(row['indexed'] == row['indexed_files'] == 0, 'baseline')
        else:
            require(all(row[k] == verified[k] for k in ('indexed', 'indexed_files', 'fallback')),
                    'eligibility changed')


def run(root, profile, output):
    output.mkdir(exist_ok=False)
    paths, other = resolve(root, profile)
    initial = summary(paths, other)
    audit = [compare(TOOL, paths, mode) for mode in ('fast', 'check')]
    results = [compare(TOOL, paths, mode) for mode in SEQUENCE]
    final = summary(*resolve(root, profile))
    require(initial == final, 'input drift')
    validate(initial, audit, results)
    for name, body in [('census', initial), ('audit', audit), ('reader', results),
                       ('client', {'sha256': digest(TOOL)})]:
        with (output/(name+'.json')).open('x', encoding='utf8') as f:
            json.dump(body, f, indent=2, sort_keys=True)
            f.write('\n')


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('root', type=Path)
    parser.add_argument('profile')
    parser.add_argument('new_report_folder', type=Path)
    args = parser.parse_args()
    run(args.root, args.profile, args.new_report_folder)
