"""Replay the local LoadAccel comparison. No changes to game or MO2."""
import json
import re
import sys
from pathlib import Path
from statistics import mean

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'startup'))
from batch.report import (LABELS, PROJECTS, verify_run, read, digest, expect, kid_diff,
                          difference, variant_comparison, skse_names)
from perf.compare import discovery
from early import analyze, get_events, samples, segment, stamp, event

TRIAL = ROOT / '.local/dataTrial'
OUT = ROOT / 'verification/data'
PAIRS = ((0, 1), (3, 2))


def parse(text, mode):
    expect(text.count('large refs: data load over;') == 1 and
           not re.search(r'MISMATCHES [1-9]|FELL BACK|\[(?:error|critical)\]', text),
           'Missing end marker or failure during load or gameplay')
    if 'SUMMARY at kPostLoadGame' in text:
        expect(text.count('SUMMARY at kPostLoadGame: stage 3,') == 2 and
               text.count('audit of every list: CLEAN') == 2 and text.count('nulls 0: CLEAN') == 2,
               'Missing post-save checks')
    text = text.split('large refs: data load over;')[0]
    def one(pattern):
        matches = re.findall(pattern, text)
        expect(len(matches) == 1, 'Invalid or missing LoadAccel result: ' + pattern)
        return matches[0]

    expect(text.count('VerifiedSearch v1: AVX512F') == int(mode != 'base') and
           text.count('VerifiedSearch v1:') == int(mode != 'base'), 'Unexpected search path')
    expect(text.count('Stage=3, CompareFirst=4096, SampleEvery=64') == 2, 'Settings changed')
    file_calls, file_s, engine_s, index_s = one(
        r'\[info\] SUMMARY at kDataLoaded: stage 3, calls (\d+), MISMATCHES 0, '
        r'time spent ([\d.]+) s \(engine ([\d.]+) s, index ([\d.]+) s\)')
    file_count, file_ok = one(
        r'audit of the whole table: (\d+) entries, (\d+) answered by the index with themselves, '
        r'duplicates 0, wrong-first 0, missing 0, stale 0, nulls 0: CLEAN')
    file_checks = one(r'engine function ran \d+ times, (\d+) of them only to check an answer')
    refs, skipped, ref_s, original_s, set_s, walk_s = one(
        r'LARGE REFS SUMMARY at kDataLoaded: stage 3, calls (\d+), engine walks skipped (\d+), '
        r'MISMATCHES 0, time spent ([\d.]+) s \(engine ([\d.]+) s, set ([\d.]+) s, checking walks ([\d.]+) s\)')
    actual, absent, checks = one(
        r'set said "may be listed" (\d+) \(engine walked\), "in no list" (\d+); '
        r'full walks done to check (\d+) of which 0 found the FormID; set a superset by 0 ')
    worlds, lists, total, empty, distinct = one(
        r'all (\d+) worldspaces: lists now (\d+) \(both maps\), (\d+) FormIDs listed, (\d+) emptied slots; sets (\d+) FormIDs')
    appends, inserted, rnam = one(r'ID 18215 appends (\d+) \((\d+) into an existing set\), ID 18214 RNAM loads (\d+)')
    call_order = one(r'digest of every removal and append the engine asked for, in order: ([0-9A-F]{16})')
    expect(text.count('audit of every list: CLEAN') == 1 and file_count == file_ok and
           skipped == absent and int(actual) + int(skipped) == int(refs) and
           int(checks) == 4096 + (int(skipped) - 4096) // 64 and
           int(checks) > 4096 and appends == inserted, 'Incomplete LoadAccel checks')
    if mode == 'audit':
        count = one(r'VerifiedSearch audit checks=(\d+) different=0')
        expect(count == checks, 'Audit missed calls')
    else:
        expect('VerifiedSearch audit' not in text, 'Audit build used for speed timing')
    return dict(
        counts=dict(file_calls=int(file_calls), entries=int(file_count), file_checks=int(file_checks),
                    refs=int(refs), skipped=int(skipped), engine_walks=int(actual), checks=int(checks),
                    worlds=int(worlds), lists=int(lists), empty=int(empty), distinct=int(distinct),
                    rnam=int(rnam), before_appends=int(total)-int(appends)),
        observed=dict(appends=int(appends), listed=int(total), ordered_digest=call_order),
        same_input=dict(checks=int(count), different=0) if mode == 'audit' else None,
        timings=dict(file_lists=float(file_s), file_engine=float(engine_s), file_index=float(index_s),
                     refs=float(ref_s), ref_engine=float(original_s), ref_set=float(set_s), checks=float(walk_s)))


