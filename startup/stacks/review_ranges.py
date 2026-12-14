"""Group launcher and game CPU samples, separating owners from callers.

Use the supplied matching images and public, pinned label list.  Addresses are
never approximated to the nearest exported name.  Labels are annotations only.
"""
from collections import Counter, defaultdict
from hashlib import sha256
from pathlib import Path
import argparse
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / 'startup'), str(ROOT)]
from stacks.families import table, decode, LIB_SHA, GAME_SHA, GAME, Functions, checksum
from stacks.critical import check, clock, frames, group, delivery, load, store
from stacks.common_ops import Resolver, classify

DATABASE = '8becdeae9fd2a7cc2ecb95fd0158718ca618a9cf10cff25d24e444f102abdf90'
REVISION = '0379cb6fdaa0d68e69ef9ad1a2d39caa6611ac91'
PHASES = {'launcher': ('launcher',), 'pre': ('game_start', 'plugin_setup','before_d3d','graphics'),
          'transition': ('input_setup',), 'data': ('data',), 'dispatch': ('listeners',)}
# IDs seen on this runtime. One record can be part of several callers.
CALLERS = (13786, 69852, 87619, 85200, 13753, 13760, 13763, 13784, 13690, 18882, 19507,
           13129, 53569, 104183, 14623, 14718, 13990, 68233, 68234, 19727, 63585, 69666)
COUNTED = frozenset(CALLERS)


def labels(raw):
    lines = raw.decode('utf-8').splitlines()
    check(lines and lines[0] == '1', 'unsupported public name list')
    data = defaultdict(set)
    for line in lines[1:]:
        number, sep, value = line.partition(' ')
        check(sep and number.isdecimal() and value.strip(), 'bad database row')
        data[int(number)].add(value.strip())
    return {k:next(iter(v)) for k,v in data.items() if len(v)==1}


def grouped(c):
    return dict(c.most_common())


def top(c, limit):
    return [dict(key=k, count=v) for k,v in c.most_common(limit)]


class Relation:
    def __init__(self):
        self.groups = Counter()
        self.at = Counter()
        self.first = None
        self.last = None
        self.largest_gap = 0.

    def update(self, when, owner, leaf):
        if self.first is None:
            self.first = when
        else:
            check(when >= self.last, 'out of order primary samples')
            self.largest_gap = max(self.largest_gap, when-self.last)
        self.last = when
        self.groups[owner] += 1
        if leaf is not None:
            self.at[leaf] += 1

    def report(self):
        return dict(samples=self.groups.total(), owners=grouped(self.groups), native_ids=top(self.at, 10),
                    first=round(self.first,6), last=round(self.last,6),
                    maximum_gap_ms=round(self.largest_gap*1000,3))


class Budget:
    def __init__(self):
        self.owners = Counter()
        self.ops = Counter()
        self.detail = Counter()
        self.game = Counter()
        self.sources = defaultdict(Relation)
        self.parents = Counter()
        self.foreign = Counter()

    def record(self, when, owner, operation, path):
        self.owners[owner] += 1
        self.ops[operation] += 1
        self.detail[owner, operation] += 1
        at = None
        if owner == GAME:
            at = path[0] if path else None
            self.game[at or 0] += 1
        elif not path:
            self.foreign[owner] += 1
        self.parents.update(set(path) - {None})
        for k in COUNTED.intersection(path):
            self.sources[k].update(when, owner, at)

    def report(self, count):
        check(self.ops.total()==self.owners.total()==self.detail.total()==count and
              self.game.total()==self.owners[GAME], 'sample counts')
        return dict(samples=count, exclusive=grouped(self.owners), operations=grouped(self.ops),
                    combinations=top(self.detail,22), game_leaf=top(self.game,24),
                    no_game_frame=grouped(self.foreign), ancestry=top(self.parents,35),
                    selected={k:self.sources[k].report() for k in sorted(self.sources)})


def inspect(d, critical, f, numbers, resolver):
    session = load(d/'session.json')
    ts = load(d/'result.json')['timestamps']
    main, loader = critical['main'], critical['loader']
    check(critical['pid']==session['game_pid'] and loader==load(d/'arrival.json')['tid']
          and main!=loader, 'thread selection')
    mo, start, inp, end = (clock(ts[k]) for k in ('mo','game','input','menu'))
    dispatch = delivery(d)['rows'][0]['utc_ns']/1e9
    first = next(t for t,tid,_ in frames(d,'game',critical['pid'],inp,dispatch) if tid==loader)
    check(mo < start < inp <= first < dispatch < end, 'measurement boundaries')
    parts = {k:Budget() for k in PHASES}
    for t,_,stack in frames(d,'launcher',session['mo_pid'],mo,start):
        parts['launcher'].record(t-mo, group(stack), classify(stack,resolver.match)[0], [])
    for t,tid,stack in frames(d,'game',critical['pid'],start,end):
        if tid != (main if t < first else loader):
            continue
        k = 'pre' if t < inp else 'transition' if t < first else 'data' if t < dispatch else 'dispatch'
        path = [numbers.get(f.resolve(off)) for mod,off in stack if mod == GAME]
        parts[k].record(t-start,group(stack),classify(stack,resolver.match)[0],path)
    check(not any(v['mtime']>mo for v in resolver.manifest.values()), 'system images changed')
    rows = {}
    for key, member in PHASES.items():
        n = sum(critical['sections'][k]['samples'] for k in member)
        rows[key] = parts[key].report(n)
        rows[key]['elapsed'] = round(sum(critical['times'][k] for k in member),6)
    return dict(pid=critical['pid'], tag=d.name, phases=rows,
                main_samples=sum(rows[k]['samples'] for k in ('pre','transition')),
                loader_samples=sum(rows[k]['samples'] for k in ('data','dispatch')))


def run(image, library, public, trial, reference, output):
    check(checksum(image)==GAME_SHA and checksum(library)==LIB_SHA, 'runtime version')
    data = public.read_bytes()
    check(sha256(data).hexdigest()==DATABASE, 'different label release')
    names = labels(data)
    f = Functions(image)
    ids = table(decode(library.read_bytes()), f.ranges)
    match = Resolver()
    rows = []
    for label in ('B6','B7'):
        header = load(reference/(label+'-critical.json'))
        rows.append(inspect(trial/label, header, f, ids, match))
    check(rows[0]['pid']!=rows[1]['pid'], 'same run')
    used = set(CALLERS)
    for row in rows:
        for part in row['phases'].values():
            used.update(v['key'] for k in ('game_leaf','ancestry') for v in part[k])
    summary = dict(image=GAME_SHA, versionlib=LIB_SHA, database=DATABASE, revision=REVISION,
                   selected=CALLERS, annotations={k:names[k] for k in sorted(used) if k in names},
                   database_matches=len(names), systems=match.manifest, sessions=rows)
    output.parent.mkdir(parents=True,exist_ok=True)
    store(output,summary)
    for row in rows:
        print(row['tag'],row['main_samples'],row['loader_samples'],
              [(k,v['samples'],v['exclusive'].get('VFS',0)) for k,v in row['phases'].items()])


if __name__=='__main__':
    cli = argparse.ArgumentParser()
    for name in ('image','library','public','trial','reference','output'):
        cli.add_argument(name,type=Path)
    run(**vars(cli.parse_args()))
