"""Compare traced and control launches. Run python startup/trace/report.py <folders...>."""
import argparse
import csv
import hashlib
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import re
from statistics import median
import sys

from metrics import MS, analyze_trace, require
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT/'startup'))
import early
from profile_start import analyze, read

KEYS = dict(stage=('role','stage'), method=('role','method'), type=('role','stage','type'),
            file=('role','source'), detail=('role','stage','source','type','method'))


def nanos(t):
    delta = t - datetime(1970, 1, 1, tzinfo=timezone.utc)
    return (delta.days*86400 + delta.seconds)*1_000_000_000 + delta.microseconds*1000


def run(folder):
    record = analyze(folder)
    meta = record['session']
    require(meta['label'] == folder.name and record['devbench']['menu']['main'], 'Unverified launch')
    events, threads = early.get_events(folder, record)
    samples = early.samples(folder.parent/'process.csv', meta)
    start, end = events['shader_marker'], events['cache']
    segment = early.segment(samples, threads, start, end)
    skse = read(folder/'skse64.log')
    pattern = re.compile(r'^plugin SkyrimLoadTrace\.dll .*loaded correctly.*$', re.M | re.I)
    active = meta['trace'] != 'absent'
    log = folder/'SkyrimLoadTrace.log'
    require(active == bool(pattern.search(skse)) == log.is_file(), 'Mismatched SKSE trial')
    require(not early.check_crc(folder, record)['loaded'], 'CRC changed')
    inventory = early.plugin_inventory(pattern.sub('', skse))
    config = {key:meta[key] for key in ('profile','mo2','usvfs_hash','kid','modlist','plugins_idle','plugins')}
    config['skse'] = inventory
    report = dict(label=folder.name, config=config, trace=meta['trace'], seconds=record['seconds'],
                  devbench=record['devbench'], cpu=record['system_cpu'], window=segment,
                  begin=start.isoformat(), end=end.isoformat(), kid=record['kid_totals_sha256'])
    if active:
        result, groups = analyze_trace(log, nanos(start), nanos(end), int(threads['main']),
                                       int(threads['cache_writer']))
        # Samples include the whole game. A quiet interval for traced calls
        # may still be busy elsewhere. Omit subsecond gaps at 4 Hz.
        result['gaps'] = [
            dict(from_ms=a, to_ms=b, activity=early.segment(
                samples, threads, start + timedelta(milliseconds=a),
                start + timedelta(milliseconds=b)))
            for a,b in result['gap_bounds_ms'] if b-a >= 1000
        ]
        report['trace_data'] = result
        return report, groups
    return report, {}


def compare(reports):
    require(reports and len({r['label'] for r in reports}) == len(reports) ==
            len({r['begin'] for r in reports}), 'Duplicate trial')
    require(all(r['config'] == reports[0]['config'] for r in reports), 'Profile or SKSE set changed')
    require(len({r['trace'] for r in reports} - {'absent'}) <= 1, 'Mixed trace binaries')
    summary = {}
    for name, enabled in [('control', False), ('traced', True)]:
        runs = [r for r in reports if (r['trace'] != 'absent') == enabled]
        if not runs:
            continue
        def med(f):
            return round(median(f(r) for r in runs), 5)
        values = dict(count=len(runs), window_s=med(lambda r:r['window']['wall_s']),
                      mo_to_menu_s=med(lambda r:r['seconds']['mo_to_menu']))
        if enabled:
            roles = set.intersection(*(set(r['trace_data']['measured']) for r in runs))
            for role in sorted(roles):
                values[role + '_s'] = med(lambda r:r['trace_data']['measured'][role]['ms']/1000)
            if len({r['trace_data']['focus'] for r in runs}) == 1:
                focus = runs[0]['trace_data']['focus']
                values[focus+'_unattributed_s'] = med(lambda r:r['window']['wall_s'] -
                                                      r['trace_data']['measured'][focus]['ms']/1000)
        summary[name] = values
    return summary


def save_tables(out, data):
    # A missing key means no measured call in that run, not a zero-cost call.
    for category, fields in KEYS.items():
        keys = set().union(*(g.get(category, {}) for g in data.values()))
        def values(key):
            return [g.get(category, {}).get(key) for g in data.values()]
        def score(key):
            return median(v.total for v in values(key) if v)
        with (out/(category+'.csv')).open('w', newline='', encoding='utf-8-sig') as stream:
            writer = csv.writer(stream)
            writer.writerow([*fields, 'observed_runs', 'median_observed_ms',
                             *(f'{label}_{k}' for label in data for k in ('calls','ms','peak_ms'))])
            for key in sorted(keys, key=lambda k:(-score(k), k)):
                cells = values(key)
                writer.writerow([*(safe_cell(x) for x in key), sum(bool(x) for x in cells),
                                 round(score(key)/MS, 4),
                                 *(x for v in cells for x in
                                   (v.view().values() if v else ('','','')))])