def intervals(d, timing, text):
    marks, threads = get_events(d, timing)
    first = stamp(text, '[info] first call +', marks['game'])
    second = stamp(text, 'large refs: first call +', marks['game'])
    ids = re.findall(r'first call .*?thread (\d+),', text)
    expect(ids == [threads['cache_writer']]*2, 'Loader thread mismatch')
    expect(marks['input'] < first < second < marks['data'], 'LoadAccel markers out of order')
    parts = dict(input=marks['input'], files=first, refs=second, data=marks['data'])
    pairs = [('input','files'), ('files','refs'), ('refs','data'), ('input','data')]
    # Thread sampling was enabled only for the reversed pair and the independent check.
    if d.name not in ('base2', 'fast2', 'audit1'):
        return {a+'_to_'+b: dict(wall_s=round((parts[b]-parts[a]).total_seconds(), 3)) for a,b in pairs}
    rows = samples(d.parent/'second-pair.csv', timing['session'])
    spans = {a+'_to_'+b: segment(rows, threads, parts[a], parts[b]) for a,b in pairs}
    for k in ('files_to_refs','refs_to_data'):
        expect('cache_writer_s' in spans[k], 'Missing loader CPU samples')
        delta = spans[k]['boundary_offsets_s']
        spans[k]['sample_wall_s'] = round(spans[k]['wall_s'] + delta[1] - delta[0], 3)
    # The loader can appear after the input marker. Do not infer a zero counter.
    return spans


def run(d, builds):
    row, mapping, spells = verify_run(d, True)
    mode = d.name.rstrip('0123456789')
    m = row['session']
    expect(m['prof'] == m['shaders'] == 'absent' and not m['shader_audit'], 'Extra trial plugins')
    expect(m['loadaccel'] == builds[mode], 'Unexpected LoadAccel binary')
    names = skse_names(read(d/'skse64.log'), True)
    expect(names.count('LoadAccel.dll') == names.count('FastDecompressSkyrim.dll') == 1, 'Missing plugin')
    row['discovery'] = discovery(read(d/'OpenAnimationReplacer.log'))
    text = read(d/'LoadAccel.log')
    if d.name == 'fast2':
        expect('SUMMARY at kPostLoadGame' in text, 'Missing post-save result')
    la = parse(text, mode)
    row['seconds'].update({'la_'+k:v for k,v in la.pop('timings').items()})
    row['loadaccel'] = la
    row['intervals'] = intervals(d, analyze(d), text)
    for k in ('input_to_files','files_to_refs','refs_to_data'):
        row['seconds'][k] = row['intervals'][k]['wall_s']
    return row, mapping, spells


def decompression(d):
    timing = analyze(d)
    marks, _ = get_events(d, timing)
    snaps = []
    for line in read(d/'FastDecompressSkyrim.log').splitlines():
        m = re.search(r'TOTAL:\s+([\d.]+) ms summed call time\s+([\d.]+) MB', line)
        if m:
            t = event(marks['game'], line)
            snaps.append(dict(relative_to_data_s=round((t-marks['data']).total_seconds(), 3),
                              summed_ms=float(m[1]), output_mb=float(m[2])))
    expect(any(s['relative_to_data_s'] < 0 for s in snaps) and any(s['relative_to_data_s'] > 0 for s in snaps)
           and all(a['relative_to_data_s'] < b['relative_to_data_s'] and a['summed_ms'] <= b['summed_ms']
                   for a,b in zip(snaps, snaps[1:])), 'Invalid cumulative decompression snapshots')
    return snaps


