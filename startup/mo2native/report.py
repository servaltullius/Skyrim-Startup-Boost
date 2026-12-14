"""Recheck local microbenchmarks, independent of game startup timing."""
from pathlib import Path
import json
from statistics import mean
from hashlib import sha256

ROOT = Path(__file__).resolve().parents[2]
BENCH = ROOT / '.local/moBuild138'
FILES = BENCH / 'audit'
DEST = ROOT / 'verification/mo2native'


def check(value, text):
    if not value:
        raise ValueError(text)


def load(file):
    return json.loads(file.read_bytes())


def reader(d):
    runs = d['runs']
    check(d['invalid_reads'] == d['mismatches'] == 0 and len(runs) == 6, 'reader consistency')
    for trial in runs:
        check(trial['time_defaults'] == 336 and trial['settings'] == 872 and
              0 < trial['parallel_ms'] < trial['serial_ms'], 'observational data')
    return dict(direct=round(mean(x['serial_ms'] for x in runs),4),
                staged=round(mean(x['parallel_ms'] for x in runs),4), trials=runs)


def pool(path):
    *samples, final = path.read_text(encoding='utf-8-sig').splitlines()
    observations=[]
    for line in samples:
        workers,n,ms=line.split()
        observations.append(dict(workers=int(workers),n=int(n),ms=float(ms)))
    check(len(samples)>0 and final=='verified '+str(sum(x['n'] for x in observations)), 'pool completion')
    return observations


def summary():
    checks = {}
    official = load(DEST / 'stock.json')
    new = load(DEST / 'candidate.json')
    for lib in ('uibase.dll','archive.dll','usvfs_x64.dll','libbsarch.dll','liblz4.dll'):
        a, b = (output['direct_application_dependencies'][lib] for output in (official,new))
        check(a==b and not b['added'] and not b['removed'], 'interface discrepancy')
    for i in (2,4,6,8,10,12):
        stats = load(FILES / f'threads-{i}.json')
        check(stats['count']==4843 and stats['threads']==i,'fixture mismatch')
        checks[str(i)] = reader(stats)
    apply = load(FILES/'apply-test.json')
    check(apply['special'] and apply['matched']==apply['staged'] + apply['fallback']==4843 and
          apply['mismatches']==apply['failed']==0,'typed values')
    pool_results = {}
    for d in ('Event','Baseline'):
        values = [pool(file)[0] for file in sorted(FILES.glob(f'pool-{d}-*.txt'))]
        check(len(values)==2 and all(o['n']==4404 and o['workers']==10 for o in values), 'pair count')
        pool_results[d]=values
    stress=[pool(FILES / f'pool-schedule-{i}.txt') for i in (1,3,8)]
    check(all(len(s)==18 for s in stress),'resize')
    manifest=sha256()
    copied=sorted((BENCH/'metadata-fixture').glob('m*/meta.ini'))
    for file in copied:
        manifest.update(sha256(file.read_bytes()).digest())
    check(len(copied)==4788 and manifest.hexdigest()=='eb52c596c7125dac56855de87404332d6a30844c43c35eb882aa9432a4fa1aa5','fixture')
    return dict(metadata_copies=len(copied),contents=manifest.hexdigest(),reader=checks,apply=apply,
                pool=pool_results,stress_jobs=sum(x['n'] for s in stress for x in s),
                note='Local test only. Pool baseline is upstream, not the accelerated installation.')


if __name__=='__main__':
    print(json.dumps(summary(),indent=2))
