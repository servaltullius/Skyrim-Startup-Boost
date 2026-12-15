"""Archive the AttrTrial observations from the six game logs, or verify an existing summary."""
import argparse
from collections import Counter
from datetime import datetime
import json
from pathlib import Path
import re

from startup.oar.compare import counters
from startup.suite.compare_trials import load, log, require
from startup.walkcache.capture_overlap import capture
from startup.walkcache.capture_root import hashes


def stacks(rows):
    chains = Counter()
    previous = ()
    pairs = Counter()
    for i, row in enumerate(rows):
        require(row['seq'] == i//3*1024+i%3+1, 'Missing stack sample')
        chain = tuple(hex(row[k]) for k in 'abcdefg' if row[k])
        chains[chain] += 1
        if i%3 and row['candidate']:
            pairs[previous, chain] += 1
        previous = chain
    return dict(top=chains.most_common(5), pairs=pairs.most_common(5), sampled_pairs=sum(pairs.values()))


def measure(text, pid, tid, enabled, audit):
    require('ActiveStartupSuite v1-2-1-1' in text and 'callback_failed' not in text, 'Wrong DLL or callback failure')
    lines = re.findall(r'\] ((?:ATTR_|SUITE_|SOURCE_DONE).+)', text)

    def one(tag):
        row, = counters(lines, tag)
        return row

    init, source, data, menu = map(one, ('SUITE_INIT1', 'SOURCE_DONE', 'SUITE_DATA1', 'SUITE_MENU1'))
    require(init['pid'] == data['pid'] == menu['pid'] == pid and data['menu'] == 1
            and data['trampoline'] == 120, 'PID, menu or trampoline mismatch')
    require(not source['disable'] and not source['different'] and source['digest'] == 9095302068080396876,
            'Changed source lists')
    result = dict(enabled=enabled, audit=audit, source_digest=source['digest'], trampoline=data['trampoline'])
    if not enabled:
        require('ATTR_' not in text, 'Control hook present')
        return result
    start, end = one('ATTR_START'), one('ATTR_DONE')
    require(start['study'] == 17 and start['owner'] == tid and start['audit'] == audit
            and start['installed'] == end['restored'] == 1, 'Incomplete hook or wrong owner')
    require(text.index('ATTR_START') < text.index('SUITE_DATA1') < text.index('ATTR_DONE')
            < text.index('SUITE_MENU1'), 'Wrong window')
    require(end['calls'] == end['native']+end['skipped'] == sum(end[k] for k in ('file','directory','success','other'))
            == sum(end[k] for k in ('sync','async','size','unknown')) and
            end['eligible'] == end['checked']+end['skipped'] and
            end['repeat_us'] <= end['api_us'] <= end['total_us'] and
            end['api_us']+end['probe_us']+end['sample_us'] <= end['total_us'], 'Inconsistent observations')
    if audit:
        require(end['skipped'] == 0, 'Skipped during audit')
        paths = one('ATTR_PATH')
        rows = counters(lines, 'ATTR_STACK')
        require(paths['samples'] == len(rows) and paths['relative']+paths['absolute'] ==
                sum(paths[k] for k in ('ini','json','nif','txt','xml','misc')), 'Incomplete diagnostics')
        result.update(paths=paths, stacks=stacks(rows))
    else:
        require('ATTR_STACK' not in text and 'ATTR_PATH' not in text, 'Audit in timing run')
    return dict(result, counts=end)


def summarize(folder):
    session = load(folder/'session.json')
    logs = hashes(folder, datetime.fromisoformat(session['game']).timestamp())
    result = capture(folder, folder/'logs', folder.parent.parent)
    ini = (folder.parent/'staging/ActiveStartupSuite.ini').read_bytes()
    head, tail = ini.split(b'[AttrTrial]')
    require(head.strip() == (folder.parent.parent/'suiteQueryRef1/staging/ActiveStartupSuite.ini').read_bytes().strip(),
            'Unexpected base settings')
    flags = re.fullmatch(rb'Enabled=([01])\s+Audit=([01])', tail.strip())
    require(flags, 'Bad setting')
    result.update(measure(log(folder, 'ActiveStartupSuite'), session['game_pid'],
                          load(folder/'arrival.json')['tid'], *map(int, flags.groups())))
    return json.loads(json.dumps(dict(result, logs=logs)))


def replay(folder):
    result = summarize(folder)
    require(result == load(folder/'live.json'), 'Live summary does not match archive')
    return result


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('folder', type=Path)
    cli.add_argument('--replay', action='store_true')
    args = cli.parse_args()
    if args.replay:
        replay(args.folder)
        print('PASS six-log AttrTrial replay')
    else:
        data = summarize(args.folder)
        with (args.folder/'live.json').open('x', encoding='utf-8') as output:
            json.dump(data, output, indent=2)
        print(data.get('counts', 'control without hook'))
