"""Check the paired trial and split MO2 time, total menu time and process CPU."""
import argparse
import csv
from datetime import datetime
from pathlib import Path
import json
import re
from statistics import median

ROOT = Path(__file__).resolve().parents[2]
DIR = ROOT/'verification/mo2'
TRIAL = ROOT/'.local/vfsTrial'


def json_file(path):
    return json.loads(path.read_text(encoding='utf-8-sig'))


def ensure(test, reason):
    if not test:
        raise ValueError(reason)


def attached(text, pid):
    parts = re.split(r'^usvfs dll \S+ initialized in process (\d+)\s*$', text, flags=re.M)
    segments = [block for owner,block in zip(parts[1::2],parts[2::2]) if int(owner)==pid]
    ensure(len(segments)==1, 'Expected one USVFS initialization for this PID')
    m = re.search(r'^attached to mod_organizer_instance_\d+ with (\d+) nodes, size ([,\d]+) B',
                  segments[0], re.M)
    ensure(m and int(m[1]) % 2 == 1, 'Tree count missing or invalid')
    return (int(m[1])+1)//2, int(m[2].replace(',',''))


def process_at(rows, run, field, phase):
    meta = run['session']
    stop = datetime.fromisoformat(run['timestamps'][phase]).timestamp()
    start = datetime.fromisoformat(meta[field]).timestamp()
    series = [r for r in rows if r['label']==meta['label'] and
              int(r['pid'])==meta[field+'_pid'] and abs(float(r['born'])-start)<0.1
              and start <= datetime.fromisoformat(r['time']).timestamp() <= stop]
    ensure(series, 'Missing process samples')
    last = series[-1]
    lag = stop - datetime.fromisoformat(last['time']).timestamp()
    ensure(lag <= 1.5, 'Stale process snapshot')
    return dict(sample_lag=round(lag,3), cpu=round(float(last['cpu']),3),
                kernel=round(float(last['kernel']),3), read_count=int(last['read_count']),
                read_MiB=round(int(last['read_bytes'])/2**20,2),
                peak_sampled_rss_MiB=round(max(int(i['rss']) for i in series)/2**20,2),
                captured=len(series))


def root_io(rows, run):
    """Bound total MO2 read counters between process samples bracketing the build."""
    meta = run['session']
    mo = datetime.fromisoformat(meta['mo']).timestamp()
    begin = mo+run['seconds']['mo_before_root']
    end = begin+run['seconds']['root_build']
    s = [(datetime.fromisoformat(r['time']).timestamp(), int(r['read_bytes']),
          float(r['cpu'])) for r in rows if r['label']==meta['label'] and
         int(r['pid'])==meta['mo_pid'] and abs(float(r['born'])-mo)<0.1]
    inside = [r for r in s if begin+0.01 <= r[0] <= end-0.01]
    ensure(len(inside)>=2, 'Missing Root Builder window')
    first = max(r for r in s if r[0]<begin-0.01)
    last = min(r for r in s if r[0]>end+0.01)
    return dict(inside_read_MiB=round((inside[-1][1]-inside[0][1])/2**20,1),
                outside_read_MiB=round((last[1]-first[1])/2**20,1),
                inside_cpu_s=round(inside[-1][2]-inside[0][2],3),
                outside_cpu_s=round(last[2]-first[2],3),
                outer_duration_s=round(last[0]-first[0],3))


def check(runs, reference, package, profile):
    comparisons = {}
    sessions = set()
    results = []
    for run in runs:
        meta = run['session']
        label = meta['label']
        kind = 'stock' if label.startswith('stock') else 'tkl'
        ensure(label.startswith(('stock','tkl')) and meta['usvfs_hash']==package[
            'original' if kind=='stock' else 'x64'], 'DLL mismatch')
        ensure(meta['usvfs']=='0.5.7.2-pr99-alpha.9'+('' if kind=='stock' else '-tkl.1'),
               'Unexpected version')
        ensure(meta['profile']==profile['profile'] and meta['modlist'].lower()==profile['modlist'],
               'Profile changed')
        identity = tuple(meta[key] for key in ('profile','mo2','kid','plugins_idle','modlist'))
        ensure(identity == tuple(reference[0]['session'][key] for key in (
            'profile','mo2','kid','plugins_idle','modlist')), 'Mismatch against indexed KID reference')
        ensure(run['kid_mode']=='index' and run['devbench']['menu']['main'], 'Incorrect launch')
        ensure(run['kid_rows']==5786 and run['kid_ini']==356 and any(
               r['kid_totals_sha256']==run['kid_totals_sha256'] and
               r['kid_order']['totals']==run['kid_order']['totals'] for r in reference),
               'Unexpected KID result set')
        ensure(meta['mo'] not in sessions and label not in comparisons, 'Repeated run')
        comparisons[label] = kind
        sessions.add(meta['mo'])
        results.append(kind)
    ensure(set(results)=={'stock','tkl'}, 'Both variants required')
    return results

def analyze(labels):
    runs = [json_file(DIR / (label+'.json')) for label in labels]
    reference = [json_file(ROOT/'verification/startup'/f'index{i}.json') for i in range(1,5)]
    variants = check(runs, reference, json_file(DIR/'package.json'), json_file(DIR/'inventory.json'))
    with (TRIAL/'process.csv').open(encoding='utf8', newline='') as f:
        rows = list(csv.DictReader(f))
    out = []
    for run, kind in zip(runs, variants):
        meta = run['session']
        log = (TRIAL/meta['label']/'usvfs.log').read_text(encoding='utf8',errors='replace')
        root, initial = attached(log,meta['mo_pid'])
        count, size = attached(log,meta['game_pid'])
        ensure(root==1 and size==256*2**20 and initial==(4 if kind=='stock' else 256)*2**20,
               'Unexpected starting or final allocation')
        growth = run['usvfs_tree']['growth_steps']
        ensure(growth==(6 if kind=='stock' else 0),'Unexpected growth count')
        rec = dict(label=meta['label'], variant=kind, initial_MiB=initial//2**20,
                   growth=growth, game_attach_nodes=count, seconds=run['seconds'],
                   cpu=run['system_cpu'], root_interval=root_io(rows,run),
                   mo_at_game=process_at(rows,run,'mo','game'),
                   game_at_menu=process_at(rows,run,'game','menu'))
        out.append(rec)
    ensure(len({r['game_attach_nodes'] for r in out})==1,'Different tree sizes at game attach')
    data = {}
    for field, name in [('seconds',x) for x in [
            'mo_before_root','root_build','mappings_to_game','mo_to_game','game_to_input',
            'input_to_data','game_to_data','data_to_menu','kid_distribution',
            'game_to_menu','mo_to_menu']] + [('mo_at_game','cpu'),('game_at_menu','cpu')]:
        key = name if field=='seconds' else field+'_cpu'
        pair = {v:[r[field][name] for r in out if r['variant']==v] for v in ('stock','tkl')}
        data[key] = {**pair, 'median_stock':round(median(pair['stock']),4),
                     'median_tkl':round(median(pair['tkl']),4),
                     'delta':round(median(pair['tkl'])-median(pair['stock']),4)}
    return dict(trials=out, comparison=data)


if __name__=='__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('labels', nargs='+')
    summary = analyze(ap.parse_args().labels)
    (DIR/'comparison.json').write_text(json.dumps(summary,indent=2)+'\n',encoding='utf8')
    print(json.dumps(summary['comparison'],indent=2))
