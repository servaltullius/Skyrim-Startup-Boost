"""Validate per-stage plugin I/O counts and optional read-only mapping checks."""
import argparse
import json
from pathlib import Path
import re

from startup.oar.compare import compare, counters, log, require, validate_trial


def io_stats(text, mode):
    lines = re.findall(r'\] (FILES_[^\n]+)', text)
    if mode == 'control':
        require(not lines, 'Probe present in control')
        return None
    audit = mode == 'audit'
    mapped = mode == 'mapped'
    extended = len(lines) == 5
    expected = f'FILES_START audit={str(audit).lower()}'
    if extended:
        expected += f' mapped={str(mapped).lower()}'
    require(mode in ('native', 'audit', 'mapped') and len(lines) in (4, 5)
            and lines[0] == expected and (not mapped or extended)
            and lines[3].startswith('FILES_DONE restored=true '), 'Incomplete file probe')
    require(text.index(lines[0]) < text.index('Schedule0') < text.index(lines[3])
            < text.index('SUITE_DATA1'), 'Probe outside expected startup window')
    phases = counters(lines, 'FILES_IO')
    end, = counters(lines, 'FILES_DONE')
    result = dict(phases=phases, end=end)
    if extended:
        result['delivery'], = counters(lines, 'FILES_READ')
    validate(result, audit, mapped)
    return result


def validate(result, audit, mapped=False):
    phases, end = result['phases'], result['end']
    require([s['phase'] for s in phases] == [0, 1], 'Missing stage')
    total = {k: sum(s[k] for s in phases) for k in phases[0]}
    require(total['reused'] == end['different'] == end['dropped'] == end['faults'] == 0,
            'Stream reuse, map error or data mismatch')
    opened = total['opens'] - total['failed'] - total['text']
    require(opened == total['closed'] + end['remaining'] and opened > 0, 'Stream count mismatch')
    require(min(total[k] for k in ('reads', 'bytes', 'seeks', 'read_us', 'open_us', 'seek_us')) > 0,
            'No timed I/O')
    require(total['small'] <= total['reads'] and total['short_reads'] <= total['reads']
            and total['wide_seek'] <= total['seeks'], 'Counter inconsistency')
    delivery = result.get('delivery', {})
    delayed = mapped and 'warmup' in delivery
    if mapped:
        require(not audit and 0 < delivery['served'] < total['reads']
                and 0 < delivery['bytes'] <= total['bytes'] and delivery['advance_us'] > 0
                and delivery['retired'] == 0, 'No mapped reads or unexpected pushback')
    else:
        require(not any(delivery.get(k, 0) for k in ('served', 'bytes', 'advance_us', 'retired')),
                'Unexpected mapped delivery')
        if 'warmup' in delivery:
            fraction = 0 if audit else 1
            for k in ('reads', 'bytes', 'seeks'):
                require(delivery['native_' + k] == fraction * total[k], 'Wrong native coverage')
    if audit or mapped:
        coverage = 0 < end['mapped'] <= opened if delayed else end['mapped'] == opened
        require(coverage and end['mapped'] == end['released'] and end['mapped_bytes'] > 0,
                'Incomplete mapping or cleanup')
        if delayed:
            require(delivery['native_reads'] >= delivery['warmup'] * end['mapped']
                    and delivery['warmup'] > 0 and end['reads_checked'] >= end['mapped'],
                    'Missing warmup or first-read verification')
        require(end['reads_checked'] + delivery.get('served', 0) + delivery.get('native_reads', 0)
                == total['reads'] and end['checked_bytes'] + delivery.get('bytes', 0)
                + delivery.get('native_bytes', 0) == total['bytes']
                and end['position_checks'] + delivery.get('native_seeks', 0)
                == end['reads_checked'] + total['seeks'], 'Incomplete replay')
    else:
        require(not any(end[k] for k in ('mapped', 'mapped_bytes', 'released', 'reads_checked',
                                        'checked_bytes', 'position_checks', 'copy_us', 'map_us', 'unmap_us')),
                'Unexpected mapping in timing-only run')
    return total


def collect(control, native, audit, menu, mapped=()):
    folders = control + native + audit + list(mapped)
    require(all(p in folders for p in menu), 'Unknown menu-only trial')
    ordered = [p for p in folders if p not in menu] + menu
    require(ordered[0] in control and ordered[0] not in menu, 'Missing control with save load')
    runs = compare(ordered[:len(ordered)-len(menu)], menu)
    ref = next(iter(runs.values()))
    builds, settings = {}, {}
    reference_ini = (control[0].parent / 'staging/ActiveStartupSuite.ini').read_bytes()
    for folder, row in zip(ordered, runs.values(), strict=True):
        mode = ('control' if folder in control else 'native' if folder in native else
                'mapped' if folder in mapped else 'audit')
        row['mode'] = mode
        row['io'] = io_stats(log(folder, 'ActiveStartupSuite'), mode)
        ini = (folder.parent / 'staging/ActiveStartupSuite.ini').read_bytes()
        if mode != 'control':
            expected = ['[PluginFiles]', 'Enabled=1', f'Audit={int(mode == "audit")}']
            if mode == 'mapped':
                expected.append('MappedReads=1')
            require(ini.startswith(reference_ini) and ini[len(reference_ini):].decode().split() == expected,
                    'INI drift')
        require(builds.setdefault(mode == 'control', row['dll_sha256']) == row['dll_sha256']
                and settings.setdefault(mode, row['ini_sha256']) == row['ini_sha256'], 'Payload changed')
        validate_trial(row, False)
        require(not row['warnings'] and row['form_cache'] and row['oar_default_duplicates']
                == ref['oar_default_duplicates'], 'Unexpected module state')
        inputs = counters(row['oar_modules'], 'OAR_INPUT')
        require(len(inputs) == 2, 'Missing OAR project input')
        for a, b in zip(counters(ref['oar_modules'], 'OAR_INPUT'), inputs, strict=True):
            require(all(a[k] == b[k] for k in ('base', 'requests', 'members', 'verified')),
                    'OAR project content changed')
        if folder not in menu:
            require(row['world_diff'] == [] and row['oar_diffs'] == {}, 'World or OAR logs changed')
    same_work(runs)
    return runs


def measured_read_us(row):
    """Count setup exactly once. Deferred setup is already timed inside read()."""
    io = row['io']
    elapsed = sum(p['read_us'] for p in io['phases'])
    if row['mode'] != 'mapped':
        return elapsed
    eager = 'warmup' not in io['delivery']
    return elapsed + io['end']['unmap_us'] + (io['end']['map_us'] if eager else 0)


def same_work(runs):
    reference = None
    for row in runs.values():
        if not row['io']:
            continue
        totals = validate(row['io'], row['mode'] == 'audit', row['mode'] == 'mapped')
        counts = {k: v for k, v in totals.items() if not k.endswith('_us')}
        if reference is None:
            reference = counts
        require(counts == reference, 'Plugin I/O counts changed between trials')
    return reference


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('control', 'native', 'audit', 'menu', 'mapped'):
        parser.add_argument('--' + name, type=Path, nargs='+', required=name == 'control', default=[])
    print(json.dumps(collect(**vars(parser.parse_args())), indent=2))
