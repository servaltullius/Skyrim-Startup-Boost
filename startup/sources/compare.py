"""Compare the isolated source-list trial and OAR-only control."""
import argparse
import json
from pathlib import Path
import re

from startup.oar.compare import compare, counters, log, require, validate_trial


def load_accel(text, menu_only):
    parts = re.split(r'\] SUMMARY at (kDataLoaded|kPostLoadGame): ', text)
    require(parts[1::2] == (['kDataLoaded'] if menu_only else ['kDataLoaded', 'kPostLoadGame']),
            'Missing or duplicate LoadAccel summary')
    result = {}
    for stage, section in zip(parts[1::2], parts[2::2], strict=True):
        lists, refs = section.split('LARGE REFS SUMMARY at ' + stage + ': ')
        header = re.match(r'stage 3, calls (\d+), MISMATCHES 0, time spent ([\d.]+) s', lists)
        large = re.match(r'stage 3, calls (\d+), engine walks skipped (\d+), MISMATCHES 0, '
                         r'time spent ([\d.]+) s \(engine ([\d.]+) s, set ([\d.]+) s, checking walks ([\d.]+) s\)', refs)
        changes = re.search(r'ID 18215 appends (\d+) ', refs)
        order = re.search(r'digest of every removal and append the engine asked for, in order: ([0-9A-F]+)', refs)
        audit = re.search(r'audit of the whole table: (\d+) entries, (\d+) answered by the index with themselves, '
                          r'duplicates 0, wrong-first 0, missing 0, stale 0, nulls 0: CLEAN', lists)
        require(header and large and changes and order and audit and audit[1] == audit[2] and 'audit of every list: CLEAN' in refs,
                'LoadAccel validation failed')
        site, = re.findall(r'site 4 \(ID 14623 \+ 144, calls 14569\): calls (\d+), own list (\d+), '
                           r'found (\d+), appended (\d+), engine ([\d.]+) s, wrapper ([\d.]+) s', lists)
        calls, own, found, added = map(int, site[:4])
        require(calls == own + found + added and added > 0, 'Incorrect site totals')
        if stage == 'kDataLoaded':
            require('calls from other threads 0 ' in lists and 'calls that overlapped another call 0' in lists,
                    'Concurrent modification possible')
        result[stage] = dict(total=int(header[1]), seconds=float(header[2]), rows=int(audit[1]),
                             calls=calls, own=own, found=found, appended=added,
                             engine=float(site[4]), wrapper=float(site[5]), refs=int(large[1]), walks_skipped=int(large[2]),
                             ref_engine=float(large[4]), ref_checks=float(large[6]), ref_appends=int(changes[1]),
                             ref_digest=order[1])
    return result


def module(text, mode, stage):
    lines = re.findall(r'\] (SOURCE_[^\n]+)', text)
    if mode == 'control':
        require(not lines, 'Source module present in control')
        return None
    audit = mode == 'audit'
    require(mode in ('fast', 'audit') and len(lines) == 2 and
            lines[0].startswith(f'SOURCE_START installed=true audit={str(audit).lower()} ') and
            lines[1].startswith('SOURCE_DONE disable=0 ') and
            text.index('Schedule0') < text.index(lines[0]) < text.index(lines[1]) < text.index('SUITE_DATA1'),
            'Incorrect mode, interval or teardown')
    m, = counters(lines, 'SOURCE_DONE')
    require(m['different'] == 0 and m['digest'] > 0 and m['rows'] == stage['rows']
            and m['calls'] == m['added'] + m['hits'] + m['skipped']
            and m['added'] + m['skipped'] == stage['appended']
            and m['candidates'] == m['checked'] + m['skipped']
            and 0 < m['checked'] <= m['added'] and m['growth'] <= m['checked']
            and m['hits'] > 0 and min(m['hit_us'], m['add_us']) > 0, 'Incorrect source-list counts')
    require((m['skipped'] == 0) == audit and (m['fast_us'] == 0) == audit, 'Incorrect audit coverage')
    return m


def collect(control, fast, audit, preliminary=None):
    require(control and fast, 'Missing trial group')
    audits = [audit] + ([preliminary] if preliminary else [])
    runs = compare(control + fast, audits)
    ref = next(iter(runs.values()))
    candidate = list(runs.values())[len(control)]
    original = (control[0].parent / 'staging/ActiveStartupSuite.ini').read_bytes()
    ini = (fast[0].parent / 'staging/ActiveStartupSuite.ini').read_bytes()
    require(ini.startswith(original) and ini[len(original):].decode().split()
            == ['[SourceLists]', 'Enabled=1', 'Audit=0'], 'Unrelated settings changed')
    for check in audits:
        require((check.parent / 'staging/ActiveStartupSuite.ini').read_bytes() ==
                original + ini[len(original):].replace(b'Audit=0', b'Audit=1'), 'Audit settings changed')
    for folder, row in zip(control + fast + audits, runs.values(), strict=True):
        mode = 'control' if folder in control else 'audit' if folder in audits else 'fast'
        row['mode'] = 'preliminary' if folder == preliminary else mode
        row['accel'] = load_accel(log(folder, 'LoadAccel'), mode == 'audit')
        stage = row['accel']['kDataLoaded']
        row['source'] = module(log(folder, 'ActiveStartupSuite'), mode, stage)
        for key in ('total', 'rows', 'calls', 'own', 'found', 'appended', 'refs', 'walks_skipped'):
            require(stage[key] == ref['accel']['kDataLoaded'][key], 'Data load counts changed: ' + key)
        expected = ref if mode == 'control' else candidate
        require((folder == preliminary or row['dll_sha256'] == expected['dll_sha256']) and not row['warnings']
                and row['form_cache'], 'Build or suite status changed')
        if mode != 'control':
            for key in ('calls', 'hits', 'digest'):
                require(row['source'][key] == candidate['source'][key], 'Source lists changed: ' + key)
        validate_trial(row, False)
        require(row['oar_default_duplicates'] == ref['oar_default_duplicates'], 'OAR duplicates changed')
        inputs = counters(row['oar_modules'], 'OAR_INPUT')
        require(inputs, 'Missing OAR project input')
        for a, b in zip(counters(ref['oar_modules'], 'OAR_INPUT'), inputs, strict=True):
            require(all(a[k] == b[k] for k in ('base', 'requests', 'members', 'verified')),
                    'OAR project content changed')
        if mode != 'audit':
            require(row['ini_sha256'] == expected['ini_sha256'] and row['world_diff'] == []
                    and row['oar_diffs'] == {}, 'Trial settings, world or OAR logs changed')
            after = row['accel']['kPostLoadGame']
            for key in ('rows', 'appended', 'refs', 'walks_skipped'):
                require(after[key] == ref['accel']['kPostLoadGame'][key], 'First load counts changed: ' + key)

    return runs


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--control', type=Path, nargs='+', required=True)
    parser.add_argument('--fast', type=Path, nargs='+', required=True)
    parser.add_argument('--audit', type=Path, required=True)
    parser.add_argument('--preliminary', type=Path)
    args = parser.parse_args()
    print(json.dumps(collect(args.control, args.fast, args.audit, args.preliminary), indent=2))
