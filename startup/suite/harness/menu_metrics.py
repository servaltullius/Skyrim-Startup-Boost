"""Read menu timing evidence from the logs captured for one Skyrim process."""

from datetime import time
from pathlib import Path
import re


_CLOCK = re.compile(r'^\[(?:\d{4}-\d{2}-\d{2} )?(\d{2}:\d{2}:\d{2})[.:](\d{3})\]')
_DAY_MS = 24 * 60 * 60 * 1000


def _lines(logs, name, *, optional=False):
    try:
        return (logs / name).read_text(encoding='utf-8-sig', errors='replace').splitlines()
    except OSError as exc:
        if optional:
            return []
        raise ValueError(f'Cannot read {name}: {exc.strerror}') from exc


def _clock(line):
    match = _CLOCK.match(line)
    if not match:
        raise ValueError('Missing millisecond timestamp')
    return time.fromisoformat(f'{match[1]}.{match[2]}').isoformat(timespec='milliseconds')


def _required_clock(line, marker):
    try:
        return _clock(line)
    except ValueError as exc:
        raise ValueError(f'Invalid timestamp for {marker}') from exc


def _first_required(lines, marker):
    for line in lines:
        if re.search(rf'(?<!\w){re.escape(marker)}(?!\w)', line):
            return _required_clock(line, marker)
    raise ValueError(f'Missing {marker}')


def _suite(lines, pid):
    marks = {
        marker: [(index, line) for index, line in enumerate(lines)
                 if re.search(rf'(?<!\w){marker}(?!\w)', line)]
        for marker in ('SUITE_INIT1', 'SUITE_MENU1')
    }
    clocks = []
    for marker, pattern in (
        ('SUITE_INIT1', rf'SUITE_INIT1\s+disabled=0\s+pid={pid}(?=\s|$)'),
        ('SUITE_MENU1', rf'SUITE_MENU1\s+pid={pid}(?=\s|$)'),
    ):
        hits = marks[marker]
        if len(hits) != 1 or not re.search(pattern, hits[0][1]):
            raise ValueError(f'Expected one {marker} for enabled Suite PID {pid}')
        clocks.append(_required_clock(hits[0][1], marker))
    if marks['SUITE_INIT1'][0][0] >= marks['SUITE_MENU1'][0][0]:
        raise ValueError('SUITE_MENU1 precedes SUITE_INIT1')
    return clocks


def _elapsed(start, stop):
    def milliseconds(value):
        t = time.fromisoformat(value)
        return ((t.hour * 60 + t.minute) * 60 + t.second) * 1000 + t.microsecond // 1000
    return (milliseconds(stop) - milliseconds(start)) % _DAY_MS


def _window(lines, start, stop):
    limit = _elapsed(start, stop)
    for line in lines:
        try:
            when = _clock(line)
        except ValueError:
            continue
        if _elapsed(start, when) <= limit:
            yield when, line


def _at(rows, pattern):
    return next((when for when, line in rows if re.search(pattern, line)), None)


def _duration(start, end):
    if start is None or end is None:
        return None
    elapsed = _elapsed(start, end)
    return elapsed if elapsed < _DAY_MS // 2 else None


def _oar(rows, suite):
    totals = [(when, int(match[1])) for when, line in rows
              if (match := re.search(r'\bTotal:\s*(\d{1,10})\s*ms\s*$', line))]
    started = _at(rows, r'\bOpenAnimationReplacer v')
    replacers = _at(rows, r'\bCreating replacer mods\.\.\.')
    suite_done = _at(suite, r'\bOAR_DONE disable=0\b')
    native_done = totals[-1][0] if len(totals) == 3 else None
    done = suite_done or native_done
    cache_start = _at(rows, r'\bStarting directory cache\.\.\.')
    cache_wait = _at(rows, r'\bWaiting for directory cache to complete\.\.\.')
    cache_done = _at(rows, r'\bDirectory cache complete:')
    hashes = next((int(m[1]) for _, line in rows if (m := re.search(r'(\d+) animation hashes\b', line))), None)
    return dict(start=started, hashes=hashes, done=done, suite_done=suite_done, elapsed_ms=_duration(started, done),
                replacers_start=replacers, native_done=native_done,
                replacers_ms=_duration(replacers, native_done),
                total_ms=[value for _, value in totals] if len(totals) == 3 else None,
                cache_start=cache_start, cache_wait=cache_wait, cache_done=cache_done,
                cache_elapsed_ms=_duration(cache_start, cache_done),
                cache_wait_to_done_ms=_duration(cache_wait, cache_done))


def _pglite(rows):
    work = {}
    for _, line in rows:
        match = re.search(r'Data-load work done in (\d{1,10}) ms:\s*(.*)', line)
        if match:
            work = {'total': int(match[1])}
            work.update({label: int(value) for label, value in
                         re.findall(r'(?:^|, )([a-z ]+) (\d{1,10}) ms\b', match[2])})
            break
    def recorded_ms(pattern):
        return next((int(match[1]) for _, line in rows if (match := re.search(pattern, line))), None)

    return dict(work_ms=work or None,
                instance_ms=recorded_ms(r'Read the Mod Organizer 2 instance .*? sources in (\d{1,10}) ms\b'),
                file_map_start=_at(rows, r'\bBuilding the file map\b'),
                file_map_done=_at(rows, r'\bFile map of \d+ files built in\b'),
                file_map_ms=recorded_ms(r'File map of \d+ files built in (\d{1,10}) ms\b'),
                environment_wait_ms=recorded_ms(r'waited (\d{1,10}) ms for it\b'),
                hold_ms=recorded_ms(r'The main menu was held for (\d{1,10}) ms\b'))


