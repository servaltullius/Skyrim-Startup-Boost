"""Read only the local ABBA runs. The game and MO2 are never started by this script."""
from pathlib import Path
from hashlib import sha256
import json
import re
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'startup'))
from early import analyze, expect, read
from compass.timing import measured
from scan.summary import single, GROUPS
sys.path.insert(0, str(ROOT / 'startup/trace'))
import ini_compare

TRIAL = ROOT / '.local/jointTrial'
OUT = ROOT / 'verification/joint'
ORDER = ('stock1', 'suite1', 'suite2', 'stock2')
METRICS = ('mo_to_menu', 'mo_to_game', 'game_to_input', 'input_to_data', 'data_to_menu',
           'game_to_menu', 'ce_done_to_compass', 'postpost_to_d3d', 'kid_lookup',
           'kid_distribution', 'sky_total', 'sky_spell_in_total', 'oar_reported_sum',
           'mappings_to_game', 'root_build', 'mo_before_root')


def digest(b):
    return sha256(b).hexdigest().upper()


def plugin_entries(data):
    return [s for s in data.decode('utf-8-sig').splitlines() if not s.startswith('#')]


def check_plugins(meta, trial):
    original = (trial/'original-plugins.txt').read_bytes()
    expect(meta['plugins_idle'] == digest(original), 'Original plugins.txt changed')
    if meta['plugins'] == digest(original):
        return
    options = [trial/'alternate-plugins.txt', trial/meta['label']/'plugins-mo2-format.txt']
    for p in options:
        if p.is_file() and digest(data := p.read_bytes()) == meta['plugins']:
            expect(plugin_entries(original) == plugin_entries(data), 'Changed plugin entries')
            return
    raise ValueError('Unknown plugin list')


def skse_names(text, suite):
    names = re.findall(r'^plugin (.+?\.dll) .* loaded correctly \(handle \d+\)', text, re.M)
    for dll in ['CompassNavigationOverhaul.dll', 'po3_KeywordItemDistributor.dll']:
        expect(names.count(dll) == 1, 'Missing or duplicate '+dll)
    expect(names.count('SkyrimLoadTrace.dll') == int(suite), 'Wrong client count')
    return sorted(name for name in names if name != 'SkyrimLoadTrace.dll')


def kid_map(text):
    result, group = {}, None
    for line in text.split('*RESULT*')[-1].splitlines()[1:]:
        s = line.split('] ', 1)[-1]
        if s.startswith('*STATS'):
            break
        if not s.startswith('\t'):
            group = s
        elif ' added to ' in s:
            key = (group, s.split(' [0x')[0].strip())
            result.setdefault(key, []).append(s.split(' added to ')[-1])
    return {k: sorted(v) for k, v in result.items()}


def seconds(values):
    a, b, c, d = values
    before, after = (a+d)/2, (b+c)/2
    return dict(stock=round(before, 6), suite=round(after, 6), saved=round(before-after, 6),
                pairs=[round(a-b, 6), round(d-c, 6)])


def run(d):
    raw = analyze(d)
    m = raw['session']
    expect(m['label'] == d.name, 'Wrong trial')
    suite = d.name.startswith('suite')
    check_plugins(m, d.parent)
    expect(raw['kid_mode'] == ('index' if suite else 'stock'), 'KID mode mismatch')
    expect(m['crc'] == 'absent' and not m['crc_benchmark'], 'Unexpected CRC trial')
    stages = measured(d)
    secs = {**raw['seconds'], **stages['seconds']}
    names = skse_names(read(d/'skse64.log'), suite)
    kid = kid_map(read(d/'po3_KeywordItemDistributor.log'))
    expect(sum(map(len, kid.values())) == raw['kid_rows'] > 0, 'KID rows incomplete')
    record = dict(session=m, seconds=secs, kid_ini=raw['kid_ini'], kid_rows=raw['kid_rows'],
                  kid_totals=raw['kid_totals_sha256'], kid_order=raw['kid_order'],
                  skse_count=len(names)+int(suite),
                  shared_skse=digest(json.dumps(names).encode()), hud=stages['hud'],
                  devbench=raw['devbench'], cpu=raw['system_cpu'])
    if suite:
        scan = single(d)
        ini = ini_compare.summary(d)[1]
        expect(scan['mode'] == 3 and ini['skipped'] > 0, 'Missing acceleration')
        record.update(scan=scan, ini=ini)
    return record, kid



