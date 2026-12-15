"""Read six archived logs from B1. Keep the original SKSE log DPAPI-protected."""
import argparse
from datetime import datetime
from hashlib import sha256
import json
from pathlib import Path
import re

from startup.dispatch.analyze import intervals
from startup.kid.compare_queries import queries
from startup.oar.compare import counters, groups
from startup.suite.compare_trials import distribution, load, log, require
from startup.suite.phase3_timing import timing
from startup.walkcache.capture_root import LOGS

KID = 'po3_KeywordItemDistributor'
ORIGINAL = 'E7526B84193E04CAB0B73735698311A36C0851C3726C7EF6CF57E2C6AA2065CE'


def archive(folder, game, names=LOGS):
    manifest = load(folder/'logs.json')
    digests = {}
    for name in names:
        row = manifest[name+'.log']
        path = folder/'logs'/(name+'.log')
        if name == 'skse64':
            import win32crypt
            path = path.with_suffix('.log.dpapi')
            raw = win32crypt.CryptUnprotectData(path.read_bytes(), None, None, None, 0)[1]
            skse = raw
        else:
            raw = path.read_bytes()
        digest = sha256(raw).hexdigest().upper()
        require(row['current'] and path.stat().st_mtime >= game and digest == row['sha256'],
                'Stale or changed '+name)
        digests[name] = digest
    return skse, digests


def measure(text, pid, enabled, audit):
    lines = [s.split('] ')[-1] for s in text.splitlines()]
    require(lines[0] == 'ActiveStartupSuite v1-2-1-2' and 'callback_failed' not in text, 'Unexpected suite')

    def one(tag):
        row, = counters(lines, tag)
        return row

    init, data, menu, source, index, cache = map(one, (
        'SUITE_INIT1', 'SUITE_DATA1', 'SUITE_MENU1', 'SOURCE_DONE', 'KID_DONE', 'D3DEND1'))
    require(init['modules'] == 15+enabled and data['trampoline'] == 120 and data['menu'] == 1
            and init['pid'] == data['pid'] == menu['pid'] == pid, 'Wrong PID, modules or trampoline')
    require(source['digest'] == 9095302068080396876 and not source['different'] and not source['disable']
            and 'OAR_DONE disable=0' in lines, 'Source lists or OAR changed')
    require(cache['hits'] == cache['compile']+cache['compile2'] == 118 and
            not any(cache[k] for k in ('native','bypass','failed','ioErrors','outstanding')), 'Cold shader cache')
    return kid_metrics(text, lines, one, index, enabled, audit,
                       trampoline=data['trampoline'], cache_hits=cache['hits'])


def kid_metrics(text, lines, one, index, enabled, audit, **shared):
    require(f'KID_INDEX installed=true audit={str(bool(audit)).lower()}' in lines and
            index['items'] == 91436 and index['total'] == 271716103 and
            not any(index[k] for k in ('missed','fallback','disable')), 'KID index incomplete or divergent')
    mode = 'audit' if audit else 'fast' if enabled else 'control'
    query = queries(text, mode)
    # Preserve the legacy live.json key order before the optional counters.
    result = dict(mode=mode, index=index, query=query, **shared)
    if not enabled:
        require(not audit and not re.search(r'KID_(TRIAL|SEARCH|LOCK|KIND)', text), 'Hook in control')
        return result
    require(one('KID_TRIAL') == dict(active=1, audit=audit) and query['queries'] == 48141
            and query['roots'] == 25764, 'Missing query coverage')
    extra = one('KID_SEARCH')
    require(0 < extra['path_checks'] <= extra['used'] == extra['paths'] == 367 and
            0 < extra['observed'] <= extra['indexed'] == 3718 and extra['words'] == 3719 and
            (extra['observed'] == extra['indexed']) == (extra['path_checks'] == extra['used']) == bool(audit),
            'Missing native checks')
    result.update(extra=extra)
    if audit:
        kinds = sorted(counters(lines, 'KID_KIND'), key=lambda r: r['kind'])
        lock = one('KID_LOCK')
        require(len(kinds) == len({r['kind'] for r in kinds}) == 18
                and sum(r['forms'] for r in kinds) == index['items']
                and sum(r['after'] for r in kinds) == index['candidates']
                and 0 < lock['hits'] <= index['items'], 'Incomplete shadow comparison')
        result.update(kinds=kinds, lock=lock)
    else:
        require('KID_LOCK' not in text and 'KID_KIND' not in text, 'Audit in timing run')
    return result


