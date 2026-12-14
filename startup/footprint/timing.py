"""Separate reported work from the envelope around each SKSE callback."""
from datetime import datetime, timedelta
from hashlib import sha256
from pathlib import Path
from collections import Counter
from statistics import mean
import json
import re
import sys
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from startup.earlyviews.verify import delivery, read, load, check

REPORT = ROOT/'verification/footprint'
TRIAL = ROOT/'.local/archiveIndexTrial'
CLIENTS = ('po3_KeywordItemDistributor.dll', 'OpenAnimationReplacer.dll', 'SkyPatcher.dll',
           'po3_SpellPerkItemDistributor.dll', 'po3_BaseObjectSwapper.dll', 'FormListManipulator.dll')
STAMP = re.compile(r'^\[(\d\d):(\d\d):(\d\d)[.:](\d\d\d)\]')


def near(line, start):
    m = STAMP.match(line)
    if not m:
        return None
    h, minute, second, ms = map(int, m.groups())
    t = start.replace(hour=h, minute=minute, second=second, microsecond=ms*1000)
    if t < start-timedelta(hours=12):
        t += timedelta(days=1)
    return t


def events(log, stamps):
    start, end = [datetime.fromisoformat(stamps[k]) for k in ('game','menu')]
    check(start < end < start+timedelta(hours=12), 'session bounds')
    for line in log.splitlines():
        m = near(line, start)
        if m and start <= m < end:
            yield (m, line)


def fingerprint(lines):
    return sha256(json.dumps(lines, ensure_ascii=True).encode('ascii')).hexdigest()


def reference(d):
    keyword = [x.split('INI : ')[-1].strip() for x in read(d/'po3_KeywordItemDistributor.log').splitlines()
               if 'INI : ' in x]
    errors = sorted(x.partition('[E] ')[2] for x in read(d/'OpenAnimationReplacer.log').splitlines()
                    if '[E] Failed to parse file:' in x)
    return dict(kid_count=len(keyword), kid_order_sha=fingerprint(keyword),
                oar_parse_errors=len(errors), oar_failures_sha=fingerprint(errors))


def measure(d):
    t = load(d/'result.json')['timestamps']
    times = {}
    kid = list(events(read(d/'po3_KeywordItemDistributor.log'), t))
    start, = [s for s, text in kid if '***INI***' in text]
    finish, = [s for s, text in kid if '***HOOKS***' in text]
    lookup, = [s for s, text in kid if '***LOOKUP***' in text]
    check(start <= finish < lookup, 'keyword order')
    times['keyword_ini_to_hooks'] = round((finish-start).total_seconds()*1000)
    for label, marker in [('lookup', 'Form lookup took'), ('distribution', 'Distribution took')]:
        times['keyword_' + label], = [int(re.search(r'/ (\d+)ms', x)[1]) for _, x in kid if marker in x]
    oar = list(events(read(d/'OpenAnimationReplacer.log'), t))
    parsing = [int(m[1]) for _, x in oar if (m := re.search(r'Parsing: (\d+)ms', x))]
    total = [int(m[1]) for _, x in oar if (m := re.search(r'Total: (\d+)ms', x))]
    check(len(total) == len(parsing) and all(t >= p for t,p in zip(total,parsing)) and total,
          'animation phases')
    times['oar_parse'] = sum(parsing)
    times['oar_total'] = sum(total)
    sky = list(events(read(d/'SkyPatcher.log'), t))
    ini = [s for s,text in sky if 'Loaded ini files:' in text]
    times['sky_first_last_ini'] = round((max(ini)-min(ini)).total_seconds()*1000)
    times['sky_finish'], = [round(float(m[1])*1000,3) for _, x in sky
                             if (m:=re.search(r'Game load finished in ([0-9.]+) seconds',x))]
    msgs = delivery(d)
    counts = Counter(e['utc_ns'] for e in msgs['rows'])
    groups = {}
    for e in msgs['rows']:
        if e['plugin'] in CLIENTS or e['plugin'] == 'CalamityAffixes.dll':
            groups[e['plugin']] = dict(ms=round(e['observed_ms'],3), cpu_ms=e['cpu_ms'],
                at_start=counts[e['utc_ns']], same_read=e['same_read'])
    check(len(groups) == len(CLIENTS)+1, 'changed message recipients')
    check(round(sum(r['observed_ms'] for r in msgs['rows']),3) == round(msgs['elapsed']*1000,3),
          'dispatch coverage')
    return dict(tag=d.name,reported_ms=times,groups=groups,sky_loaded_lines=len(ini),oar_sections=len(total),
                all_callbacks_ms=round(msgs['elapsed']*1e3,3))


def compare(a, b, providers):
    for k in (a.keys() | b.keys()) - {'seconds','volume'}:
        check(a[k] == b[k], 'input drift')
    check(a['positive_lines'] == a['enabled_mods'] + a['empty_separators'], 'mod count')
    check(a['counts']['bytes'] == sum(v['bytes'] for v in a['groups'].values()), 'byte count')
    check(all(a['possible_rules'][k]['files'] == v['loose'] == v['present']
              for k,v in providers.items()), 'provider census')
    return dict(free_at_measurement=b['volume']['free'],
                missing_bytes=b['counts']['bytes']-b['volume']['free'],
                bsa_dds_bytes=b['groups']['active_bsa']['bytes']+b['groups']['dds']['bytes'],
                all_described_rules=sum(v['bytes'] for k,v in a['possible_rules'].items() if k in providers))


def main():
    ins = compare(load(REPORT/'inputs.json'),load(REPORT/'recheck.json'),load(REPORT/'providers.json'))
    sessions = [TRIAL/f'B{i}' for i in range(1,9)]
    checks = [reference(ROOT/'.local'/name) for name in ('catalogPartsTrial/A1','catalogPartsTrial/A2',
              'earlyArmedTrial/B8')] + [reference(d) for d in sessions]
    check(all(v == checks[0] for v in checks), 'error details or keyword input changed')
    data = [measure(d) for d in sessions[2:]]
    number = lambda v: round(mean(v), 3)
    summary = {label:number(r['reported_ms'][label] for r in data) for label in data[0]['reported_ms']}
    windows = {name:dict(mean=number(r['groups'][name]['ms'] for r in data),
                       isolated=sum(r['groups'][name]['at_start']==1 and not r['groups'][name]['same_read']
                                    for r in data)) for name in CLIENTS}
    output = dict(storage=ins, agreements=checks[0], checked_sessions=len(checks), sessions=data,
                  summary_ms=summary, callback_label_ms=windows)
    print(summary, windows, ins)
    with (REPORT/'timing.json').open('x',encoding='utf8') as f:
        json.dump(output, f, indent=2)
        f.write('\n')


if __name__ == '__main__':
    main()
