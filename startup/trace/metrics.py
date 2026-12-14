"""Offline analysis of one SkyrimLoadTrace log. All durations are in ns."""
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
import re

METHODS = ('Load', 'LoadPartial', 'LoadEdit', 'InitItemImpl')
MS = 1_000_000


def require(ok, message):
    if not ok:
        raise ValueError(message)


@dataclass(frozen=True, slots=True)
class Bin:
    tid: int
    file: str
    tag: str
    method: str
    first: int
    last: int
    calls: int
    total: int
    peak: int


@dataclass(slots=True)
class Stats:
    calls: int = 0
    total: int = 0
    peak: int = 0

    def add(self, row):
        self.calls += row.calls
        self.total += row.total
        self.peak = max(self.peak, row.peak)

    def view(self):
        return dict(calls=self.calls, ms=round(self.total / MS, 4),
                    peak_ms=round(self.peak / MS, 4))


def parse(text):
    begin = text.index("TRACE1\t")
    head, *lines = text[begin:].splitlines()
    _, epoch, end, stop, classes, width, failures = head.split('\t')
    epoch, end, stop, classes, width, failures = map(int, (epoch, end, stop, classes, width, failures))
    drift = stop - epoch - end
    require(not failures and epoch > 0 and end > 0 and width > 0 and classes > 0,
            'Incomplete trace or invalid settings')
    require(abs(drift) < 5 * MS, 'Wall clock changed during the trace')
    rows, seen = [], set()
    worlds = []
    tid = None
    count = None
    for line in lines:
        cells = line.split('\t')
        if cells[0] == 'END':
            _, num = cells
            count = int(num)
            break
        if cells[0] == 'T':
            _, s = cells
            tid = int(s)
            require(tid > 0 and tid not in seen, 'Duplicate or missing thread')
            seen.add(tid)
            names = {0: ''}
            continue
        require(tid is not None, 'Missing thread header')
        if cells[0] == 'W':
            _, form, first, last = cells
            form, first, last = map(int, (form, first, last))
            require(0 <= form <= 0xFFFFFFFF and 0 <= first <= last <= end,
                    'Invalid world detail')
            worlds.append((tid, form, first, last))
            continue
        if cells[0] == 'F':
            _, idx, value = cells
            idx = int(idx)
            require(idx > 0 and idx not in names and value, 'Invalid source index')
            raw = bytes.fromhex(value)
            try:
                filename = raw.decode('utf-8')
            except UnicodeDecodeError:
                filename = '<hex:' + raw.hex() + '>'
            names[idx] = filename
            continue
        require(cells[0] == 'B', 'Invalid trace row')
        _, idx, tag, slot, *numbers = cells
        idx, slot = int(idx), int(slot)
        first, last, n, total, peak = map(int, numbers)
        require(idx in names and re.fullmatch('[A-Z0-9_]{4}', tag) and
                0 <= slot < len(METHODS) and (slot != 3 or idx == 0), 'Invalid call key')
        require(0 <= first <= last <= end and n > 0 and 0 <= peak <= total <= last - first and
                total <= n * peak and (last - first <= width or n == 1), 'Invalid call interval')
        rows.append(Bin(tid, names[idx], tag, METHODS[slot], first, last, n, total, peak))
    require(count and count == len(rows), 'Missing trace rows or footer')
    require(len({r.tag for r in rows}) <= classes, 'Type count exceeds registered classes')
    if worlds:
        by_thread = {}
        for r in rows:
            if r.tag == 'WRLD' and r.method == 'InitItemImpl':
                by_thread.setdefault(r.tid, []).append(r)
        # One detailed entry per outer call, entirely contained by its parent bin.
        # Never add these entries again when summing durations.
        used = Counter()
        for thread, form, a, b in worlds:
            parent = next((r for r in by_thread.get(thread, []) if r.first <= a <= b <= r.last), None)
            require(parent and b-a <= parent.peak, 'Unmatched world detail')
            used[parent] += 1
        require(all(used[r] == r.calls for bins in by_thread.values() for r in bins),
                'Missing world detail')
    return dict(epoch_ns=epoch, duration_ns=end, drift_ns=drift, registered=classes,
                bin_ns=width, bins=count, threads=sorted(seen), world_rows=worlds), rows


