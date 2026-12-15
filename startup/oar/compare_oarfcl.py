"""Reproduce the single-DLL OAR/FCL audit and chronological ABBA comparison."""
import argparse
from datetime import datetime
from pathlib import Path
import sys

from startup.kid.compare_trial import MODES, paired, verified_run
from startup.oar.capture_oarfcl import DLL, INI, KID, ORIGINAL, OAR_SHA, encode, replay
from startup.suite.compare_trials import distribution, load, log, require
from startup.dispatch.analyze import intervals
from startup.kid.capture_trial import archive

FIELDS = ('fcl_s','oar_s','first_s','second_s','third_s','adding_s','updates_s','menu_s','load_s')
COMBO_FIELDS = ('lookup_s','distribution_s','kid_s','combined_s') + FIELDS
COMBO_MODES = dict(Verify='verify', A1='control', B1='fast', B2='fast', A2='control', Verify2='verify')


def study(folder, name, *, combo=False, engine=False, save='TN_autotest_base'):
    p = folder/'B1'
    live = replay(p, combo=combo, engine=engine)
    combo = combo or engine
    fields, modes = (COMBO_FIELDS, COMBO_MODES) if combo else (FIELDS, MODES)
    expected = {'A':'control', 'B':'fast', 'V':'verify'}[name[0]] if engine else modes[name]
    require(live['mode'] == expected, 'Unexpected mode')
    run = verified_run(folder, live, live['kid_matches'], distribution(log(p,KID)), fields[:-2], save=save)
    # Separate nonoverlapping dispatch boundaries from the menu total.
    # The post-ready CPU sample describes context only, never an exclusion rule.
    session = load(p/'session.json')
    skse, _ = archive(p, datetime.fromisoformat(session['game']).timestamp(), ('skse64',))
    rows = intervals(skse, load(p/'arrival.json'), session['game_pid'])
    dispatch = sum(r['observed_ms'] for r in rows)/1000
    selected = live['combined_s'] if combo else live['fcl_s']+live['oar_s']
    run['other_listeners_s'] = round(dispatch-selected, 6)
    run['outside_dispatch_s'] = round(run['menu_s']-dispatch, 6)
    run['background_cores'] = {key:load(p/f'bgload-{key}.json')['background_cores']
                               for key in ('launch','ready')}
    if combo:
        samples = load(p/'bgload-history.json')['samples']
        require(samples[-1] == load(p/'bgload-launch.json') and
                all(s['seconds'] >= 3 for s in samples), 'Missing CPU sample')
        run['background_cores']['preflight'] = [s['background_cores'] for s in samples]
    world = run['world']
    require(sorted(world['actor_delta']) == world['changed_values'], 'Missing actor diagnostics')
    if 'registration' in live:
        times = live['registration']
        get, add = (round(times[k]/1e9, 9) for k in ('get_ns','add_ns'))
        other = round(run['adding_s']-get-add, 9)
        require(other >= -0.001, 'Overlapping registration timers')
        run['adding_detail_s'] = dict(get=get, nested_wait=times['wait_ns']/1e9, register=add, remainder=other)
    return run


def check_content(ref, live):
    require(ref['evidence'] == live['evidence'] and ref['window']['coverage'] == live['window']['coverage'],
            'OAR or FCL drift')
    same = []
    for a, b, x, y in zip(ref['inputs'], live['inputs'], ref['projects'], live['projects'], strict=True):
        require(all(a[k] == b[k] for k in ('base','requests','members','verified'))
                and all(x[k] == y[k] for k in ('names','lists','rows')), 'Different membership or flags')
        same.append(a['sequence'] == b['sequence'])
        if same[-1]:
            require(x == y, 'Different order for identical input')
    return same


def combo_pairs(runs, fields):
    # Keep the additional world probe in the report even when either probe fails.
    require(list(runs) == list(COMBO_MODES), 'Expected Verify, ABBA and Verify2')
    first, last = runs['Verify'], runs['Verify2']
    require(datetime.fromisoformat(runs['A2']['end']) < datetime.fromisoformat(last['start'])
            and all(first[k] == last[k] for k in ('dll','ini','snapshot','caches')), 'Different Verify2 baseline')
    return paired({k:v for k,v in runs.items() if k!='Verify2'}, fields, validation='Verify')


def compare(root, *, combo=False):
    prefix, modes, fields = ('suiteCombo20', COMBO_MODES, COMBO_FIELDS) if combo else ('suiteOarFcl19', MODES, FIELDS)
    runs = {name: study(root/(prefix+name), name, combo=combo) for name in modes}
    validation = next(iter(modes))
    ref = runs[validation]['live']
    for row in runs.values():
        row['same_sequence_as_'+validation.lower()] = check_content(ref, row['live'])
    original = dict(oar=OAR_SHA,fcl=DLL,ini=INI)
    if combo:
        original['kid'] = ORIGINAL
    fields += ('other_listeners_s','outside_dispatch_s')
    return dict(version='1.2.1.4' if combo else '1.2.1.3', original=original,
                runs=runs, paired=combo_pairs(runs, fields) if combo else paired(runs, fields),
                failed_world_checks=[name for name,r in runs.items() if r['world']['world_diff']])


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('root', type=Path)
    cli.add_argument('--combo', action='store_true', help='VerifyEnd and ABBA for ComboTrial 1.2.1.4')
    args = cli.parse_args()
    sys.stdout.buffer.write(encode(compare(args.root, combo=args.combo)))
