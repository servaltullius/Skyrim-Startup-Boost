"""Replay external MO2 counters against the original launcher and game logs."""
from datetime import datetime, timezone
from bisect import bisect_left
import hashlib
from itertools import groupby
import json
from pathlib import Path
import re

from startup.usvfsOptional2p.audit import audit
from startup.usvfsOptional2p.compare import (
    KID, check_content, delivery_bounds, distribution, kid_input_order, kid_precedence,
    largest_windows, launcher_times, load, log, read_run, require, sha)


def split(samples, start, stop):
    """Use only complete observations inside the two UTC log markers."""
    inner = [s for s in samples if start <= s['begin'] <= s['end'] <= stop]
    keys = ('user', 'kernel', 'reads', 'writes', 'other', 'read_bytes')
    require(len(inner) >= 2 and samples[0]['end'] <= start < stop <= samples[-1]['begin'],
            'Incomplete interval')
    for a, b in zip(samples, samples[1:]):
        require(a['begin'] <= a['end'] < b['begin'] <= b['end'] and
                all(a[k] <= b[k] for k in keys), 'Counter or clock regression')

    def delta(a, b):
        return dict(seconds=round((b['begin']-a['begin'])/1e9, 6),
                    **{k: b[k]-a[k] for k in keys})

    blocks = [list(g) for _, g in groupby(inner, key=lambda s: s['reads'])]
    block = max(blocks, key=lambda g: g[-1]['begin']-g[0]['begin'])
    a, b = block[0], block[-1]
    times = [s['begin'] for s in block]
    windows = []
    for x in block:
        j = bisect_left(times, x['begin']+500_000_000)
        if j < len(block):
            d = delta(x, block[j])
            windows.append(dict(d, offset_s=round((x['begin']-start)/1e9, 6),
                                cores=round((d['user']+d['kernel'])/d['seconds'], 3)))
    return dict(seconds=(stop-start)/1e9, samples=len(inner),
                max_gap_ms=round(max(y['begin']-x['begin'] for x, y in zip(inner, inner[1:]))/1e6, 3),
                max_capture_ms=round(max(x['end']-x['begin'] for x in inner)/1e6, 3),
                leading_ms=(inner[0]['begin']-start)/1e6, trailing_ms=(stop-inner[-1]['begin'])/1e6,
                before=delta(inner[0], a), longest_no_read=delta(a, b), after=delta(b, inner[-1]),
                lowest_cpu_half_second=min(windows, key=lambda w:w['cores'], default=None),
                observed=delta(inner[0], inner[-1]))


def analyze(folder, row):
    p = folder/'B1'
    data = load(p/'mo-samples.json')
    require(data['pid']==load(p/'session.json')['mo_pid'], 'Sampler PID mismatch')
    raw = (folder/'held'/hashlib.sha256(b'logs/mo_interface.log').hexdigest()).read_text('utf8')

    def marker(pattern):
        stamp, = re.findall(r'^\[([\d:. -]+) [WI]\] .*?' + re.escape(pattern), raw, re.M)
        return round(datetime.fromisoformat(stamp).replace(tzinfo=timezone.utc).timestamp()*1000)*10**6

    start = marker('not saving lists during directory update')
    stop = marker('[RootBuilder] Generating root mod build data.')
    phases = launcher_times(folder, row)
    require(marker('using game plugin') < start < stop, 'Unexpected launcher order')
    return dict(launcher=phases, counters=split(data['samples'], start, stop),
                thread_snapshot=bool(data['samples'][0]['threads']),
                samples_sha256=sha((p/'mo-samples.json').read_bytes()))


def match_order(root, reference):
    groups = {}
    for tag in ('D1', 'D2', 'C1', 'C2', 'C3', 'C4'):
        text = log(root/('opt2p1'+tag)/'B1', KID)
        require(kid_input_order(text)==kid_input_order(reference), 'KID inputs changed')
        counts = distribution(text)
        total, = [n for name,n,denom in counts.elements() if name.startswith('HighHeel [') and denom==24607]
        positions = kid_precedence(text, total)
        first = min(positions, key=positions.get)
        group = groups.setdefault(first, dict(counts=counts, runs={}, high_heel=total))
        require(counts==group['counts'], 'Same-order distribution mismatch')
        group['runs'][tag] = positions
    for group in groups.values():
        group['rows'] = group.pop('counts').total()
    return groups


def compare(root):
    result, windows = {}, []
    reference = read_run(root/'opt2p1C1', 'C1', factorial=True)
    ref_log = log(root/'opt2p1C1/B1', KID)
    result['same_order'] = match_order(root, ref_log)
    for tag in ('C3','C4'):
        folder = root/('opt2p1'+tag)
        row = read_run(folder, tag, factorial=True)
        require(row['world']==reference['world'] and row['restoration']==reference['restoration'],
                'Save or baseline drift')
        check_content(reference['live'], row['live'])
        text = log(folder/'B1', KID)
        def other_counts(source):
            return {k:v for k,v in distribution(source).items() if not k[0].startswith('HighHeel [')}
        require(other_counts(text)==other_counts(ref_log), 'KID distribution changed')
        checked = audit(folder)
        result[tag] = dict(analyze(folder, row), menu_s=row['menu_s'], load_s=row['load_s'],
                           high_heel=row['high_heel'], order=kid_precedence(text, row['high_heel']),
                           remaining=checked['remaining'], manifest_sha256=checked['manifest_sha256'])
        windows.append(delivery_bounds(folder/'B1'))
    result['dispatch'] = {name:dict(mean_ms=v['mean_ms'], C3=v['C1'], C4=v['C2'])
                          for name,v in largest_windows(*windows).items()}
    return result


if __name__ == '__main__':
    print(json.dumps(compare(Path('.local')), indent=2))