def summarize(folder):
    session = load(folder/'session.json')
    pid = session['game_pid']
    skse, hashes = archive(folder, datetime.fromisoformat(session['game']).timestamp())
    deploy = load(folder/'deployment.json')
    require(deploy['providers'][KID.lower()+'.dll'] == ORIGINAL, 'KID changed')
    for name, digest in deploy['payload'].items():
        require(sha256((folder.parent/'staging'/name).read_bytes()).hexdigest().upper() == digest,
                'Staging drift')
    refs = [folder.parent.parent/f'suiteQueryRef{i}/B1' for i in (1, 2)]
    ini = (folder.parent/'staging/ActiveStartupSuite.ini').read_bytes()
    head, tail = ini.split(b'[KidTrial]')
    require(head.strip() == (refs[0].parent/'staging/ActiveStartupSuite.ini').read_bytes().strip(),
            'Unexpected base settings')
    flags = re.fullmatch(rb'Enabled=([01])\s+Audit=([01])', tail.strip())
    require(flags, 'Bad settings')
    result = measure(log(folder, 'ActiveStartupSuite'), pid, *map(int, flags.groups()))
    rows = intervals(skse, load(folder/'arrival.json'), pid)
    order = [r['plugin'] for r in rows]
    require(len(order) == 282 and order == [r['plugin'] for r in timing(refs[0])[1]], 'Listener drift')
    listener, = [r for r in rows if r['plugin'] == KID+'.dll']
    require(not listener['same_read'], 'Indistinguishable dispatch boundaries')
    modex, = re.findall(r'Cached (\d+) cells from (\d+) mods. Raw records (\d+)', log(folder, 'Modex'))
    require(list(map(int, modex)) == [9809, 1926, 134529] and '] first call +' in log(folder, 'LoadAccel'),
            'LoadAccel or Modex drift')
    text = log(folder, KID)
    dist = distribution(text)
    matches = [i for i, ref in enumerate(refs, 1) if distribution(log(ref, KID)) == dist]
    require(matches and dist.total() == 5786, 'KID distribution mismatch')
    require(groups(log(folder, 'OpenAnimationReplacer')) == groups(log(refs[0], 'OpenAnimationReplacer')),
            'OAR drift')

    return dict(result, logs=hashes, kid_matches=matches, kid_rows=dist.total(), listeners=len(order),
                **kid_times(text),
                listener_s=round(listener['observed_ms']/1000, 6),
                listener_bounds_ms=[listener['min_ms'], listener['max_ms']])


def kid_times(text):
    def seconds(tag):
        us, = re.findall(tag+r' took (\d+)μs', text)
        return int(us)/1e6
    return dict(lookup_s=seconds('Form lookup'), distribution_s=seconds('Distribution'))


def encode(result):
    return (json.dumps(result, indent=2, ensure_ascii=False)+'\n').encode('utf-8')


def replay(folder):
    result = summarize(folder)
    require(encode(result) == (folder/'live.json').read_bytes(), 'Archive replay differs')
    return result


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('folder', type=Path)
    cli.add_argument('--replay', action='store_true')
    args = cli.parse_args()
    if args.replay:
        replay(args.folder)
        print('PASS six-log KidTrial replay (byte identical)')
    else:
        data = summarize(args.folder)
        with (args.folder/'live.json').open('xb') as output:
            output.write(encode(data))
        print({k: data[k] for k in ('mode','lookup_s','distribution_s','listener_s','kid_rows','index')})
