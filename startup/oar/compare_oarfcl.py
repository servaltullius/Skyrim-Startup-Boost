"""Reproduce the single-DLL OAR/FCL audit and chronological ABBA comparison."""
import argparse
from datetime import datetime
from pathlib import Path
import sys

from startup.kid.compare_trial import MODES, paired, verified_run
from startup.oar.capture_oarfcl import DLL, INI, KID, OAR_SHA, encode, replay
from startup.suite.compare_trials import distribution, load, log, require
from startup.dispatch.analyze import intervals
from startup.kid.capture_trial import archive

FIELDS = ('fcl_s','oar_s','first_s','second_s','third_s','adding_s','updates_s','menu_s','load_s')


def study(folder, name):
    p = folder/'B1'
    live = replay(p)
    require(live['mode'] == MODES[name], 'Unexpected mode')
    run = verified_run(folder, live, live['kid_matches'], distribution(log(p,KID)), FIELDS[:-2])
    # Separate nonoverlapping dispatch boundaries from the menu total.
    # The post-ready CPU sample describes context only, never an exclusion rule.
    session = load(p/'session.json')
    skse, _ = archive(p, datetime.fromisoformat(session['game']).timestamp(), ('skse64',))
    rows = intervals(skse, load(p/'arrival.json'), session['game_pid'])
    dispatch = sum(r['observed_ms'] for r in rows)/1000
    run['other_listeners_s'] = round(dispatch-live['fcl_s']-live['oar_s'], 6)
    run['outside_dispatch_s'] = round(run['menu_s']-dispatch, 6)
    run['background_cores'] = {key:load(p/f'bgload-{key}.json')['background_cores']
                               for key in ('launch','ready')}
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


def compare(root):
    runs = {name: study(root/('suiteOarFcl19'+name), name) for name in MODES}
    ref = runs['Audit']['live']
    for row in runs.values():
        row['same_sequence_as_audit'] = check_content(ref, row['live'])
    return dict(version='1.2.1.3', original=dict(oar=OAR_SHA,fcl=DLL,ini=INI),
                runs=runs, paired=paired(runs, FIELDS+('other_listeners_s','outside_dispatch_s')),
                failed_world_checks=[name for name,r in runs.items() if r['world']['world_diff']])


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('root', type=Path)
    args = cli.parse_args()
    sys.stdout.buffer.write(encode(compare(args.root)))