def _fcl(rows):
    input_loaded = _at(rows, r'\bPhase: kInputLoaded\b')
    data_loaded = _at(rows, r'\bPhase: kDataLoaded\b')
    return dict(input_loaded=input_loaded, data_loaded=data_loaded,
                input_to_data_ms=_duration(input_loaded, data_loaded))


def extract(logs: Path, pid: int) -> dict:
    """Return JSON-ready evidence. Raise ValueError for incomplete required logs.

    The caller establishes file freshness and relates clocks to session dates.
    """
    if type(pid) is not int or pid <= 0:
        raise ValueError('Expected a positive integer PID')
    suite_lines = _lines(logs, 'ActiveStartupSuite.log')
    init, menu = _suite(suite_lines, pid)
    closed = _first_required(_lines(logs, 'zzzz_TypeMode.log'), 'Loading Menu is Closed')
    poll = _first_required(_lines(logs, 'SPSControls.log'), 'first input poll, ready')

    def optional_rows(name, stop):
        return list(_window(_lines(logs, name, optional=True), init, stop))

    oar = optional_rows('OpenAnimationReplacer.log', menu)
    pglite = optional_rows('PGLite.log', max((menu, closed, poll), key=lambda end: _elapsed(init, end)))
    fcl = optional_rows('FasterCellLookup.log', menu)
    return dict(closed=closed, poll=poll, suite_init=init, suite_menu=menu,
                oar=_oar(oar, _window(suite_lines, init, menu)) if oar else None,
                pglite=_pglite(pglite) if pglite else None,
                fcl=_fcl(fcl) if fcl else None)


def workers(logs, created):
    """Identify only this launch's named background jobs, never by module address."""
    targets = {}
    for name, expressions in (
        ('OpenAnimationReplacer.log', {'oar_cache': 'Starting directory cache...'}),
        ('PGLite.log', {'pg_environment': 'Building the file map', 'pg_bsa': 'Adding BSA files to file map.'}),
    ):
        p = logs / name
        if not p.is_file() or p.stat().st_mtime < created:
            continue
        with p.open('rb') as source:
            for line in source.read(65536).decode('utf-8', errors='replace').splitlines():
                for label, signal in expressions.items():
                    if signal in line and (m := re.search(r'\[(\d+) *\]', line)):
                        targets.setdefault(label, int(m[1]))
    return targets


def longest_stall(samples, name='oar_cache'):
    """Longest observed CPU plateau, without spanning missing jobs or sample gaps."""
    from collections import Counter
    best, start, previous = (0, 0, 0), None, None
    for i, row in enumerate(samples):
        cpu = row['jobs'].get(name)
        tid = row.get('threads', {}).get('jobs', {}).get(name, {}).get('tid')
        if cpu is None:
            start = previous = None
            continue
        if (previous != (tid, cpu) or not 0 < row['at'] - samples[i - 1]['at'] <= 1.5):
            start = i
        previous = (tid, cpu)
        seconds = row['at'] - samples[start]['at']
        if seconds > best[0]:
            best = seconds, start, i
    seconds, lo, hi = best
    if not seconds:
        return None
    a, b = samples[lo], samples[hi]
    span = samples[lo:hi + 1]
    threads = [r.get('threads', {}).get('jobs', {}).get(name) for r in span]
    stats = [s for s in threads if s is not None]
    process_a = a.get('threads', {}).get('process', {})
    process_b = b.get('threads', {}).get('process', {})
    delta = {key: process_b[key] - process_a[key] for key in process_a.keys() & process_b.keys()}
    disk = {}
    for key in a.get('disk', {}).keys() & b.get('disk', {}).keys():
        disk[key] = {k: v - a['disk'][key][k] for k, v in b['disk'][key].items()}
    return dict(begin=a['at'], end=b['at'], duration=seconds, samples=len(span),
                game_cpu=b['cpu'] - a['cpu'], reads=b['reads'] - a['reads'],
                read_bytes=b['read_bytes'] - a['read_bytes'], disk=disk,
                faults=b['faults'] - a['faults'] if 'faults' in a and 'faults' in b else None,
                states=dict(Counter(str(s['state']) for s in stats)),
                waits=dict(Counter(str(s['wait']) for s in stats if s['wait'] is not None)),
                switches_raw=stats[-1]['switches_raw'] - stats[0]['switches_raw'] if stats else None,
                process_delta=delta,
                io_pending=sum(s['io_pending'] for s in stats if 'io_pending' in s),
                io_samples=sum('io_pending' in s for s in stats),
                page_priority=sorted({s['page_priority'] for s in stats if 'page_priority' in s}),
                io_priority=sorted({s['io_priority'] for s in stats if 'io_priority' in s}),
                priority=sorted({s['priority'] for s in stats}))
