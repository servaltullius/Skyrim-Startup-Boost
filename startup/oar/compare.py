"""Compare OAR's startup and first-load behavior without publishing local paths."""
from collections import Counter
import argparse
import hashlib
import json
from pathlib import Path
import re
from startup.suite.compare_trials import data, load, log, require, summarize


def groups(text):
    rows = re.findall(r'^\[[^\]]+\] \[\s*\d+\s*\] \[([A-Z])\] (.*)$', text, re.M)
    require(len(rows) == len(text.splitlines()), 'Unexpected OAR log format')
    # Start and time-summary messages refer to the same work. Count each
    # start once, retaining duplicate paths and ignoring worker completion order.
    return {
        'projects': Counter(s for _, s in rows if s.startswith('Creating replacement animations for ')),
        'duplicates': Counter(s for _, s in rows if s.startswith('Filtered out ')),
        'flags': Counter(s for _, s in rows if s.startswith('original animation ')),
        'warnings': Counter(s for k, s in rows if k == 'W'),
        'errors': Counter(s for k, s in rows if k in 'EC'),
    }


def digest(rows):
    return hashlib.sha256(json.dumps(sorted(rows.items())).encode()).hexdigest()


def counters(lines, tag):
    return [{key: int(value) for key, value in re.findall(r'(\w+)=(\d+)', line)}
            for line in lines if line.startswith(tag + ' ')]


def validate_trial(run, audit):
    lines = run['oar_modules']
    mode = 'true' if audit else 'false'
    require(f'OAR_PROJECTS installed=true audit={mode}' in lines and 'OAR_DONE disable=0' in lines,
            'OAR module did not complete')
    names, order, results = (counters(lines, tag) for tag in ('OAR_NAMES', 'OAR_ORDER', 'OAR_RESULT'))
    require(results and len(names) == len(order) == len(results), 'Incomplete project summaries')
    inputs = counters(lines, 'OAR_INPUT')
    if inputs:
        require(len(inputs) == len(names) and all(row['verified'] == n['calls']
                for row, n in zip(inputs, names)), 'Incomplete name or hash verification')
    require(not any('fallback=true' in line for line in lines), 'OAR fallback')
    for n, o, r in zip(names, order, results):
        require(n['calls'] == n['new'] + n['existing'] + n['hashes'] + n['native'], 'Name counts')
        require(n['different'] == o['different'] == 0 and n['checked'] > 0 and o['checked'] > 0,
                'Missing or divergent OAR comparisons')
        require(r['names'] > 0 and r['lists'] > 0 and r['rows'] >= r['lists'], 'Empty result')
        if audit:
            require(n['checked'] == n['new'] + n['existing'] and o['checked'] == o['stationary'],
                    'Incomplete audit')
        else:
            require(n['checked'] < n['new'] + n['existing'] and o['checked'] < o['stationary'],
                    'No acceleration')
    return results


def verify_pair(audit, fast):
    require(audit['dll_sha256'] == fast['dll_sha256'], 'Different DLLs')
    native, accelerated = validate_trial(audit, True), validate_trial(fast, False)
    require(len(native) == len(accelerated), 'Different project count')
    left, right = (counters(run['oar_modules'], 'OAR_INPUT') for run in (audit, fast))
    require(len(left) == len(right), 'Different instrumentation')
    outcomes = []
    for i, (a, b) in enumerate(zip(native, accelerated)):
        same_input = not left or left[i]['sequence'] == right[i]['sequence']
        if left:
            for key in ('base', 'requests', 'members', 'verified'):
                require(left[i][key] == right[i][key], 'Different OAR content: ' + key)
        for key in ('names', 'lists', 'rows'):
            require(a[key] == b[key], 'Different OAR count: ' + key)
        if same_input:
            require(a == b, 'Project results differ on identical or unmeasured input')
        outcomes.append(dict(input_order_equal=same_input if left else None,
                             path_order_equal=a['paths'] == b['paths'], list_order_equal=a['order'] == b['order']))
    require(audit['oar_default_duplicates'] == fast['oar_default_duplicates'], 'Different duplicates')
    require(fast['world_diff'] == [] and fast['oar_diffs'] == {}, 'Different world or OAR logs')
    return outcomes


def compare(folders, menu):
    output = summarize(folders + menu, menu)
    reference = None
    environment = None
    effects = None
    for folder, result in zip(folders + menu, output.values()):
        deployed = load(folder / 'deployment.json')
        restored = load(folder / 'restore.json')
        expected = {'ActiveStartupSuite.' + ext: result[ext + '_sha256'] for ext in ('dll', 'ini')}
        require(deployed['payload'] == expected and deployed['stock_usvfs'] and deployed['stock_rootbuilder'],
                'Unexpected deployment')
        require(Counter(f['sha256'] for f in restored['deployment']) == Counter(expected.values())
                and not restored['saves'], 'Changed trial files or unexpected save')
        fingerprints = (deployed['providers'], {k: v['sha256'] for k, v in deployed['caches'].items()})
        if environment is None:
            environment = fingerprints
        require(environment == fingerprints, 'Providers or caches changed between runs')
        result['oar_sha256'] = deployed['providers']['openanimationreplacer.dll']
        if folder not in menu:
            world = load(folder / 'world_before_save.json')['world_before_save']
            rows = data(world, 'effects')['activeEffects']
            require(len(rows) == result['effects'], 'Incomplete effect probe')
            active = Counter(tuple((row.get(k) or {}).get('formId') for k in ('effect', 'spell'))
                             for row in rows)
            if effects is None:
                effects = active
            result['effects_removed'] = (effects - active).total()
            result['effects_added'] = (active - effects).total()
        text = log(folder, 'OpenAnimationReplacer')
        marks = groups(text)
        require(marks['projects'].total() >= 2 and len(result['oar_sections']) == 3 and
                len(result['oar_parsing']) == 3, 'Incomplete project trace')
        if reference is None:
            reference = marks
        result['oar_counts'] = {k: v.total() for k, v in marks.items()}
        result['oar_digests'] = {k: digest(v) for k, v in marks.items()}
        result['oar_diffs'] = None if folder in menu else {
            k: [(reference[k] - v).total(), (v - reference[k]).total()]
            for k, v in marks.items() if v != reference[k]}
        result['oar_default_duplicates'] = {
            name: int(n) for n, name in re.findall(
                r'Filtered out (\d+) duplicate animations in project (DefaultMale|DefaultFemale)\b', text)
        }
        result['oar_updates'] = [int(x)/1000 for x in re.findall(
            r'Updating animations in submods: (\d+)ms', text)[:2]]
        result['oar_modules'] = re.findall(r'\] (OAR_[^\n]+)', log(folder, 'ActiveStartupSuite'))
        state = load(folder.parent / 'final.json')
        session = load(folder.parent / 'session-after.json')
        require(not state['aborted'] and not state['new_crashes'] and state['snapshot_unchanged']
                and state['deployment_absent'] and not state['save_drift'] and state['ini']['only_counter']
                and not session['running'] and not session['locked']
                and not load(folder.parent / 'lock-after.json')['locked'],
                'Incomplete restoration')
    return output


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('folders', nargs='+', type=Path)
    parser.add_argument('--menu-only', nargs='+', type=Path, default=[])
    args = parser.parse_args()
    print(json.dumps(compare(args.folders, args.menu_only), indent=2))