def gaps(rows, left, right):
    """Lower bounds only. Treat the entire span of each bin as occupied."""
    result = []
    pos = left
    for row in sorted(rows, key=lambda r: r.first):
        if row.last <= left or row.first >= right:
            continue
        if row.first > pos:
            result.append((pos - left, row.first - left))
        pos = max(pos, row.last)
    if pos < right:
        result.append((pos - left, right - left))
    return sorted(result, key=lambda p: p[0] - p[1])


def window(rows, left, right, main, margin, cache_writer=None):
    """Exclude ambiguous bins. Never subtract another thread's work from wall time."""
    require(0 <= margin and left + margin < right - margin, 'Invalid phase interval')
    total, edge, outside = {}, {}, {}
    groups = {}
    def tick(table, key, row):
        if key not in table:
            table[key] = Stats()
        table[key].add(row)
    ids = {'main': main}
    if cache_writer is not None and cache_writer != main:
        ids['cache_writer'] = cache_writer
    roles = {v:k for k, v in ids.items()}
    for row in rows:
        role = roles.get(row.tid, 'other')
        if row.first < left + margin or row.last > right - margin:
            target = outside if row.last <= left - margin or row.first >= right + margin else edge
            tick(target, role, row)
            continue
        tick(total, role, row)
        stage = 'init' if row.method == METHODS[3] else 'load'
        for group, fields in (
                ('stage', (stage,)), ('method', (row.method,)),
                ('type', (stage, row.tag)), ('detail', (stage, row.file, row.tag, row.method))):
            tick(groups.setdefault(group, {}), (role, *fields), row)
        if stage == 'load':
            tick(groups.setdefault('file', {}), (role, row.file), row)
    duration = right - left
    for role in ids:
        require(total.get(role, Stats()).total <= duration, 'Overcount on '+role)
    # Report intervals for the busiest traced thread, identified by the two
    # external logs. This need not be the rendering / launcher main thread.
    focus = max(ids, key=lambda r: total.get(r, Stats()).total)
    pauses = gaps((r for r in rows if r.tid == ids[focus]), left, right)
    def describe(table):
        return {k: table.get(k, Stats()).view() for k in (*ids, 'other')}
    info = dict(window_ms=duration / MS, margin_ms=margin / MS,
                measured=describe(total), ambiguous=describe(edge), outside=describe(outside),
                focus=focus, thread_ids=ids,
                gap_bounds_ms=[[round(a / MS, 3), round(b / MS, 3)] for a,b in pauses[:10]])
    return info, groups


def analyze_trace(path: Path, start_ns, end_ns, main, cache_writer):
    text = path.read_text(encoding='utf-8-sig')
    meta, rows = parse(text)
    elapsed = re.search(r'DataLoaded, wrote (\d+) bins in (\d+) us', text)
    require(elapsed and int(elapsed[1]) == len(rows), 'Trace not finalized')
    meta['serialize_ms'] = int(elapsed[2]) / 1000
    left, right = start_ns - meta['epoch_ns'], end_ns - meta['epoch_ns']
    start = re.search(r'\[\s*(\d+)\s*\].*?InputLoaded, tracing (\d+) form classes', text)
    require(start and int(start[1]) == main and int(start[2]) == meta['registered']
            and 0 <= left < right <= meta['duration_ns'],
            'Trace does not cover this game or window')
    # Millisecond log timestamps, plus the observed wall vs monotonic difference.
    margin = 2 * MS + abs(meta['drift_ns'])
    info, groups = window(rows, left, right, main, margin, cache_writer)
    worlds = meta.pop('world_rows')
    if worlds:
        meta['worlds'] = sorted([
            dict(tid=tid, form_id=f'{form:08X}', start_ms=round((a-left)/MS, 4),
                 ms=round((b-a)/MS, 4)) for tid, form, a, b in worlds
            if a >= left + margin and b <= right - margin
        ], key=lambda w: -w['ms'])
    return {**meta, **info}, groups
