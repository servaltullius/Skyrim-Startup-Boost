"""Additional checks after the game has stopped. The serial reference uses the same alpha.9 base."""
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import shutil
from statistics import mean
import time

from startup.usvfsOptional.identity import BASE, inspect
from startup.usvfsOptional.offline import digest, equal, run


def controllers(b, order, reference=()):
    tools = {'stock':b/'installed/Controller_x64.exe', '2A':b/'serial/candidate/Controller_x64.exe',
             '2B':b/'candidate/Controller_x64.exe'}
    clocks = []
    for mode in order:
        dump = b/f'compare-{mode}.tree'
        start=time.perf_counter()
        response=run(tools[mode],b/'roots.tsv',dump)
        elapsed=time.perf_counter()-start
        clocks.append(dict(mode=mode,seconds=round(elapsed,6),sha256=digest(dump),result=response))
        equal([*clocks,*reference])
    return clocks


def repeat(b):
    reference = json.loads((b/'stress.json').read_text())['controllers']
    rows = controllers(b, ['2B','2A','2A','2B','2A','2B','2B','2A'],reference)
    means = {key:round(mean(r['seconds'] for r in rows if r['mode']==key),6) for key in ['2A','2B']}
    return dict(controllers=rows,means=means)


def stress(b):
    reference = json.loads((Path(__file__).resolve().parents[2]/'verification/usvfsOptional/offline.json').read_text())
    refusal = b/'refusal.tree'
    result = json.loads(run(b/'x64/tree_refusal.exe',b/'manifest.tsv','4',refusal))
    result['sha256'] = digest(refusal)
    equal([result,*reference['trees']])
    if result['growth']!=reference['trees'][0]['growth']:
        raise ValueError('Fallback did not take the stock path')

    def probe(i):
        arch = 'x86' if i%2 else 'x64'
        dump = b/f'parallel-{i%4}.edge'
        run(b/'candidate'/f'Controller_{arch}.exe',b/'edge.tsv',dump)
        return dict(sha256=digest(dump))

    with ThreadPoolExecutor(max_workers=4) as workers:
        # Reuse outputs only once every process from the prior wave has exited.
        race=[]
        for _ in range(8):
            race.extend(workers.map(probe,range(4)))
    equal(race+reference['edge'])
    candidate = b/'candidate/Controller_x64.exe'
    serial = b/'serial/candidate/Controller_x64.exe'
    shutil.copyfile(candidate,serial)
    name = 'usvfs_x64.dll'
    orig, _ = inspect((b/'installed'/name).read_bytes(),name,BASE)
    two_a, info = inspect((serial.parent/name).read_bytes(),name,BASE+'-opt.2a')
    if orig!=two_a:
        raise ValueError('Serial ABI mismatch')
    clocks = controllers(b,['stock','2A','2B','2B','2A','stock'])
    return dict(serial=info,refusal=result,parallel_processes=len(race),parallel_digest=race[0]['sha256'],
                controllers=clocks)


if __name__=='__main__':
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('root', type=Path)
    parser.add_argument('--repeat', action='store_true')
    args = parser.parse_args()
    print(json.dumps((repeat if args.repeat else stress)(args.root),indent=2))