def safe_cell(value):
    return "'" + value if value.lstrip().startswith(('=', '+', '-', '@')) else value


def coverage(data, checked, implicit, out):
    """Match by filename only. An absent callback gives no duration estimate."""
    names = [s[1:] for s in read(checked).splitlines() if s.startswith('*')]
    masters = [s for s in read(implicit).splitlines() if s]
    active = {s.casefold():s for s in masters + names}
    require(len(active) == len(masters)+len(names), 'Ambiguous active names')
    seen = {label: {source.casefold() for _,source in groups.get('file', {}) if source}
            for label,groups in data.items()}
    require(seen and all(items <= active.keys() for items in seen.values()),
            'Trace sources outside the intended profile')
    missing = set(active) - set.intersection(*seen.values())
    with (out/'unobserved.csv').open('w', newline='', encoding='utf-8-sig') as stream:
        w = csv.writer(stream)
        w.writerow(['source', *(name+'_observed' for name in seen)])
        for key in sorted(missing):
            w.writerow([safe_cell(active[key]), *(int(key in items) for items in seen.values())])
    return dict(implicit=len(masters), checked=len(names), active=len(active),
                observed={k:len(v) for k,v in seen.items()}, observed_in_all=len(active)-len(missing))


def world_table(report, catalog, out):
    """Join a separate world-detail run against a complete same-profile snapshot."""
    source = json.loads(read(catalog))
    require(not source['capped'] and not source['truncated'] and source['source'] == 'winner',
            'Incomplete houseCARL snapshot')
    index = {r['runtime_formid'].upper():r for r in source['matches'] if r['type']=='Worldspace'}
    entries = report['trace_data']['worlds']
    require(len(index) == source['total'] == len(entries) and
            {e['form_id'] for e in entries} == set(index), 'World ID set changed')
    with (out/'worlds.csv').open('w', encoding='utf-8-sig', newline='') as stream:
        writer = csv.writer(stream)
        writer.writerow(['runtime_hex','editor_id','form_key','winning_record','override_depth',
                         'start_ms','init_ms'])
        for e in entries:
            r = index[e['form_id']]
            writer.writerow(['0x'+e['form_id'], safe_cell(r.get('editorid') or ''),
                             safe_cell(r['formid']), safe_cell(r['winner']), r['override_depth'],
                             e['start_ms'], e['ms']])
    return dict(epoch=source['epoch'], matched=len(index))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('folder', nargs='+', type=Path)
    parser.add_argument('--out', type=Path, default=ROOT/'verification'/'trace')
    parser.add_argument('--plugins', type=Path, help='Pre-launch plugins.txt')
    parser.add_argument('--implicit', type=Path, help='One implicit plugin per line from houseCARL')
    parser.add_argument('--worlds', type=Path, help='Complete houseCARL WRLD summary JSON')
    args = parser.parse_args()
    reports, data = [], {}
    for folder in args.folder:
        report, groups = run(folder)
        reports.append(report)
        if groups:
            data[folder.name] = groups
    summary = compare(reports)
    args.out.mkdir(exist_ok=True, parents=True)
    if data:
        save_tables(args.out, data)
    if args.plugins or args.implicit:
        require(args.plugins and args.implicit, 'Need both profile lists')
        digest = hashlib.sha256(args.plugins.read_bytes()).hexdigest().upper()
        require(digest == reports[0]['config']['plugins_idle'], 'Wrong plugin list')
        summary['coverage'] = coverage(data, args.plugins, args.implicit, args.out)
    if args.worlds:
        require(len(reports)==1 and 'worlds' in reports[0].get('trace_data',{}),
                'Use one world detail run')
        summary['world_catalog'] = world_table(reports[0], args.worlds, args.out)
    (args.out/'comparison.json').write_text(json.dumps(dict(summary=summary, runs=reports),
                  ensure_ascii=False, indent=2)+'\n', encoding='utf-8')
    print(json.dumps(summary, indent=2))


if __name__ == '__main__':
    main()
