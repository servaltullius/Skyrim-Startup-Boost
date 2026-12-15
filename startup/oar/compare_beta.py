"""Validate Beta 1 attribute reuse against the same DLL with reuse off."""
import argparse
import json
from pathlib import Path

from startup.oar.compare import compare, counters, log, require, validate_trial


def attributes(lines, mode):
    events = [line for line in lines if line.startswith('OAR_SCAN ')]
    if mode == 'control':
        require(not events, 'Disabled option still attached')
        return None
    audit = mode == 'audit'
    require(mode in ('audit', 'fast') and len(events) == 1 and events[0].startswith(
        f'OAR_SCAN audit={str(audit).lower()} restored=true failed=false '), 'Incomplete OAR scan')
    m, = counters(events, 'OAR_SCAN')
    require(0 < m['checks'] <= m['matched'] <= m['queries'] and m['different'] == 0
            and m['checks'] + m['served'] == m['matched'] and (m['served'] == 0) == audit
            and m['opens'] > 0 and m['advances'] > 0 and min(m['status_us'], m['enum_us']) > 0,
            'Incorrect file query coverage')
    return m


def collect(control, fast, audit):
    require(control and fast, 'Missing comparison')
    runs = compare(control + fast, [audit])
    ref = next(iter(runs.values()))
    ini = (fast[0].parent / 'staging/ActiveStartupSuite.ini').read_bytes()
    require(ini.endswith(b'ReuseFileAttributes=1\r\nAuditFileAttributes=0\r\n'), 'Missing beta defaults')
    for folder, row in zip(control + fast + [audit], runs.values(), strict=True):
        mode = row['mode'] = 'control' if folder in control else 'audit' if folder == audit else 'fast'
        expected = ini
        if mode == 'control':
            expected = ini.replace(b'ReuseFileAttributes=1', b'ReuseFileAttributes=0')
        if mode == 'audit':
            expected = ini.replace(b'AuditFileAttributes=0', b'AuditFileAttributes=1')
        require((folder.parent / 'staging/ActiveStartupSuite.ini').read_bytes() == expected,
                'Other settings changed')
        require(row['dll_sha256'] == ref['dll_sha256'] and row['form_cache'] and not row['warnings'],
                'Different build or suite warning')
        validate_trial(row, False)
        row['attributes'] = attributes(row['oar_modules'], mode)
        require(row['oar_default_duplicates'] == ref['oar_default_duplicates'], 'Duplicate count changed')
        inputs = counters(row['oar_modules'], 'OAR_INPUT')
        require(inputs, 'Missing OAR input')
        for a, b in zip(counters(ref['oar_modules'], 'OAR_INPUT'), inputs, strict=True):
            require(all(a[k] == b[k] for k in ('base', 'requests', 'members', 'verified')),
                    'Animation inputs changed')
        for key in ('warnings', 'errors'):
            require(row['oar_digests'][key] == ref['oar_digests'][key], 'OAR diagnostics changed')
        if mode != 'audit':
            require(row['world_diff'] == [] and row['oar_diffs'] == {}, 'World or OAR logs changed')
    return runs


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--control', type=Path, nargs='+', required=True)
    parser.add_argument('--fast', type=Path, nargs='+', required=True)
    parser.add_argument('--audit', type=Path, required=True)
    args = parser.parse_args()
    print(json.dumps(collect(args.control, args.fast, args.audit), indent=2))
