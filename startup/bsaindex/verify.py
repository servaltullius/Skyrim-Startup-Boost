"""Cross-check the real BSA map, closed-start times, content, and restoration."""
import argparse
from hashlib import sha256
from pathlib import Path
import re
from statistics import mean, median
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from startup.earlyviews.verify import (run as launch, PIN, TAGS, FLAGS, healthy, load, read, check, store,
                                        sha, verify_save, STAGES, direct)

EARLY = (1, 2, 2, 2, 2, 2, 2, 2)
MODES = (True, True, False, True, True, False, False, True)
FLAG = 'SkyrimStartupArchives.fast'
PRIOR = ROOT/'.local/routeCostTrial/B4/Modex.log'
IMAGE = ROOT/'.local/archiveClient132/optimized/PGLite.dll'
SHA = '7A81FAD6BAC300A6A109AFC04ECB61C104E293977EFD6A5B7E830BCB6F2CB1BB'
REFERENCE = ROOT/'.local/routeCostTrial/B4/PGLite.log'


def numbers(log, regex):
    hits = re.findall(regex, log)
    check(len(hits) == 1, 'absent or duplicate ' + regex[:28])
    return tuple(int(n) for n in (hits[0] if isinstance(hits[0], tuple) else [hits[0]]))


def outputs(log):
    files, ms = numbers(log, r'File map of (\d+) files built in (\d+) ms')
    meshes, new, textures, extra = numbers(log, r'Read (\d+) meshes \((\d+) added to the cache\) '
        r'and classified (\d+) textures \((\d+) complex material classifications added to the cache\)')
    records = numbers(log, r'Offline output: (\d+) record models put back to stock, (\d+) keep another '
        r"plugin's value, (\d+) copies of its records mapped to stock, (\d+) not in the loaded game, "
        r'(\d+) generated textures left out of the file map')
    # Ignore path-specific timestamps, keep multiplicity and exact non-ASCII diagnostics.
    warnings = sorted(line.partition('] [warning] [')[2].partition('] ')[2]
                      for line in log.splitlines() if '] [warning] [' in line and ' in BSA ' in line)
    errors = [line for line in log.splitlines() if any(k in line for k in
              ('Failed to read BSA file version', 'Failed to get file pointer from BSA',
               'BSA is in INI but does not exist', 'Failed to read file:'))]
    check(files > 0 and meshes > 0 and textures > 0 and ms > 0 and not errors, 'archive read or mapping')
    return dict(files=files, meshes=meshes, new_meshes=new, textures=textures, new_textures=extra,
                records=list(records), archive_warnings=len(warnings),
                warnings_sha256=sha256('\n'.join(warnings).encode('utf8')).hexdigest())


def parse(log, enabled, expected):
    check(type(enabled) is bool, 'mode')
    pattern = (r'Archive directory enabled=(true|false) candidates=(\d+) indexed=(\d+) entries=(\d+) '
               r'native=(\d+) ms=(\d+)')
    results = re.findall(pattern, log)
    check(len(results) == 1 and results[0][0] == str(enabled).lower(), 'reader setting')
    total, fast, count, fallback, elapsed = map(int, results[0][1:])
    check(total == fast + fallback == expected['archives'] and elapsed > 0, 'archive count')
    check((fast, count) == ((expected['indexed'], expected['indexed_files']) if enabled else (0, 0)),
          'eligibility')
    reads, = numbers(log, r'Archive directory reads before engine handover=(\d+)')
    files, mapping = numbers(log, r'File map of (\d+) files built in (\d+) ms')
    ready, filems = numbers(log, r'Runtime environment ready in (\d+) ms: mod manager \d+ ms, file map (\d+) ms')
    wait, = numbers(log, r'waited (\d+) ms for it')
    held, = numbers(log, r'The main menu was held for (\d+) ms')
    check(abs(mapping - filems) <= 4 and files > 0 and 0 < elapsed <= filems + 4 and
          filems <= ready and wait <= held + 4, 'stage order')
    return dict(enabled=enabled, candidates=total, indexed=fast, native=fallback, entries=count,
                reads=reads, archive_ms=elapsed, map_ms=filems, background_ms=ready,
                environment_wait_ms=wait, menu_hold_ms=held)


def run(d):
    j = TAGS.index(d.name)
    check(load(d.parent/'before.json')['plugins']['PGLite.dll'] == SHA, 'client hash')
    result = launch(d, plan=EARLY, reference=PRIOR, prior_age=3)
    log = read(d/'PGLite.log')
    oracle = load(ROOT/'verification/bsaindex/audit.json')[1]
    check(oracle['mode'] == 'check' and oracle['checked'] == oracle['files'] == oracle['offsets'], 'oracle')
    result['archive'] = parse(log, MODES[j], oracle)
    result['output'] = outputs(log)
    check(result['output'] == outputs(read(REFERENCE)), 'different file mapping, classifications or warnings')
    check(result['archive']['menu_hold_ms'] == round(result['seconds']['pg_main_wait'] * 1000), 'hold')
    return result


