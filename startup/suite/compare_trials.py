"""Summarize local DevBench trials without exporting saves, paths or player data."""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import re


def load(path):
    return json.loads(path.read_text(encoding='utf-8-sig'))


def log(folder, name):
    return (folder / 'logs' / (name + '.log')).read_text(encoding='utf-8-sig', errors='replace')


def require(ok, message):
    if not ok:
        raise ValueError(message)


def stages(text):
    # Adjacent suite markers on the same wall clock. This partitions elapsed
    # time, independent of nested/overlapping work recorded by other mods.
    marks = ('SUITE_INIT1', 'Schedule0', 'SUITE_DATA1', 'SUITE_MENU1')
    times = []
    for mark in marks:
        matches = re.findall(r'^\[(\d\d):(\d\d):(\d\d)\.(\d{3})\].*?\] ' + mark + r'\b', text, re.M)
        require(len(matches) == 1, 'Missing or duplicate marker ' + mark)
        h, m, s, ms = map(int, matches[0])
        times.append(((h * 60 + m) * 60 + s) * 1000 + ms)
    intervals = [(b - a) % 86400000 for a, b in zip(times, times[1:])]
    require(sum(intervals) < 43200000, 'Check trial clock and marker sequence')
    return dict(zip(('init_input', 'input_data', 'data_menu'), (n / 1000 for n in intervals)))


def distribution(text):
    # Keep duplicate rows and distinguish same-name entries from separate plugins.
    # KID 5 writes the thread after the time, with spaces up to five characters.
    rows = re.findall(r'^\[[^\]]+\]\s+(?:\[\d+\s*\]\s+)?(.+?) added to (\d+)/(\d+)\s*$', text, re.M)
    require(rows, 'No KID distribution counts')
    # FFxxxxxx is allocated at runtime. Do not discard persistent plugin IDs,
    # the editor ID, denominators, or any count differences.
    return Counter((re.sub(r' \[0xFF[0-9A-Fa-f]{6}\]$', '', name), int(n), int(total))
                   for name, n, total in rows)


def data(w, name):
    row = w[name]
    require(row['ok'], 'Missing world probe: ' + name)
    d = row['data']
    return d.get('result', d)


def snapshot(w):
    inv = data(w, 'inventory')
    quests = data(w, 'quests')
    mcm, ski = data(w, 'papyrus_mcm'), data(w, 'papyrus_ski')
    require(not any(d.get('truncated') for d in (inv, quests, mcm, ski)), 'Truncated world probe')
    records = {
        'inventory': Counter((item['formId'], item['count'], item['equipped']) for item in inv['items']),
        'quests': Counter((q['formId'], q['editorId'], q['stage'], q['active'], q['completed'])
                          for q in quests['quests']),
        'mcm': Counter(s.casefold() for s in mcm['scripts']),
        'skyui': Counter(ski['scripts']),
        'player': Counter([json.dumps(data(w, 'player'), sort_keys=True)]),
        'difficulty': Counter([data(w, 'difficulty')['level']])
    }
    require(all(records.values()), 'Incomplete world probe')
    return records


def read(folder, menu_only=False):
    done = load(folder / 'complete.json')
    shutdown = load(folder / 'shutdown.json')
    require(done['ready'] and not done['crashes'] and not done['timeout'] and shutdown['rootbuilder_clear']
            and not shutdown['unexpected_save_changes'], 'Trial incomplete')
    time = load(folder / 'timing.json')
    probe = None if menu_only else load(folder / 'world_before_save.json')
    if probe is not None:
        require(probe['ready']['state']['playerLoaded'] and probe['menu_timeline']
                and probe['journal_open']['ok'] and probe['journal_close']['ok']
                and all(t['messageBoxOpen'] is False for t in probe['menu_timeline']), 'Unexpected world state')
    kid = log(folder, 'po3_KeywordItemDistributor')
    oar = log(folder, 'OpenAnimationReplacer')
    rows = distribution(kid)
    world = snapshot(probe['world_before_save']) if probe is not None else {}
    suite = log(folder, 'ActiveStartupSuite') if done['suite_log'] else ''
    measures = {
        'menu': time['mo_to_ready_sec'],
        'load': probe['load_elapsed_sec'] if probe is not None else None,
        'game_menu': time['game_to_ready_sec'],
        'mo_game': time['mo_to_game_sec'],
        'stages': stages(suite) if suite else {},
        'cpu': time['cpu_at_launch'],
        'bg_launch': load(folder / 'bgload-launch.json')['background_cores'],
        'bg_ready': load(folder / 'bgload-ready.json')['background_cores'],
        'kid': int(re.search(r'Distribution took (\d+)', kid)[1])/1e6,
        'kid_lookup': int(re.search(r'Form lookup took (\d+)', kid)[1])/1e6,
        'effects': data(probe['world_before_save'], 'effects')['count'] if probe is not None else None,
        'oar_sections': [int(n)/1000 for n in re.findall(r'Total: (\d+)ms', oar)[:3]],
        'oar_parsing': [int(n)/1000 for n in re.findall(r'Parsing: (\d+)ms', oar)[:3]],
        'skypatcher': float(re.search(r'Game load finished in ([0-9.]+) seconds', log(folder, 'SkyPatcher'))[1]),
        'form_cache': 'installed form caching patch' in log(folder, 'EngineFixes'),
        'counts': {k: v.total() for k, v in world.items()},
        'kid_rows': rows.total(),
        'modules': re.findall(r'\] ((?:KID_|CNO_)[^\n]+)', suite),
        'warnings': len(re.findall(r'\[(?:W|E|C)\]', suite))
    }
    if done['suite_log']:
        for ext in ('dll', 'ini'):
            staged = folder.parent / 'staging' / ('ActiveStartupSuite.' + ext)
            if staged.is_file():
                measures[ext + '_sha256'] = hashlib.sha256(staged.read_bytes()).hexdigest().upper()
    return measures, rows, world


def summarize(folders, menu_only=()):
    result = {}
    reference = None
    for run in folders:
        tag = run.parent.name + '/' + run.name
        metrics, rows, world = read(run, run in menu_only)
        if reference is None:
            reference = rows, world
        prior, baseline = reference
        metrics['kid_removed'] = (prior - rows).total()
        metrics['kid_added'] = (rows - prior).total()
        metrics['world_diff'] = [k for k, v in world.items() if v != baseline.get(k)] if world and baseline else None
        require(tag not in result, 'Duplicate trial')
        result[tag] = metrics
    return result


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('folders', nargs='+', type=Path)
    parser.add_argument('--menu-only', nargs='+', type=Path, default=[])
    args = parser.parse_args()
    runs = summarize(args.folders + args.menu_only, args.menu_only)
    print(json.dumps(runs, indent=2, ensure_ascii=False))
