"""Warm-cache, paired growth measurements and live x64 to x86 shared tree verification."""
import json
from pathlib import Path
from statistics import median
import subprocess
import sys
from startup.usvfsOptional.offline import digest, run


def boundary(root, double, goal=70):
    exe = root/'x64'/('BoundaryDouble.exe' if double else 'Boundary.exe')
    with subprocess.Popen([exe,str(goal)],stdin=subprocess.PIPE,stdout=subprocess.PIPE,text=True) as writer:
        try:
            row = json.loads(writer.stdout.readline())
            child = run(root/'x86/Boundary.exe',row.pop('name'),str(row['files']),str(goal))
            row['reader'] = json.loads(child)
            writer.stdin.write('Y\n')
        finally:
            writer.stdin.close()
        if writer.wait(timeout=30):
            raise ValueError('Writer failed')
    sizes = [4,8,16,32,64,128] if double else [4,16,64,128]
    if goal == 20: sizes = [4,8,16,32] if double else [4,16,64]
    if (row['mib'] != sizes or not goal*2**20 <= row['used'] < (goal+1)*2**20 or
            row['reader'] != dict(bits=32,capacity=sizes[-1]*2**20,lookups=row['files'])):
        raise ValueError(row)
    return row


def compare(root, offline):
    reference = offline['trees'][0]
    rows = []
    for policy in ('double','hybrid')*1 + ('double','hybrid','hybrid','double')*2:
        double = policy == 'double'
        # The refusal variant compiles out the 4x allocation and always doubles.
        exe = root/'x64'/('tree_refusal.exe' if double else 'tree_candidate.exe')
        dump = root/'growth.tree'
        record = json.loads(run(exe,root.parent.parent/'usvfsOptional2a/manifest.tsv','4',dump))
        if (digest(dump) != reference['sha256'] or record['ops'] != 326778 or
                record['capacity'] != 256*2**20 or record['growth'] != (6 if double else 4)):
            raise ValueError(record)
        rows.append(dict(policy=policy,full=record,boundary=boundary(root,double),small=boundary(root,double,20)))
        print(policy,record['build_ms'],rows[-1]['boundary']['ms'],flush=True)
    if len({r['boundary']['files'] for r in rows}) != 1:
        raise ValueError('Unequal boundary workloads')
    medians = {}
    for k in ('double','hybrid'):
        samples = [r for r in rows[2:] if r['policy']==k]
        medians[k] = dict(full_ms=median(r['full']['build_ms'] for r in samples),
                          boundary_ms=median(r['boundary']['ms'] for r in samples))
    return dict(warmup=rows[:2],warm=rows[2:],median=medians,sha256=reference['sha256'])


if __name__ == '__main__':
    dest = Path(sys.argv[2])
    result = compare(Path(sys.argv[1]),json.loads((dest/'benchmark.json').read_text()))
    (dest/'growth.json').write_text(json.dumps(result,indent=2)+'\n')
