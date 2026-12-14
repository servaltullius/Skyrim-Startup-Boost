"""Attribute startup samples to one thread role and one innermost group.

Use only runs with the full startup feature set. A high sample count is a sign
of activity, not a duration or proof that another thread blocked the game.
"""
from pathlib import Path
from collections import Counter
from bisect import bisect_right
from math import ceil
import argparse
import re
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'startup'))
from stacks.critical import frames, clock, group
from stacks.early import validate_launch
from records.verify import store
from combo.compare import check, read, load
from combo.full import delivery


def series(cuts, labels, main, loader, switch, stream):
    check(len(labels) + 1 == len(cuts) and all(a < b for a, b in zip(cuts, cuts[1:])), 'bad time cuts')
    check(len(set(labels)) == len(labels) and switch in cuts, 'bad labels/switch')
    check(main > 0 and loader > 0 and main != loader, 'bad threads')
    groups = ('critical', 'main_after_handoff', 'others')
    def slot():
        return {k: Counter() for k in groups}
    def report(s):
        return {k: {'count': v.total(), 'top': dict(v.most_common(10))} for k, v in s.items()}
    bins = [slot() for _ in range(ceil(cuts[-1] - cuts[0]))]
    totals = {k: slot() for k in labels}
    for when, thread, stack in stream:
        check(cuts[0] <= when < cuts[-1] and stack, 'sample outside run')
        phase = labels[bisect_right(cuts, when) - 1]
        pick = main if when < switch else loader
        role = 'critical' if thread == pick else 'main_after_handoff' if thread == main else 'others'
        kind = group(stack)
        totals[phase][role][kind] += 1
        bins[int(when - cuts[0])][role][kind] += 1
    for g in groups:
        check(sum((v[g] for v in bins), Counter()) == sum((v[g] for v in totals.values()), Counter()), 'lost samples')
    return {'phases': {p: dict(seconds=round(b-a, 6), **report(totals[p]))
                       for a, b, p in zip(cuts, cuts[1:], labels)},
            'seconds': [dict(t=i, duration=round(min(1, cuts[-1]-cuts[0]-i), 6), **report(v))
                        for i, v in enumerate(bins)]}


def audit(path, critical):
    run = validate_launch(path)
    pid = run['game_pid']
    check(critical['pid'] == pid, 'wrong game PID')
    loader = load(path / 'arrival.json')['tid']
    check(critical['loader'] == loader, 'wrong loader')
    main = critical['main']
    check(re.search(r'(?m)^\[.+?\]\s+\[\s*' + str(main) + r'\s*\].+SkyrimLoadTrace',
                    read(path / 'SkyrimLoadTrace.log')), 'wrong main')
    forms = read(path / 'SkyrimStartupForms.log')
    check(f'STARTUPLINK1 {pid} true ' in forms and 'FORMEND1' in forms and 'StartupForms idle' not in forms,
          'incomplete feature set')
    ts = load(path / 'result.json')['timestamps']
    start, inp, stop = [clock(ts[k]) for k in ('game', 'input', 'menu')]
    dispatch = delivery(path)['rows'][0]['utc_ns'] / 1e9
    first = next(t for t, tid, _ in frames(path, 'game', pid, inp, dispatch) if tid == loader)
    result = series([start, inp, first, dispatch, stop], ['init', 'input_setup', 'data', 'listeners'],
                    main, loader, first, frames(path, 'game', pid, start, stop))
    for name, row in result['phases'].items():
        sub = [name] if name != 'init' else ['game_start', 'plugin_setup', 'before_d3d', 'graphics']
        check(abs(sum(critical['times'][k] for k in sub) - row['seconds']) < 0.00005, 'timer mismatch')
        check(sum(critical['sections'][k]['samples'] for k in sub) == row['critical']['count'], 'primary mismatch')
        check(sum(critical['other'][k]['samples'] for k in sub) ==
              row['others']['count'] + row['main_after_handoff']['count'], 'background mismatch')
    return result


if __name__ == '__main__':
    p = argparse.ArgumentParser()
    p.add_argument('path', type=Path)
    p.add_argument('critical', type=Path)
    p.add_argument('out', type=Path)
    a = p.parse_args()
    store(a.out, audit(a.path, load(a.critical)))
