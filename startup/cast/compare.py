"""Check isolated dynamic cast trials against the OAR-only control."""
import argparse
import json
from pathlib import Path
import re

from startup.oar.compare import compare, counters, log, require, validate_trial


def measurements(text, mode):
    lines = re.findall(r'\] (CAST_[^\n]+)', text)
    if mode == 'control':
        require(not lines, 'Cast module present in control')
        return None
    audit = mode == 'audit'
    require(mode in ('fast', 'audit') and len(lines) == 2
            and lines[0] == f'CAST_START audit={str(audit).lower()}'
            and lines[1].startswith('CAST_DONE restored=true '), 'Incorrect mode or incomplete teardown')
    require(text.index('Schedule0') < text.index(lines[0]) < text.index(lines[1])
            < text.index('SUITE_DATA1'), 'Unexpected cast interval')
    metrics, = counters(lines, 'CAST_DONE')
    verify(metrics, audit)
    return metrics


def verify(m, audit):
    require(m['different'] == m['overflow'] == 0 and 0 <= m['negative'] <= m['hits']
            and m['threads'] > 0 and m['misses'] > 0 and m['bypass'] >= 0, 'Cast validation failed')
    require(m['native_us'] >= m['peak_us'] > 0 and 0 < m['checks'] <= m['hits'], 'No timed checks')
    require((m['checks'] == m['hits']) == audit, 'Incorrect audit coverage')
    reasons = ('special', 'caller', 'type', 'external', 'layout')
    if any(k in m for k in reasons):
        require(all(k in m for k in reasons) and sum(m[k] for k in reasons) == m['bypass'],
                'Incomplete bypass counts')


def collect(control, fast, audit, preliminary=None):
    require(control and fast, 'Both trial groups required')
    audits = [audit] + ([preliminary] if preliminary else [])
    runs = compare(control + fast, audits)
    ref = next(iter(runs.values()))
    candidate = list(runs.values())[len(control)]
    original_ini = (control[0].parent / 'staging/ActiveStartupSuite.ini').read_bytes()
    fast_ini = (fast[0].parent / 'staging/ActiveStartupSuite.ini').read_bytes()
    require(fast_ini.startswith(original_ini) and fast_ini[len(original_ini):].decode().split()
            == ['[DynamicCastCache]', 'Enabled=1', 'Audit=0'], 'Unrelated settings changed')
    require((audit.parent / 'staging/ActiveStartupSuite.ini').read_bytes() ==
            original_ini + fast_ini[len(original_ini):].replace(b'Audit=0', b'Audit=1'), 'Audit settings differ')
    for folder, row in zip(control + fast + audits, runs.values(), strict=True):
        mode = 'control' if folder in control else 'audit' if folder in audits else 'fast'
        row['mode'] = 'preliminary' if folder == preliminary else mode
        row['cast'] = measurements(log(folder, 'ActiveStartupSuite'), mode)
        expected = ref if mode == 'control' else candidate
        require((folder == preliminary or row['dll_sha256'] == expected['dll_sha256']) and not row['warnings']
                and row['form_cache'], 'Build or suite status changed')
        validate_trial(row, False)
        require(row['oar_default_duplicates'] == ref['oar_default_duplicates'], 'OAR duplicates changed')
        inputs = counters(row['oar_modules'], 'OAR_INPUT')
        require(len(inputs) == 2, 'Missing OAR project input')
        for a, b in zip(counters(ref['oar_modules'], 'OAR_INPUT'), inputs, strict=True):
            require(all(a[k] == b[k] for k in ('base', 'requests', 'members', 'verified')),
                    'OAR project content changed')
        if folder not in audits:
            require(row['ini_sha256'] == expected['ini_sha256'] and row['world_diff'] == []
                    and row['oar_diffs'] == {}, 'Trial settings, world or OAR logs changed')
    return runs


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--control', type=Path, nargs='+', required=True)
    parser.add_argument('--fast', type=Path, nargs='+', required=True)
    parser.add_argument('--audit', type=Path, required=True)
    parser.add_argument('--preliminary', type=Path)
    args = parser.parse_args()
    print(json.dumps(collect(args.control, args.fast, args.audit, args.preliminary), indent=2))
