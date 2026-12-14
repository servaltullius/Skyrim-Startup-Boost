"""Time the verified launch kit and ordered resource workers against the original pack."""
from pathlib import Path
from zipfile import ZipFile
import argparse, sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT/'startup'), str(ROOT/'startup/trace')]
from progress import direct as previous
from progress.direct import profile
from resourcework.verify import (PH, FS, OUT, check, load, store, read, measure,
                                 repeatability, consistency, resources)
from startup.kit.manage import digest, sha

PREV = ROOT/'verification/completeProgress'
TRIAL = ROOT/'.local/orderedWorkTrial'
AUDIT = TRIAL/'B1'
FAST = 'SkyrimStartupResources.fast'
REVIEW = 'SkyrimStartupResources.audit'
CLIENTS = (PH+'.dll', FS+'.dll')
TAGS = previous.direct.TAGS


def expected(build, marker):
    check(set(build) == set(CLIENTS), 'client list')
    return {**{k:v['trial']['sha'] for k,v in build.items()}, FAST:marker}


def validate_choice(stamp, tag, files):
    check(tag in (*TAGS, 'exit'), 'invalid run')
    active = tag != 'exit'
    check(stamp == dict(tag=tag, mode=2 if active else 0, files=files if active else {}),
          'wrong worker state')


def tested(t):
    build = load(OUT/'build.json')
    ref = load(OUT/'comparison.json')
    check(build == ref['resources'] and ref['restoration']['restored']['lease_released'],
          'unverified worker build')
    marker = sha(TRIAL/'mode-fast')
    check(sha(t/'mode-fast') == marker, 'different mode')
    return expected(build, marker)


def payload(t, base, *, mapper=previous.script):
    prior = previous.payload(t, base, mapper=mapper)
    check(prior == load(PREV/'comparison.json')['package'], 'previous files changed')
    meta = load(PREV/'package.json')
    archive = ROOT/'dist'/meta['archive']
    check(archive.parent.resolve() == (ROOT/'dist').resolve() and sha(archive) == meta['sha256'],
          'previous distribution')
    with ZipFile(archive) as z:
        check(z.testzip() is None and digest(z.read('manifest.json')) == meta['manifest'], 'manifest')
        check({k[8:]:digest(z.read(k)) for k in z.namelist() if k.startswith('payload/')} == prior['files'],
              'previous payload')
    files = tested(t)
    check(not files.keys() & prior['files'].keys(), 'worker name collision')
    validate_choice(load(t/'resources-exit.json'), 'exit', files)
    for name,entry in load(OUT/'build.json').items():
        check(base['control'][name] == entry['original']['sha'], 'installed version')
    for name,value in files.items():
        check(sha(t/'held'/('exit-'+name)) == value, 'worker restore')
    for name in (*files, REVIEW):
        check(load(t/(name+'.absent.json'))['absent'], 'missing overlay backup')
    return dict(base=meta, files={**prior['files'], **files}, mapper_verified=prior['mapper_verified'])


def clients(d):
    t = d.parent
    using = d.name in TAGS
    check(using or d.name in ('A1','A2'), 'invalid identity')
    if using:
        validate_choice(load(t/('resources-'+d.name+'.json')), d.name, tested(t))
    else:
        check(not (t/('resources-'+d.name+'.json')).exists(), 'stock overlay')
    return check_clients(d, using)


def check_clients(d, using):
    pid = load(d/'session.json')['game_pid']
    log = read(d/'skse64.log')
    for k in CLIENTS:
        check(sum(x.startswith('plugin '+k+' ') and 'loaded correctly'in x for x in log.splitlines())==1,
              'resource client unavailable')
    info = measure(read(d/(PH+'.log')),read(d/(FS+'.log')),2 if using else 0,pid)
    reference = resources(TRIAL/'B1')
    check(info['texts']==reference['texts'], 'changed subtitle input')
    if using:
        samples = repeatability(load(OUT/'study.json'))
        consistency([*samples, reference, info])
    return info


def features(d):
    return {**previous.features(d), 'resources':clients(d)}


def verify(t,out,*,suite=None):
    previous.verify(t,out,suite=suite or sys.modules[__name__])
    record = load(out/'comparison.json')
    rows = record['runs']
    for r in (rows[0],rows[-1]):
        r['resources'] = clients(t/r['label'])
    check([r['resources']['mode'] for r in rows]==[0]+[2]*len(TAGS)+[0],'selection sequence')
    check(len({r['resources']['texts'] for r in rows})==1, 'resource count')
    check(load(t/'metadata/meta.json')==load(t/'metadata/meta-after.json'), 'metadata')
    record['resources'] = load(OUT/'build.json')
    store(out/'comparison.json',record)


if __name__=='__main__':
    cli = argparse.ArgumentParser()
    cli.add_argument('trial',type=Path)
    action = cli.add_mutually_exclusive_group(required=True)
    action.add_argument('--run', choices=['A1','A2',*TAGS])
    action.add_argument('--out',type=Path)
    args = cli.parse_args()
    if args.run:
        previous.one(args.trial,args.run,audited=AUDIT)
        info = clients(args.trial/args.run)
        print(args.run, 'resources',info['mode'],info['texts'],info['elapsed'])
    else:
        verify(args.trial,args.out)
