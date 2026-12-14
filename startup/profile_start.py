"""Offline startup report for a single SPS Test shortcut launch. Python 3.10+."""
import argparse
import csv
import hashlib
import json
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path


def read(path):
    return path.read_text(encoding='utf-8-sig', errors='replace')


def required(pattern, source):
    match = re.search(pattern, source, re.MULTILINE)
    if not match:
        raise ValueError(f'Missing evidence: {pattern}')
    return match


def event(start, line):
    m = required(r'^\[(?:(\d{4}-\d\d-\d\d) )?(\d\d:\d\d:\d\d)[.:](\d{3})\]', line)
    day = m[1] or str(start.date())
    dt = datetime.fromisoformat(day + 'T' + m[2] + '.' + m[3]).replace(tzinfo=start.tzinfo)
    if not m[1] and dt < start - timedelta(hours=12):
        dt += timedelta(days=1)
    if not start - timedelta(milliseconds=1) <= dt <= start + timedelta(hours=1):
        raise ValueError(f'Out-of-session event at {dt}')
    return dt


def analyze(folder):
    meta = json.loads(read(folder / 'session.json'))
    mo, game = (datetime.fromisoformat(meta[k]) for k in ('mo', 'game'))
    if not mo.tzinfo or not game.tzinfo or not 0 <= (game - mo).total_seconds() < 600:
        raise ValueError('Invalid start times')
    logs = {p.stem: read(p) for p in folder.glob('*.log') if p.stem in {
        'FasterCellLookup', 'zzzz_TypeMode', 'po3_KeywordItemDistributor',
        'SkyPatcher', 'OpenAnimationReplacer', 'PGLite', 'mo_interface', 'usvfs'}}
    kid = logs['po3_KeywordItemDistributor']
    menu = logs['zzzz_TypeMode']
    fcl = logs['FasterCellLookup']
    sky = logs['SkyPatcher']
    def at(source, pattern):
        return event(game, required('^.*' + pattern + '.*$', source)[0])
    def sec(a, b):
        if b < a:
            raise ValueError('Wrong phase order')
        return round((b-a).total_seconds(), 3)
    stamps = {
        'mo': mo, 'game': game, 'skse_fcl': at(fcl, 'FasterCellLookup v'),
        'input': at(fcl, 'Phase: kInputLoaded'), 'data': at(fcl, 'Phase: kDataLoaded'),
        'kid_begin': at(kid, r'\*LOOKUP\*'), 'kid_end': at(kid, 'Distribution took'),
        'sky_end': at(sky, 'Game load finished'), 'menu': at(menu, 'Main Menu is Opened'),
        'loading_closed': at(menu, 'Loading Menu is Closed'),
    }
    for x, y in zip(stamps.values(), list(stamps.values())[1:]):
        sec(x, y)
    if 'kPreLoadGame' in fcl and 'kPostLoadGame' in fcl:
        stamps['save_start'] = at(fcl, 'Phase: kPreLoadGame')
        stamps['save_post'] = at(fcl, 'Phase: kPostLoadGame')
        sec(stamps['menu'], stamps['save_start'])
    times = {a + '_to_' + b: sec(stamps[a], stamps[b]) for a, b in (
        ('mo','game'), ('game','input'), ('input','data'), ('game','data'),
        ('data','menu'), ('game','menu'), ('mo','menu'), ('menu','loading_closed'))}
    system = folder.parent / 'system.csv'
    cpu = {}
    if system.exists():
        with system.open(encoding='utf-8', newline='') as f:
            samples = [(datetime.fromisoformat(r['time']),float(r['busy_percent']))
                       for r in csv.DictReader(f) if r.get('busy_percent')]
        continuation = folder.parent / 'system-last.csv'
        if continuation.exists() and samples:
            cutoff = samples[-1][0]
            with continuation.open(encoding='utf-8', newline='') as f:
                samples.extend((datetime.fromisoformat(r['time']),float(r['busy_percent']))
                               for r in csv.DictReader(f) if r.get('busy_percent')
                               and datetime.fromisoformat(r['time']) > cutoff)
        for tag, begin, end in [('pre_launch', mo-timedelta(seconds=10), mo),
                                ('mo_to_game', mo, game), ('game_to_data', game, stamps['data']),
                                ('data_to_menu', stamps['data'], stamps['menu'])]:
            vals = [v for t,v in samples if begin <= t < end]
            if vals:
                cpu[tag] = dict(samples=len(vals), mean_busy=round(sum(vals)/len(vals),1),
                                saturated=sum(v >= 98 for v in vals))
    if 'save_post' in stamps:
        times['save_pre_to_post'] = sec(stamps['save_start'], stamps['save_post'])
    def duration(s, label):
        return int(required(label + r'.*? / (\d+)ms', s)[1]) / 1000
    times['kid_lookup'] = duration(kid, 'Form lookup took')
    times['kid_distribution'] = duration(kid, 'Distribution took')
    times['sky_total'] = float(required(r'Game load finished in ([\d.]+) seconds', sky)[1])
    times['sky_spell_in_total'] = float(required(r'Spell Patcher finished in ([\d.]+) seconds', sky)[1])
    oar = [int(m[1]) for m in re.finditer(r'^.*Total: (\d+)ms', logs['OpenAnimationReplacer'], re.M)
           if stamps['data'] <= event(game, m[0]) <= stamps['menu']]
    if oar:
        times['oar_reported_sum'] = sum(oar) / 1000
    pg = re.search(r'The main menu was held for (\d+) ms', logs.get('PGLite',''))
    if pg:
        times['pg_main_wait'] = int(pg[1]) / 1000
    if 'mo_interface' in logs:
        interface = logs['mo_interface']
        def utc(label):
            match = required(r'^\[([0-9:. -]+) \w\].*?\[RootBuilder\] ' + label, interface)
            return datetime.fromisoformat(match[1]).replace(tzinfo=timezone.utc).astimezone(mo.tzinfo)
        rb = utc('Generating root mod build data')
        end = utc('Build complete!')
        mappings = utc('Usvfs mappings generated!')
        times.update(mo_before_root=sec(mo,rb), root_build=sec(rb,end),
                     mappings_to_game=sec(mappings,game))
        if meta['profile'] not in interface:
            raise ValueError('MO2 profile mismatch')
    vfs_stats = {}
    if 'usvfs' in logs:
        vfs = logs['usvfs']
        for pid in (meta['mo_pid'], meta['game_pid']):
            version = required(r'usvfs dll (\S+) initialized in process ' + str(pid) + r'\b', vfs)[1]
            if version != meta['usvfs']:
                raise ValueError('USVFS version mismatch')
        required(r'SkyrimSE.exe:' + str(meta['game_pid']) + r'\b', vfs)
        counts = re.findall(r'attached to mod_organizer_instance_\d+ with (\d+) nodes, size ([,\d]+) B', vfs)
        if counts:
            logged = max(int(n) for n, _ in counts)
            vfs_stats = dict(reported_nodes=logged,
                             max_bytes=max(int(b.replace(',', '')) for _, b in counts),
                             growth_steps=len(re.findall(r'^tree mod_organizer_instance_\d+ size now ', vfs, re.M)))
            # These pinned implementations count every child once in
            # its parent and once in its own subtree. The root counts once.
            if version in ('0.5.7.2-pr99-alpha.9', '0.5.7.2-pr99-alpha.9-tkl.1',
                           '0.5.7.2-pr99-alpha.9-tkl.2'):
                if logged % 2 != 1:
                    raise ValueError('Unexpected USVFS node counter')
                vfs_stats['unique_nodes_including_root'] = (logged + 1) // 2
    checks = {}
    for key in ('menu', 'save'):
        path = folder / (key + '.json')
        if path.exists():
            check = json.loads(read(path))
            if check['pid'] != meta['game_pid'] or check['messageBoxOpen'] or 'Loading Menu' in check['menus']:
                raise ValueError('Unverified DevBench session')
            if key == 'menu' and (not check['main'] or 'Main Menu' not in check['menus']):
                raise ValueError('Main menu not verified')
            if key == 'save' and (not check['playerLoaded'] or 'Main Menu' in check['menus'] or 'save_post' not in stamps):
                raise ValueError('Save load not verified')
            checks[key] = {k:v for k,v in check.items() if k != 'menus'}
    # Preserve group, EditorID, the number of matches and the group size. Runtime
    # FF addresses are not stable between independent process instances.
    rows, group = [], None
    for line in kid.split('*RESULT*')[-1].splitlines()[1:]:
        s = line.split('] ', 1)[-1]
        if s.startswith('*STATS'):
            break
        if not s.startswith('\t'):
            group = s
        elif ' added to ' in s:
            rows.append((group, s.split(' [0x')[0].strip(), s.split(' added to ')[-1]))
    if not rows:
        raise ValueError('No KID distribution results')
    # KID resolves dependencies before constructing the index. Track this order
    # separately from the counters. Dynamic numeric keyword IDs can change.
    order = re.findall(r'^\[[\d:]+\] \t\t(.+?) \[KYWD:[\dA-F]+\]\s*$', kid, re.M)
    watched = ('HighHeel','OCF_FeetTypeHeels_Boots')
    diagnostics = dict(order_sha256=hashlib.sha256(json.dumps(order).encode()).hexdigest(),
                       ordinal={name: order.index(name)+1 for name in watched if name in order},
                       totals={name:n for group,name,n in rows if group=='Armor' and name in watched})
    stats = {}
    for m in re.finditer(r'Startup (.+?) records=(\d+) candidates=(\d+)/(\d+) ms=(\d+) audit=(\w+) mismatches=(\d+)', kid):
        stats[m[1]] = dict(records=int(m[2]), candidates=int(m[3]), total=int(m[4]),
                           ms=int(m[5]), audit=m[6]=='true', mismatches=int(m[7]))
    mode = re.search(r'Startup index v(\S+) audit=(\w+)', kid)
    if mode and (len(stats) != len(re.findall(r'Adding [1-9]\d*/\d+ keywords to ', kid))
                 or any(v['audit'] != (mode[2]=='true') for v in stats.values())):
        raise ValueError('Incomplete indexed run')
    return dict(session=meta, timestamps={k:v.isoformat() for k,v in stamps.items()},
                seconds=times, kid_mode=('audit' if mode[2]=='true' else 'index') if mode else 'stock',
                kid_ini=int(required(r'(\d+) matching inis found',kid)[1]), kid_rows=len(rows),
                kid_totals_sha256=hashlib.sha256(json.dumps(sorted(rows)).encode()).hexdigest(),
                groups=stats, usvfs_tree=vfs_stats, devbench=checks, system_cpu=cpu,
                kid_order=diagnostics)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('folder', type=Path)
    parser.add_argument('-o', '--output', type=Path)
    args = parser.parse_args()
    result = analyze(args.folder)
    if args.output:
        args.output.write_text(json.dumps(result, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')
    print(result['kid_mode'], result['kid_rows'], result['kid_totals_sha256'])
    print(result['seconds'])
