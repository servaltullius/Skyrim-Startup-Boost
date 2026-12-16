"""Replay the Beta 2 cold start, VerifyEnd probe and warm Save120 ABBA."""
import argparse
import re
from datetime import datetime
from hashlib import sha256
from pathlib import Path
from statistics import mean

from startup.engine.combat import INDOOR, OUTDOOR
from startup.engine.compare_combat import timeline
from startup.kid.compare_trial import verified_run
from startup.oar.capture_oarfcl import KID, encode, summarize
from startup.oar.compare_oarfcl import check_content
from startup.suite.compare_phase3 import phases
from startup.suite.compare_trials import distribution, load, log, require

ROOT = Path(__file__).resolve().parents[2]
REPORT = ROOT / 'verification/suiteBeta2/comparison.json'
ORDER = ('Cold', 'Verify', 'A1', 'B1', 'B2', 'A2')
FIELDS = ('mo_to_game', 'game_to_input', 'input_to_data', 'data_to_ready', 'menu_s',
          'kid_s', 'oar_s', 'fcl_s', 'combined_s', 'load_s')


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def caches(folder, cold):
    result = {}
    generated = {}
    existing = {}
    fresh = {}
    for key in ('fcl', 'stock'):
        before = folder/f'before-{key}.json'
        require(digest(before) == digest(folder/f'after-{key}.json'), 'CellOffsets drift')
        files = load(before)
        result[key] = dict(files=len(files), sha256=digest(before))
        if cold:
            # MO2 overwrite takes precedence over stock Data.
            existing = files | existing
            require(digest(before) == digest(folder/f'backup-{key}.json') == digest(folder/f'held-{key}.json'),
                    'CellOffsets backup mismatch')
            new = folder/f'generated-{key}.json'
            if new.exists():
                require(load(folder/f'recycle-{key}.json')['recycled'], 'Unconfirmed cache recovery')
                offsets = load(new)
                fresh = offsets | fresh
                generated[key] = dict(files=len(offsets), sha256=digest(new))
    if cold:
        require(set(load(folder/'isolated.json')['absent']) == set(result) and generated,
                'Missing cold-cache evidence')
        require(all(existing.get(name) == value for name, value in fresh.items()), 'Generated FCL content drift')
    return result, generated


def read_run(root, tag, replay):
    folder = root/('suiteBeta2'+tag)
    p = folder/'B1'
    live = summarize(p, release=tag)
    require(live['logs'] == load(p/'hashes.json') and len(live['logs']) == 7, 'Archive digest mismatch')
    save = OUTDOOR if tag == 'Verify' else INDOOR
    row = verified_run(folder, live, live['kid_matches'], distribution(log(p, KID)), (), save=save)
    world = row.pop('world')
    samples = load(p/'combat.json')
    events = timeline(samples, world)
    fcl_load, = re.findall(r'Phase: kPostLoadGame\s+.*?save load took (\d+) ms', log(p, 'FasterCellLookup'))
    require(0 < int(fcl_load) <= world['load_s']*1000, 'Invalid FCL first-load timer')
    require(len(world['fingerprints']) == 6, 'Missing world fingerprints')
    if save == OUTDOOR:
        require(not world['world_diff'], 'Verify world drift')
    if save == INDOOR:
        require(not events['combat_samples'] and not events['hostile_samples'], 'Indoor combat or hostile actor')
    shutdown = load(p/'shutdown.json')
    require(not shutdown['failed'] and not shutdown['processes'] and not shutdown['unexpected_save_changes']
            and not shutdown['new_crashes'], 'Unclean game exit')
    session = load(p/'session.json')
    timing = load(p/'timing.json')
    start, game, end = map(datetime.fromisoformat, (session['mo'], session['game'], timing['ready_at']))
    require(round((game-start).total_seconds(), 3) == row['mo_game_s']
            and round((end-start).total_seconds(), 3) == row['menu_s'], 'Timestamp drift')
    split = phases(p, dict(mo_game=row.pop('mo_game_s'), menu=row['menu_s']))
    cpu = load(p/'bgload-launch.json')
    require(cpu == load(p/'bgload-history.json')['samples'][-1] and cpu['background_cores'] <= 2
            and cpu['seconds'] >= 3, 'CPU gate')
    cell, generated = caches(folder, tag == 'Cold')
    if tag == 'Cold':
        counts = live['window']['coverage']['counts']
        require(sum(v['files'] for v in generated.values()) == counts['generated'] + counts['empty-worlds'],
                'Wrong number of generated cell offsets')
    row.update(tag=tag, **split, background_cores=cpu['background_cores'], cell_offsets=cell,
               generated=generated, save='Save120 / Dragonsreach' if save == INDOOR else save,
               fingerprints=world['fingerprints'], journal_open=world['journal_open'],
               journal_close=world['journal_close'], observation_s=world['settle_s'],
               combat_samples=events['combat_samples'], hostile_samples=events['hostile_samples'],
               max_hostile_actors=max(len(s['hostile']) for s in samples), fcl_load_ms=int(fcl_load),
               observations_sha256=digest(p/'combat.json'))
    path = p/'live.json'
    if replay or path.exists():
        require(encode(live) == path.read_bytes(), 'Archive replay differs for '+tag)
    else:
        with path.open('xb') as output:
            output.write(encode(live))
    return row


def compare(rows):
    require(tuple(r['tag'] for r in rows) == ORDER, 'Expected Cold, Verify, A1-B1-B2-A2')
    require(all(datetime.fromisoformat(a['end']) < datetime.fromisoformat(b['start'])
                for a, b in zip(rows, rows[1:])), 'Overlapping or reordered trials')
    for key in ('snapshot', 'caches', 'cell_offsets'):
        require(all(row[key] == rows[0][key] for row in rows), 'Changed '+key)
    require([row['live']['mode'] for row in rows] == ['fast','verify','control','fast','fast','control'],
            'Wrong release mode')
    for row in rows[2:]:
        require(row['fingerprints'] == rows[0]['fingerprints'], 'World fingerprint drift')
        check_content(rows[2]['live'], row['live'])
        require(row['live']['kid_matches'] == rows[2]['live']['kid_matches'], 'ABBA KID distribution changed')
    result = {}
    for key in FIELDS:
        a, b, c, d = [row[key] if key in row else row['live'][key] for row in rows[2:]]
        result[key] = {k:round(v, 6) for k, v in dict(beta1=mean([a,d]), beta2=mean([b,c]),
                       delta=mean([b-a,c-d]), pair1=b-a, pair2=c-d).items()}
    return dict(runs=rows, beta2_minus_beta1=result)


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--root', type=Path, default=ROOT/'.local')
    cli.add_argument('--replay', action='store_true')
    cli.add_argument('--run', choices=ORDER)
    args = cli.parse_args()
    if args.run:
        run = read_run(args.root, args.run, args.replay)
        print(args.run, run['menu_s'], run['load_s'], run['live']['mode'])
    else:
        data = encode(compare([read_run(args.root, tag, args.replay) for tag in ORDER]))
        if args.replay:
            require(REPORT.read_bytes() == data, 'Comparison replay differs')
            print('PASS seven logs x six runs, comparison byte identical')
        else:
            REPORT.parent.mkdir(parents=True, exist_ok=True)
            REPORT.write_bytes(data)
