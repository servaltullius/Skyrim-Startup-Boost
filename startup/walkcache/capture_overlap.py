"""Summarize the current DevBench run before the next launch replaces its logs."""
import argparse
import hashlib
import json
from datetime import datetime
from pathlib import Path
import re

from startup.dispatch.analyze import intervals
from startup.early import stamp
from startup.oar.compare import groups
from startup.suite.compare_trials import distribution, load, log, require
from startup.suite.phase3_timing import timing


def capture(folder, logs, root):
    session = load(folder/'session.json')
    game = datetime.fromisoformat(session['game'])
    refs = [root/f'suiteQueryRef{i}/B1' for i in (1, 2)]

    def read(name):
        path = logs/(name+'.log')
        require(path.stat().st_mtime >= game.timestamp(), 'Stale log')
        return path.read_text(encoding='utf-8-sig', errors='replace')

    def mark(text, tag):
        # Same 100 ns Windows epoch as GetSystemTimePreciseAsFileTime.
        return round(stamp(text, tag, game).timestamp()*1e7) + 116444736000000000

    rows = intervals((logs/'skse64.log').read_bytes(), load(folder/'arrival.json'), session['game_pid'])
    order = [row['plugin'] for row in rows]
    require(order == [row['plugin'] for row in timing(refs[0])[1]], 'Listener drift')
    modex, = [row for row in rows if row['plugin'] == 'Modex.dll']
    accel, mx = read('LoadAccel'), read('Modex')
    counts, = re.findall(r'Cached (\d+) cells from (\d+) mods. Raw records (\d+)', mx)
    kid = distribution(read('po3_KeywordItemDistributor'))
    return dict(listeners=len(order), listener_hash=hashlib.sha256(repr(order).encode()).hexdigest(),
                modex=modex['utc_ns']//100+116444736000000000, modex_ms=modex['observed_ms'],
                first=mark(accel, '] first call +'), refs=mark(accel, 'large refs: first call +'),
                mx_start=mark(mx, 'GraphicManager Initialized.'), mx_end=mark(mx, 'OK: Cached '),
                modex_counts=list(map(int, counts)),
                kid_matches=[i for i, ref in enumerate(refs, 1)
                             if kid == distribution(log(ref, 'po3_KeywordItemDistributor'))],
                oar_match=groups(read('OpenAnimationReplacer')) == groups(log(refs[0], 'OpenAnimationReplacer')))


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('folder', type=Path)
    cli.add_argument('logs', type=Path)
    args = cli.parse_args()
    result = capture(args.folder, args.logs, args.folder.parent.parent)
    with (args.folder/'live.json').open('x', encoding='utf-8') as output:
        json.dump(result, output)

