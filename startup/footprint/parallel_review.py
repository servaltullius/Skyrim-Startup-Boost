"""Measure overlapping tasks with existing launch events. No game or MO2 access."""
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from startup.footprint.timing import measure,delivery,read,check,load,ROOT
from statistics import mean
import re,json
t=ROOT/'.local/attemptRootsTrial'

GROUP = ('PGLite.dll', 'po3_KeywordItemDistributor.dll', 'wheeler.dll',
         'OpenAnimationReplacer.dll', 'SexLabUtil.dll', 'SkyPatcher.dll')


def pg(log):
    def only(pattern):
        match, = re.findall(pattern, log)
        return int(match)
    result = dict(environment=only(r'Runtime environment ready in (\d+) ms'),
                  environment_wait=only(r'waited (\d+) ms for it'),
                  work=only(r'Data-load work done in (\d+) ms'))
    for term in ('offline output', 'uses', 'plan', 'streams', 'records', 'light placer', 'facegen paths'):
        result[term.replace(' ', '_')] = only(r'(?:, |: )' + term + r' (\d+) ms')
    return result


def inspect_run(d, elapsed):
    raw = delivery(d)
    observed = measure(d)
    check(abs(raw['elapsed'] - elapsed) < 0.001, 'capture intervals')
    check(len(set(r['plugin'] for r in raw['rows'])) == raw['count'], 'duplicate listener')
    selected = [r for r in raw['rows'] if r['plugin'] in GROUP]
    check(len(selected) == len(GROUP), 'changed callbacks')
    names = [r['plugin'] for r in sorted(raw['rows'], key=lambda r: -r['observed_ms'])[:6]]
    check(set(names) == set(GROUP), 'leader change')
    return dict(tag=d.name, recipients=raw['count'],
                all_ms=observed['all_callbacks_ms'], loader_cpu_ms=raw['cpu_s']*1000,
                elapsed_ms={r['plugin']: round(r['observed_ms'], 4) for r in selected},
                callback_sum_ms=round(sum(r['observed_ms'] for r in selected), 4),
                internal_ms=observed['reported_ms'], pglite_ms=pg(read(d/'PGLite.log')))


def report():
    comparison = load(ROOT/'verification/moactivity/comparison.json')
    samples = [inspect_run(t/r['label'], r['intervals']['listeners'])
               for r in comparison['runs'] if r['label'] in ('B4', 'B5', 'B8')]
    check([r['tag'] for r in samples] == ['B4', 'B5', 'B8'], 'changed trial')
    avg = {k: round(mean(r[k] for r in samples), 3)
           for k in ('all_ms', 'loader_cpu_ms', 'callback_sum_ms')}
    for key in ('elapsed_ms', 'internal_ms', 'pglite_ms'):
        avg[key] = {k: round(mean(r[key][k] for r in samples), 3) for k in samples[0][key]}
    return dict(samples=samples, average=avg)


if __name__ == '__main__':
    print(json.dumps(report(), ensure_ascii=False, indent=2))
