"""Check Phase 3 trials against the installed Beta 1 defaults and aligned game markers."""
import argparse
from datetime import datetime
import json
from pathlib import Path
import re

from startup.oar.compare import compare, counters, log, require, validate_trial
from startup.oar.compare_beta import attributes
from startup.sources.compare import load_accel, module
from startup.suite.compare_trials import distribution, load


def phases(folder, row):
    game = datetime.fromisoformat(load(folder / 'session.json')['game']).replace(tzinfo=None)
    markers = re.findall(r'^\[(.*?)\] \[info\] Phase: k(Input|Data)Loaded\b',
                         log(folder, 'FasterCellLookup'), re.M)
    require([name for _, name in markers] == ['Input', 'Data'], 'Missing or repeated game markers')
    start, end = (datetime.fromisoformat(ts) for ts, _ in markers)
    result = dict(mo_to_game=row['mo_game'], game_to_input=(start-game).total_seconds(),
                  input_to_data=(end-start).total_seconds(),
                  data_to_ready=row['menu']-row['mo_game']-(end-game).total_seconds())
    require(min(result.values()) > 0, 'Inconsistent game markers')
    return {k: round(v, 6) for k, v in result.items()}


def pixels(text, mode, *, menu_only=False):
    if mode == 'control':
        require('PIXIMAGE1' not in text and 'PIXLINE1' not in text, 'Unexpected Wheeler module')
        return None
    audit = mode == 'audit'
    require(text.count('PIXEND1 false 0') == 1 and
            (audit or (menu_only and 'PIXSAVE1 ' not in text) or 'PIXSAVE1 false ' in text), 'Pixel adapter still active or worker overlap')
    result = {}
    for tag in ('PIXIMAGE1', 'PIXLINE1'):
        values, = re.findall(r'\] ' + tag + r' ([0-9 ]+)$', text, re.M)
        n, count, checked, fast, failed, mismatch, skip, ns = map(int, values.split())
        require(n == checked + fast + skip and checked > 0 and not failed and not mismatch
                and count > 0 and ns > 0 and (fast == 0) == audit, 'Pixel comparison failed')
        result[tag] = dict(calls=n, pixels=count, checked=checked, fast=fast, skipped=skip, ns=ns)
    return result


def discovery(lines, mode):
    events = [line for line in lines if line.startswith('OAR_DISCOVERY ')]
    if mode == 'control':
        require(not events, 'Unexpected discovery in control')
        return None
    require(len(events) == 1 and ' matches=true ' in events[0], 'Missing or reordered animation roots')
    m, = counters(events, 'OAR_DISCOVERY')
    require(m['dirs'] > m['expected'] == m['observed'] > 0 and min(m['walk_us'], m['validate_us']) > 0
            and (m['skipped'] == 0) == (mode == 'audit'), 'Incorrect discovery coverage')
    return m


