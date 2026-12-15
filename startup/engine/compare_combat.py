"""Rebuild the counterbalanced EngineTrial single-toggle and indoor comparisons."""
import argparse
from datetime import datetime
from hashlib import sha256
from pathlib import Path
from statistics import mean
import sys

from startup.engine.combat import INDOOR, OUTDOOR, POINTS
from startup.engine.compare_trial import FIELDS, check_population, engine_run
from startup.oar.compare_oarfcl import check_content, encode, replay
from startup.suite.compare_trials import load, require

ORDER = ('A1', 'M1', 'G1', 'B1', 'B2', 'G2', 'M2', 'A2', 'Ai', 'Bi')
ARMS = {'A': (), 'M': ('master',), 'G': ('locations',), 'B': ('master', 'locations')}


def timeline(samples, world):
    require([s['second'] for s in samples] == list(range(36)), 'Missing combat samples')
    # The first VM reply can stall during HUD initialization. Keep its actual
    # timestamp and require subsequent checkpoints to fall in their own second.
    require(all(type(s['combat']) is bool and s['elapsed_s'] >= s['second']
                and (s['second'] not in POINTS[1:] or s['elapsed_s'] < s['second'] + 1)
                and s['actors'] >= len(s['hostile']) and s['cell'] == samples[0]['cell']
                for s in samples), 'Invalid combat probes')
    require(all(a['frame'] < b['frame'] and a['elapsed_s'] < b['elapsed_s'] for a,b in zip(samples, samples[1:]))
            and samples[-1]['frame'] - samples[0]['frame'] == world['frames']
            and world['actor_in_combat'] is samples[-1]['combat']
            and all(samples[0][k] == world['initial_values'][k]['current'] for k in ('health','magicka')),
            'World and combat observations disagree')
    transitions = [s for i,s in enumerate(samples) if s['combat'] != (samples[i-1]['combat'] if i else False)]
    attackers = {}
    for s in samples:
        for enemy in s['hostile']:
            if enemy.get('target') and int(enemy['target'],16) == 0x14:
                ref = enemy['ref']
                first = next(p for p in samples if any(h['ref'] == ref for h in p['hostile']))
                attackers.setdefault(ref, dict(first_seen=first['elapsed_s'], first_targeting=s['elapsed_s'],
                                               first_distance=next(h['distance'] for h in first['hostile']
                                                                   if h['ref'] == ref),
                                               race=enemy.get('race'), race_editor=enemy.get('race_editor')))
    return dict(checkpoints=[samples[i] for i in POINTS], transitions=transitions,
                attackers=attackers,
                combat_samples=sum(s['combat'] for s in samples),
                hostile_samples=sum(bool(s['hostile']) for s in samples),
                max_lag_s=round(max(s['elapsed_s']-s['second'] for s in samples),3))


def summarize(runs, fields=FIELDS):
    require(tuple(runs) == ORDER, 'Expected AMGB, BGMA, indoor AB')
    rows = list(runs.values())
    require(all(datetime.fromisoformat(a['end']) < datetime.fromisoformat(b['start'])
                for a,b in zip(rows,rows[1:])), 'Reordered or overlapping trials')
    for key in ('dll','snapshot','caches'):
        require(all(row[key] == rows[0][key] for row in rows), 'Changed '+key)
    require(len({row['ini'] for row in rows}) == len(ARMS), 'INI arms not distinct')
    result = {}
    for arm, expected in ARMS.items():
        for name, row in runs.items():
            if name[0] == arm:
                require(row['ini'] == runs[arm+'1']['ini'] and
                        tuple(k for k in ARMS['B'] if k in row['live']) == expected, 'Arm mismatch')
        times = {}
        for field in fields:
            values = [runs[arm+i][field] for i in '12']
            savings = [runs['A'+i][field]-v for i,v in zip('12',values)]
            times[field] = dict(mean=round(mean(values),6), saved=round(mean(savings),6),
                                paired_savings=[round(v,6) for v in savings])
        result[arm] = times
    return result


def compare(root):
    audit = replay(root/'suiteEngine21Verify2/B1', engine=True)
    indoor_ref = replay(root/'suiteH1IndoorRef/B1', engine=True)
    require(indoor_ref['mode'] == 'control', 'Expected an indoor control')
    # Verification of the two default projects is shared across saves. Only
    # the later first-load project list and duplicate counts are cell-specific.
    indoor_audit = dict(audit, evidence=indoor_ref['evidence'])
    runs = {}
    for name in ORDER:
        folder = root/('suiteH1'+name)
        save = INDOOR if name.endswith('i') else OUTDOOR
        row = engine_run(folder, 'A' if name.startswith('A') else 'B', save)
        world = row['world']
        if save == OUTDOOR:
            require(not world['world_diff'], f"Outdoor world drift in {name}: {world['world_diff']}")
        live = row['live']
        reference = audit if save == OUTDOOR else indoor_audit
        row['same_sequence_as_verify2'] = check_content(reference, live)
        if 'master' in live:
            require(live['master'] == audit['master'], 'Master count drift')
        if 'locations' in live:
            loc = live['locations']
            require('same_loop' not in loc and all(loc[k] == audit['locations'][k]
                    for k in ('loops','visits','pairs','single','multi')), 'Unexpected location counters')
            check_population(audit['locations'], loc)
        archive = folder/'B1/combat.json'
        row['observation'] = timeline(load(archive), world)
        row['observation']['sha256'] = sha256(archive.read_bytes()).hexdigest()
        # The historical probe is outdoors. Cross-save differences are not treatment effects.
        if save == INDOOR:
            world['save'] = 'Save120 / Dragonsreach'
            world['vs_outdoor_reference'] = {k:world.pop(k) for k in
                ('world_diff','actor_delta','changed_values','player_fields')}
        runs[name] = row

    outdoor = summarize(runs)
    a, b = runs['Ai'], runs['Bi']
    controls = [row['observation']['checkpoints'][0]['cell'] for row in runs.values()]
    require(len(set(controls[:8])) == 1 and controls[8] == controls[9] != controls[0], 'Unexpected cells')
    left, right = (r['world']['fingerprints'] for r in (a,b))
    require(left.keys() == right.keys() == {'inventory','quests','mcm','skyui','difficulty','player'},
            'Missing world fields')
    indoor = dict(world_diff=[k for k in left if left[k] != right[k]],
                  combat_samples=sum(r['observation']['combat_samples'] for r in (a,b)),
                  savings={f:round(a[f]-b[f],6) for f in FIELDS})
    return dict(version='1.2.1.5', runs=runs, outdoor=outdoor, indoor=indoor)


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('root',type=Path)
    sys.stdout.buffer.write(encode(compare(cli.parse_args().root)))
