"""Observe stock MO2 log visibility, without changing its log level or settings."""
import json
from pathlib import Path
import re
import sys
import time


def markers(data):
    found = []
    for match in re.finditer(rb'tree ((?:inv_)?mod_organizer_instance_\d+) size now ([,\d]+) B|'
                             rb'inithooks called [^\r\n]*?\\(skse64_loader|SkyrimSE)\.exe:(\d+)(?=\s)', data, re.I):
        tree, size, exe, pid = match.groups()
        if tree:
            found.append((tree.decode(), int(size.replace(b',', b''))))
        else:
            found.append((exe.decode(), int(pid)))
    return found


def observe(logs, folder):
    deadline = time.monotonic() + 90
    while not (folder/'launch.json').exists() and time.monotonic() < deadline:
        time.sleep(.1)
    time.sleep(.1)
    pid = json.loads((folder/'launch.json').read_text(encoding='utf-8-sig'))['mo_pid']
    log = None
    needle = (' initialized in process %d' % pid).encode()
    result = []
    while time.monotonic() < deadline:
        if not log:
            recent = sorted(logs.glob('usvfs-*.log'), reverse=True)[:2]
            for candidate in recent:
                with candidate.open('rb') as stream:
                    if stream.readline().rstrip().endswith(needle):
                        log = candidate
                        break
            if not log:
                time.sleep(.05)
                continue
        data = log.read_bytes()
        now = time.time_ns()
        events = markers(data)
        for key, value in events[len(result):]:
            result.append(dict(name=key, value=value, observed_ns=now))
        if any(e['name'].lower() == 'skyrimse' for e in result):
            break
        time.sleep(.02)
    (folder/'tree.json').write_text(json.dumps(dict(mo_pid=pid, events=result), indent=2), encoding='utf8')


if __name__ == '__main__':
    observe(Path(sys.argv[1]), Path(sys.argv[2]))