def collect(control, fast, audit):
    require(control and fast, 'Missing comparison')
    folders = control + fast + [audit]
    runs = compare(control + fast, [audit])
    ref = next(iter(runs.values()))
    trial = runs[fast[0].parent.name + '/' + fast[0].name]
    manifest = load(Path(__file__).resolve().parents[2] / 'verification/suiteBeta1/package.json')
    for ext in ('dll', 'ini'):
        entry, = (e for e in manifest['entries'] if e['path'].endswith('/ActiveStartupSuite.' + ext))
        require(ref[ext + '_sha256'] == entry['sha256'], 'Control is not the verified Beta 1 package')
    prior = distribution(log(control[0], 'po3_KeywordItemDistributor'))
    beta = Path(__file__).with_name('Beta1.ini').read_bytes()
    extra = b'DiscoverRoots=1\r\n\r\n[WheelerPixels]\r\nEnabled=1\r\nAudit=0\r\n\r\n[SourceLists]\r\nEnabled=1\r\nAudit=0\r\n'
    outcomes = {}
    for folder, row in zip(folders, runs.values(), strict=True):
        mode = row['mode'] = 'control' if folder in control else 'audit' if folder == audit else 'fast'
        text = log(folder, 'ActiveStartupSuite')
        expected = beta if mode == 'control' else beta + extra
        if mode == 'audit':
            expected = beta.replace(b'AuditFileAttributes=0', b'AuditFileAttributes=1') + extra.replace(b'Audit=0', b'Audit=1')
        require((folder.parent / 'staging/ActiveStartupSuite.ini').read_bytes() == expected, 'Settings drift')
        require(row['dll_sha256'] == (ref if mode == 'control' else trial)['dll_sha256']
                and not row['warnings'] and row['form_cache'], 'Suite warning or changed build')
        row['phases'] = phases(folder, row)
        row['pixels'] = pixels(text, mode)
        lines = row['oar_modules']
        row['discovery'] = discovery(lines, mode)
        row['attributes'] = attributes(lines, 'audit' if mode == 'audit' else 'fast')
        row['accel'] = load_accel(log(folder, 'LoadAccel'), mode == 'audit')
        stage = row['accel']['kDataLoaded']
        row['source'] = module(text, mode, stage)
        for key in ('total', 'rows', 'calls', 'own', 'found', 'appended', 'refs', 'walks_skipped'):
            require(stage[key] == ref['accel']['kDataLoaded'][key], 'Changed load counts: ' + key)
        if mode != 'control':
            for key in ('calls', 'hits', 'digest'):
                require(row['source'][key] == trial['source'][key], 'Source list changed')
            for key in ('expected', 'dirs'):
                require(row['discovery'][key] == trial['discovery'][key], 'Discovery changed')
            for tag, summary in row['pixels'].items():
                for key in ('calls', 'pixels', 'skipped'):
                    require(summary[key] == trial['pixels'][tag][key], 'Wheeler input changed')
        validate_trial(row, False)
        require(row['oar_default_duplicates'] == ref['oar_default_duplicates'], 'OAR duplicates changed')
        for tag, keys in [('OAR_INPUT', ('base', 'requests', 'members', 'verified')),
                          ('OAR_RESULT', ('names', 'lists', 'rows'))]:
            records = counters(lines, tag)
            require(records, 'Missing ' + tag)
            for a, b in zip(counters(ref['oar_modules'], tag), records, strict=True):
                require(all(a[k] == b[k] for k in keys), 'OAR project content changed')
        for idx, (inputs, result) in enumerate(zip(counters(lines, 'OAR_INPUT'),
                                                   counters(lines, 'OAR_RESULT'), strict=True)):
            signature = (idx, inputs['sequence'])
            require(outcomes.setdefault(signature, result) == result, 'OAR changed on identical input order')
        for key in ('warnings', 'errors'):
            require(row['oar_digests'][key] == ref['oar_digests'][key], 'OAR diagnostics changed')
        current = distribution(log(folder, 'po3_KeywordItemDistributor'))
        changes = list((prior - current).elements()) + list((current - prior).elements())
        row['kid_changes'] = changes
        # This comparison is for the measured profile. Preserve both rows and reject
        # any change outside the HighHeel variation already seen on stock runs.
        require(len(changes) in (0, 2) and prior.total() == current.total() and
                len({name for name, _, _ in changes}) <= 1 and
                all(name.startswith('HighHeel [') and value in (499, 503) and total == 24607
                    for name, value, total in changes), 'Unexpected KID distribution change')
        if mode != 'audit':
            require(row['world_diff'] == [] and row['oar_diffs'] == {}, 'World or OAR logs changed')
            for key in ('rows', 'appended', 'refs', 'walks_skipped'):
                require(row['accel']['kPostLoadGame'][key] == ref['accel']['kPostLoadGame'][key],
                        'First load counts changed: ' + key)
    return runs


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--control', type=Path, nargs='+', required=True)
    parser.add_argument('--fast', type=Path, nargs='+', required=True)
    parser.add_argument('--audit', type=Path, required=True)
    args = parser.parse_args()
    print(json.dumps(collect(args.control, args.fast, args.audit), indent=2))
