"""Rebuild the node probe, final audit and three chronological pairs from local archives."""
from datetime import datetime
from pathlib import Path
from statistics import mean
import argparse
import re
import sys

from startup.kid.compare_trial import paired
from startup.oar.compare_oarfcl import COMBO_FIELDS, DLL, INI, OAR_SHA, ORIGINAL, check_content, encode, study
from startup.suite.phase3_timing import stamp
from startup.suite.compare_phase3 import phases
from startup.suite.compare_trials import load, log, require

ORDER = ('Verify','Verify2','A1','B1','B2','A2','A3','B3')
FIELDS = COMBO_FIELDS + ('other_listeners_s','outside_dispatch_s','mo_game_s','game_to_input',
                         'input_to_data','input_to_sources','sources_to_data','data_to_ready','pre_post_load_s')


def run(root, name):
    return engine_run(root/('suiteEngine21'+name), name, 'TN_autotest_base')


def engine_run(folder, name, save):
    row = study(folder, name, engine=True, save=save)
    p = folder/'B1'
    require(row['background_cores']['launch'] <= 2, 'CPU gate')
    game = datetime.fromisoformat(load(p/'session.json')['game'])
    fcl = log(p,'FasterCellLookup')
    accel = log(p,'LoadAccel')
    start = stamp(fcl, 'Phase: kInputLoaded', game)
    sources = stamp(accel, '] first call +', game)
    require(re.findall(r'SUMMARY at kPostLoadGame: .*?MISMATCHES (\d+)',accel) == ['0','0']
            and 'audit of every list: CLEAN' in accel, 'LoadAccel audit failed')
    duration, = re.findall(r'Phase: kPostLoadGame.*save load took (\d+) ms',fcl)
    before, after = (stamp(fcl,'Phase: k'+k+'LoadGame',game) for k in ('Pre','Post'))
    row['pre_post_load_s'] = int(duration)/1000
    require(0 < row['pre_post_load_s'] <= row['load_s'] and
            abs(row['pre_post_load_s']-(after-before).total_seconds()) < .003, 'Inconsistent first load')
    spans = phases(p, dict(mo_game=row['mo_game_s'],menu=row['menu_s']))
    del spans['mo_to_game']
    row.update(spans)
    row['input_to_sources'] = (sources-start).total_seconds()
    row['sources_to_data'] = round(row['input_to_data']-row['input_to_sources'],6)
    require(min(row['input_to_sources'], row['sources_to_data']) > 0, 'LoadAccel marker drift')
    return row


def summarize(runs, fields=FIELDS):
    require(tuple(runs) == ORDER, 'Expected two verification runs, ABBA and AB')
    rows = list(runs.values())
    require(all(datetime.fromisoformat(a['end']) < datetime.fromisoformat(b['start'])
                for a,b in zip(rows,rows[1:])), 'Runs reordered or overlapping')
    require(all(r['snapshot'] == rows[0]['snapshot'] and r['caches'] == rows[0]['caches'] for r in rows),
            'Changed baseline')
    require(rows[0]['dll'] != rows[1]['dll'] and rows[0]['ini'] == rows[1]['ini']
            and all(r['dll'] == rows[1]['dll'] for r in rows[2:]), 'Different payloads')
    require(runs['A3']['ini'] == runs['A1']['ini'] and runs['B3']['ini'] == runs['B1']['ini'], 'Third pair drift')
    abba = paired({k:runs[k] for k in ORDER[1:6]}, fields, validation='Verify2')
    all_pairs = {}
    for key in fields:
        off, on = ([runs[f'{arm}{i}'][key] for i in range(1,4)] for arm in 'AB')
        diff = [b-a for a,b in zip(off,on)]
        all_pairs[key] = dict(off=round(mean(off),6),on=round(mean(on),6),delta=round(mean(diff),6),
                              deltas=[round(d,6) for d in diff])
    return abba, all_pairs


def check_population(audit, row):
    # A directory makes 70164 return false but is not an API miss. Account
    # for every call, including the single-node successes, in both modes.
    require(audit['checked'] == audit['eligible'] == row['eligible'] > 0
            and row['directories'] == audit['directories']
            and row['misses']+row['skipped'] == audit['misses'] == 2*audit['checked']
            and row['misses']+row['directories']+row['single'] == row['native'],
            'Miss coverage drift')


def compare(root):
    runs = {name:run(root,name) for name in ORDER}
    ref = runs['Verify2']['live']
    for name,row in runs.items():
        live = row['live']
        row['same_sequence_as_verify2'] = check_content(ref,live)
        if not name.startswith('A'):
            require(live['master'] == ref['master'], 'Different master count')
            locations = live['locations']
            require(all(locations[k] == ref['locations'][k] for k in ('loops','visits','pairs','single','multi')),
                    'Location visit drift')
            if name!='Verify':
                check_population(ref['locations'],locations)
    abba, all_pairs = summarize(runs)
    return dict(version='1.2.1.5',original=dict(oar=OAR_SHA,fcl=DLL,ini=INI,kid=ORIGINAL),
                runs=runs, abba=abba, all_pairs=all_pairs,
                failed_world_checks=[k for k,r in runs.items() if r['world']['world_diff']])


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('root',type=Path)
    args = cli.parse_args()
    sys.stdout.buffer.write(encode(compare(args.root)))
