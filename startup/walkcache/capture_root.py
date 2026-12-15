"""Write live.json from the six archived logs, or replay it without modifying the run."""
import argparse
from datetime import datetime
from hashlib import sha256
import json
from pathlib import Path
import re

from startup.oar.compare import counters
from startup.suite.compare_trials import load, log, require
from startup.walkcache.capture_overlap import capture

LOGS = ('ActiveStartupSuite', 'skse64', 'LoadAccel', 'Modex', 'po3_KeywordItemDistributor', 'OpenAnimationReplacer')


def hashes(folder, game):
    manifest = load(folder/'logs.json')
    result = {}
    for name in LOGS:
        path = folder/'logs'/(name+'.log')
        row = manifest[path.name]
        digest = sha256(path.read_bytes()).hexdigest().upper()
        require(row['current'] and path.stat().st_mtime >= game and digest == row['sha256'], 'Stale or changed '+name)
        result[name] = digest
    return result


def measurement(text, pid, tid):
    require('ActiveStartupSuite v1-2-1-0' in text and 'ROOT_START study=1.2.0.16 ' in text
            and 'callback_failed' not in text, 'Wrong build or callback failure')
    lines = re.findall(r'\] ((?:ROOT_|SUITE_INIT1|SOURCE_DONE).+)', text)

    def one(tag):
        rows = counters(lines, tag)
        require(len(rows) == 1, 'Expected one '+tag)
        return rows[0]

    init, start, end, source = map(one, ('SUITE_INIT1', 'ROOT_START', 'ROOT_DONE', 'SOURCE_DONE'))
    start.pop('study', None)  # counters() parses only the leading component of a dotted version.
    require(init['pid'] == pid and end['loader'] == tid and end['owner'] == tid, 'Process or thread mismatch')
    require(start['installed'] == end['reached'] == end['closed'] == end['restored'] == 1, 'Incomplete hook window')
    require(source['digest'] and not source['disable'] and not source['different'], 'Source list drift')
    require(end['calls'] == end['native']+end['skipped'] and end['checked']+end['skipped'] <= end['eligible']
            <= end['calls'] and end['repeat_us'] <= end['api_us'] <= end['total_us'] <= end['span_us'],
            'Inconsistent counts or durations')
    return dict(mode=start, search=end, source_digest=source['digest'])


def summarize(folder):
    session = load(folder/'session.json')
    logs = hashes(folder, datetime.fromisoformat(session['game']).timestamp())
    result = capture(folder, folder/'logs', folder.parent.parent)
    result.update(measurement(log(folder, LOGS[0]), session['game_pid'], load(folder/'arrival.json')['tid']))
    return dict(result, logs=logs)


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
        print('PASS six-log replay')
    else:
        data = summarize(args.folder)
        with (args.folder/'live.json').open('x', encoding='utf-8') as output:
            json.dump(data, output, indent=2)
        print(data['mode'], data['search'])