def effect(rows):
    check([r['label'] for r in rows] == list(TAGS[2:]) and
          [r['archive']['enabled'] for r in rows] == list(MODES[2:]), 'incomplete crossover')

    def summarize(section, key):
        a, b = [], []
        for n in range(0, len(rows), 2):
            left, right = sorted(rows[n:n+2], key=lambda row: row['archive']['enabled'])
            check(not left['archive']['enabled'] and right['archive']['enabled'], 'pair')
            a.append(left[section][key])
            b.append(right[section][key])
        diff = [round(y - x, 6) for x, y in zip(a, b)]
        return dict(control=a, indexed=b, paired_delta=diff, control_mean=round(mean(a), 6),
                    indexed_mean=round(mean(b), 6), delta=round(mean(diff), 6),
                    median_delta=round(median(diff), 6))

    return {key: summarize(group, key) for group, keys in [
        ('intervals', (*STAGES, 'ready')), ('archive', ('archive_ms', 'map_ms', 'background_ms',
         'environment_wait_ms', 'menu_hold_ms', 'reads'))] for key in keys}


def verify(t, out):
    state = load(t/'verified.json')
    before = load(t/'before.json')
    healthy(load(t/'health-final.json'), len(TAGS), state['checked'])
    check(state['lease_released'] and not state['running'] and state['test_files_absent'] > 0
          and state['control'] == before['control'] and state['rootbuilder'], 'restore incomplete')
    check(load(t/'metadata/meta-after.json') == load(t/'metadata/meta.json'), 'metadata drift')
    check(sha(ROOT/'.local/earlyViews128b/lib/usvfs_x64.dll').lower() == PIN ==
          before['B']['usvfs_x64.dll']['sha'].lower(), 'module changed')
    ref = load(ROOT/'verification/earlyViews/comparison.json')['runs'][3]
    files = load(ROOT/'verification/catalogOnly/comparison.json')['package']['files']
    check(sha(IMAGE) == SHA and all((SHA if k == 'PGLite.dll' else files[k]) == v
                                  for k, v in before['plugins'].items()), 'other client changed')
    direct.validate_choice(load(t/'resources-exit.json'), 'exit', direct.tested(t))
    for name, value in direct.tested(t).items():
        check(sha(t/'held'/('exit-' + name)) == value, 'resource restore')
    for name in (*FLAGS, FLAG):
        check(load(t/(name+'.absent.json'))['absent'], 'marker originally present')
    for plan, flags in [(EARLY, FLAGS), (tuple(map(int, MODES)), (FLAG,))]:
        for i, mode in enumerate(plan):
            if mode and (i+1 == len(plan) or plan[i+1] != mode):
                check(sha(t/'held'/(f'B{i+2}-'+flags[mode-1])) == sha(t/'mode-fast'), 'marker backup')
    for tag, marker in [('B9', 'ActiveStartup.fast'), ('B3', 'SkyrimStartupGroups.audit'),
                        ('B3', 'SkyrimStartupOrdered.audit')]:
        check(sha(t/'held'/(tag+'-'+marker)) == sha(t/'mode-fast'), 'feature switch')
    rows = [run(t/tag) for tag in TAGS]
    for r in rows:
        check(r['common'] == rows[0]['common'] and r['loaded'] == rows[0]['loaded'], 'order or outputs')
        for name in ('parts', 'files', 'cells', 'snapshot'):
            check(r['checks'][name] == rows[0]['checks'][name], 'inventory changed')
        for part, key in [('catalog', 'summary'), ('early', 'meta')]:
            totals, expected = r[part][key], ref[part][key]
            for k in ('lists', 'prepared', 'names', 'missing', 'skipped'):
                check(totals[k] == expected[k], 'directory coverage')
            # Only the raw candidate list includes these marker files. B1 lacks
            # ActiveStartup.fast. B2 still has the two Group and Ordered audits.
            delta = int(r['archive']['enabled']) + {'B1': -1, 'B2': 2}.get(r['label'], 0)
            check(totals['records'] == expected['records'] + delta, 'marker count')
    interaction = verify_save(t/'B8', load(t/'B8/session.json')['game_pid'])
    interaction['load_seconds'] = rows[-1]['seconds']['save_pre_to_post']
    check(interaction['load_seconds'] > 0, 'save load')
    stats = effect(rows[2:])
    store(out/'comparison.json', dict(pin=PIN, client=SHA, runs=rows, effect=stats, interaction=interaction,
          restored=state['checked'], controls=state['controls_verified'], absent=state['test_files_absent']))
    print(stats['ready'], stats['map_ms'])


if __name__ == '__main__':
    p = argparse.ArgumentParser()
    p.add_argument('path', type=Path)
    p.add_argument('--out', type=Path)
    args = p.parse_args()
    if args.out:
        verify(args.path, args.out)
    else:
        data = run(args.path)
        print(data['archive'])
        print(data['intervals'])