def paired(runs):
    expect([r['session']['label'] for r in runs] == list(ORDER), 'Expected ABBA order')
    expect(len({r['session']['game'] for r in runs}) == 4, 'Reused game session')
    for key in ('profile', 'mo2', 'modlist', 'plugins_idle', 'compass_ini', 'crc'):
        expect(len({r['session'][key] for r in runs}) == 1, 'Changed '+key)
    for key in ('shared_skse', 'kid_ini', 'kid_rows'):
        expect(len({r[key] for r in runs}) == 1, 'Changed '+key)
    for key in ('kid', 'compass', 'trace', 'usvfs_hash'):
        a, b, c, d = (r['session'][key] for r in runs)
        expect(a == d != b == c, 'Expected two builds for '+key)
    expect(runs[0]['session']['trace'] == 'absent', 'Unexpected control')
    expect(runs[2]['devbench']['save']['playerLoaded'] and runs[2]['hud']['snapshot']['visible'],
           'Missing save HUD check')
    return {k: seconds([r['seconds'][k] for r in runs]) for k in METRICS}


def kid_diff(maps):
    expect(all(m.keys() == maps[0].keys() for m in maps), 'Changed KID keywords')
    return [dict(group=k[0], keyword=k[1], values=[m[k] for m in maps])
            for k in sorted(maps[0]) if any(m[k] != maps[0][k] for m in maps[1:])]


def references(runs):
    # Controls in this four-run series are deliberately free of profiler DLLs.
    # Only the separate, earlier instrumented controls can supply these fingerprints.
    ini = json.loads(read(OUT.parent/'pred3d/comparison.json'))
    scan = json.loads(read(OUT.parent/'scan/comparison.json'))
    base = [r for r in scan['runs'] if r['mode'] == 0]
    reference = [r for r in ini['runs'] if r['skipped'] == 0]
    expect(reference and base, 'Missing instrumented controls')
    for config in [ini['runtime'], *(r['config'] for r in base)]:
        for k in ('profile','modlist','plugins_idle','mo2','compass_ini'):
            expect(config[k] == runs[0]['session'][k], 'Different reference '+k)
    b, c = runs[1:3]
    expect(len({r['fingerprint'] for r in [*reference, b['ini'], c['ini']]}) == 1,
           'Changed INI results')
    expect(b['ini']['skipped'] == c['ini']['skipped'] > 0, 'Different skipped count')
    checks = ('directories', 'dots', 'wildcard', 'initialSingle', 'entries', 'sources',
              'queries', 'returns', 'overflows', 'failures', 'namesHash', 'metadataHash')
    def changes(left, right):
        return [g+'.'+k for g in GROUPS[:-1] for k in checks
                if left['groups'][g][k] != right['groups'][g][k]]
    expect(not changes(b['scan'], c['scan']), 'Unstable directory listings')
    diffs = {r['label']: changes(b['scan'], r) for r in base}
    expect(any(not diff for diff in diffs.values()), 'No matching reference directory snapshot')
    for v in (b, c):
        total = v['scan']['total']
        expect(total['primes'] > 0 and total['sourceOpens'] + total['primes'] ==
               base[0]['total']['sourceOpens'], 'Invalid source open count')
    # The original KID can resolve these two keywords in either relative order.
    # Match historical totals without changing the order during a live game.
    controls = [json.loads(read(OUT.parent/'scan'/f'base{i}.json')) for i in (1, 2)]
    def heel_first(r):
        order = r['kid_order']['ordinal']
        return order['HighHeel'] < order['OCF_FeetTypeHeels_Boots']
    matches = {}
    for r in runs:
        matches[r['session']['label']] = [old['session']['label'] for old in controls
            if old['kid_mode'] == 'stock' and old['session']['kid'] == runs[0]['session']['kid']
            and old['session']['plugins_idle'] == r['session']['plugins_idle']
            and old['session']['modlist'] == r['session']['modlist']
            and old['kid_ini'] == r['kid_ini'] and old['kid_rows'] == r['kid_rows']
            and old['kid_totals_sha256'] == r['kid_totals'] and heel_first(r) == heel_first(old)]
    return dict(earlier_kid_controls=matches, ini_controls=[r['label'] for r in reference], directory_diffs=diffs,
                trees=GROUPS[:-1], fields=checks)


def main():
    rows, maps = zip(*(run(TRIAL/label) for label in ORDER))
    data = dict(seconds=paired(rows), kid_diff=kid_diff(maps),
                references=references(rows), runs=rows)
    (OUT/'comparison.json').write_text(json.dumps(data, indent=2, ensure_ascii=False)+'\n',
                                      encoding='utf-8')
    print(data['seconds']['mo_to_menu'], data['kid_diff'], data['references'])


if __name__ == '__main__':
    main()