def summary(values):
    expect(len(values) == 4, 'Incomplete pair')
    a, b = zip(*[(values[i], values[j]) for i,j in PAIRS])
    return dict(original=round(mean(a),6), selected=round(mean(b),6), saved=round(mean(a)-mean(b),6),
                pairs=[round(x-y,6) for x,y in zip(a,b)])


def compare():
    original = json.loads(read(OUT/'diag1.json'))['session']
    builds = dict(base=original['loadaccel'],
                  fast=digest((TRIAL/'LoadAccel-fast.dll').read_bytes()),
                  audit=digest((TRIAL/'LoadAccel-audit.dll').read_bytes()))
    expect(len(set(builds.values())) == 3, 'Duplicate test DLL')
    suite = json.loads(read(OUT.parent/'perf/package.json'))['suite']
    rows, maps, spells = zip(*(run(TRIAL/n, builds) for n in [*LABELS, 'audit1']))
    dates = [r['session']['game'] for r in rows]
    expect(len(set(dates)) == 5 and sorted(dates) == dates, 'Invalid sessions')
    runs = rows[:4]
    first = runs[0]
    inv = json.loads(read(OUT.parent/'io/spell_inventory.json'))
    for r, table in zip(rows, spells):
        m = r['session']
        expect(all(m[k] == v for k,v in suite.items()), 'Suite changed')
        for k in ('oar_ini','audit','sky_dll','modlist','plugins_idle','profile','mo2','compass_ini',
                  'cs','loadaccel_ini','decompress','decompress_ini'):
            expect(m[k] == first['session'][k], 'Different '+k)
        for k in ('skse','scanned','kid_rows','spells','no_absorb','ini_signature','existing_oar_errors'):
            expect(r[k] == first[k], 'Different '+k)
        expect(r['loadaccel']['counts'] == first['loadaccel']['counts'], 'LoadAccel checks changed')
        for k in ('directories','files','roots','fingerprint'):
            expect(r['discovery'][k] == first['discovery'][k], 'Different animation paths')
        for project in PROJECTS:
            for k,v in r['animations'][project].items():
                if k != 'fingerprint':
                    expect(v == first['animations'][project][k], 'Unexpected project '+k)
        changes = difference(spells[0], table)
        impact = variant_comparison(spells[0], table, inv)
        expect(not any((changes['flags'], changes['keywords'], impact['absorption_effect_changes'],
                        impact['other_changed_spells'])), 'Effects changed outside known variants')
        r.update(changed=changes, impact=impact)
    expect(runs[2]['hud']['snapshot']['visible'] and runs[2]['devbench']['save']['playerLoaded'],
           'Save test absent')
    diffs = kid_diff(maps)
    expect(all((x['group'], x['keyword']) == ('Armor', 'HighHeel') for x in diffs), 'Unexpected KID changes')
    prior = json.loads(read(OUT.parent/'joint/comparison.json'))
    expect({r['kid_totals'] for r in rows} <= {r['kid_totals'] for r in prior['runs']}, 'Unknown KID totals')
    stats = {k:summary([r['seconds'][k] for r in runs]) for k in first['seconds']}
    return dict(seconds=stats, kid_diff=diffs, builds=builds, runs=list(runs), audit=rows[-1],
                decompression=decompression(TRIAL/'diag1'))


if __name__ == '__main__':
    data = compare()
    (OUT/'comparison.json').write_text(json.dumps(data, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')
    for key in ('mo_to_menu','input_to_data','la_refs','la_checks'):
        print(key, data['seconds'][key])
