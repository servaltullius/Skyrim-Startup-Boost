"""Offline analysis of pre-device startup. No access to the game or active MO2."""
import argparse
from collections import Counter
import csv
from datetime import datetime
import json
from pathlib import Path
import re
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from early import analyze, expect, get_events, read, samples

NS = 1_000_000_000


def decode(text, pid):
    """Decode the private trace, verify the monotonic clock against three wall stamps."""
    expect(text.count('PRED3D1\t') == 1, 'Missing or duplicate section')
    lines = text.split('PRED3D1\t')[1].splitlines()
    expect(int(lines[0]) == pid, 'Wrong game PID')
    marks, names, queries = {}, {}, []
    size = None
    for line in lines[1:]:
        kind, *v = line.split('\t')
        if kind == 'ENDD3D':
            expect(v == ['0'], 'Incomplete trace')
            break
        if kind == 'MARK':
            label, *nums = v
            expect(size is None and label not in marks and len(nums)==7, 'Bad marker')
            marks[label] = tuple(map(int, nums))
        elif kind == 'LOOKUP':
            expect(list(marks) == ['start','post','input'] and size is None, 'Wrong order')
            size, = map(int, v)
        elif kind == 'VNAME':
            key, value = v
            expect(size is not None and key not in names, 'Invalid name index')
            names[key] = bytes.fromhex(value).decode('utf-16-le', 'backslashreplace').replace('\\','/')
        elif kind == 'Q':
            tid, key, left, right, found = map(int,v)
            expect(str(key) in names and tid > 0 and found in (0,1)
                   and 0 <= left <= right <= marks['input'][0], 'Invalid query')
            queries.append((left,right,tid,names[str(key)],found))
        else:
            raise ValueError('Invalid trace row')
    else:
        raise ValueError('Missing terminator')
    expect(len(queries)==size and size>0, 'Missing lookups')
    origin = marks['start'][1] - marks['start'][0]
    for a,b in zip(marks.values(),list(marks.values())[1:]):
        expect(a[0] < b[0] and abs(b[1]-b[0]-origin) <= 5_000_000 and
               all(x <= y for x,y in zip(a[3:],b[3:])), 'Clock or counter drift')
    return origin, sorted(queries), marks


def group(name):
    if name=='<outside-Data>':
        return name
    ext = name.lower().rsplit('/',1)[-1].rsplit('.',1)
    if len(ext)==1 or not re.fullmatch('[a-z0-9]{1,12}',ext[1]):
        return '<directory or other>'
    if ext[1] in ('esp','esl','esm'):
        return 'plugins'
    return '.'+ext[1]


def classify(rows):
    counts = Counter(group(row[3]) for row in rows)
    roots = Counter(row[3].split('/',1)[0].lower() for row in rows if '/' in row[3])
    mapped_ini = [r for r in rows if r[4] and '/' not in r[3] and group(r[3])=='.ini']
    names = Counter(r[3].lower() for r in mapped_ini)
    return dict(queries=len(rows), mapped=sum(row[4] for row in rows),
                tree_ms=round(sum(row[1]-row[0] for row in rows)/1e6,4),
                root_ini_queries=len(mapped_ini), root_ini_names=len(names),
                repeats=dict(Counter(names.values())), meshes=roots['meshes'],
                textures=roots['textures'],sound=roots['sound'],
                groups=dict(counts.most_common(10)))


def longest_flat(rows):
    """Longest contiguous sample span with no increment in process read operations."""
    expect(len(rows)>=2,'No process samples')
    first, best, length = 0, (0,0), 0.
    for i,row in enumerate(rows[1:],1):
        prev = rows[i-1]
        gap = (row['time']-prev['time']).total_seconds()
        expect(0<gap<=.25 and row['reads']>=prev['reads'] and row['size']>=prev['size'],
               'Non-contiguous or invalid samples')
        if row['reads']!=prev['reads']:
            first=i
        delta = (row['time']-rows[first]['time']).total_seconds()
        if delta>length:
            best,length=(first,i),delta
    return best


def load_samples(path, meta):
    rows = samples(path,meta)
    with path.open(encoding='utf-8',newline='') as stream:
        it = (v for v in csv.DictReader(stream) if v['label']==meta['label'] and v['kind']=='SkyrimSE')
        for row,extra in zip(rows,it,strict=True):
            for k in ('write_count','write_bytes','other_count'):
                if extra.get(k):
                    row[k] = int(extra[k])
    return rows


def describe(rows, left, right, start, main, queries, origin):
    a,b=rows[left],rows[right]
    x,y = [round(r['time'].timestamp()*NS)-origin for r in (a,b)]
    section = [q for q in queries if x<=q[0]<y]
    result = dict(begin_s=round((a['time']-start).total_seconds(),4),
                  end_s=round((b['time']-start).total_seconds(),4),
                  seconds=round((b['time']-a['time']).total_seconds(),4))
    for k in ('reads','size','cpu','kernel','write_count','write_bytes','other_count'):
        if k in a and k in b:
            result[k]=b[k]-a[k]
    if queries:
        result.update(classify(section))
        result['main_queries']=sum(q[2]==main for q in section)
    return result


def report(folder, trace=True):
    record=analyze(folder)
    ev,threads=get_events(folder,record)
    meta=record['session']
    start,end=ev['postpost'],ev['d3d']
    duration=(end-start).total_seconds()
    rows=[r for r in load_samples(folder.parent/'pulse.csv',meta) if start<=r['time']<=end]
    i,j=longest_flat(rows)
    expect((end-rows[-1]['time']).total_seconds()<.25, 'Missing final samples')
    origin,queries=0,[]
    main=int(threads['main'])
    if trace:
        expect(re.search(r'plugin SkyrimLoadTrace\.dll .*loaded correctly',read(folder/'skse64.log')),
               'SKSE did not load diagnostic client')
        origin,queries,marks=decode(read(folder/'SkyrimLoadTrace.log'),meta['game_pid'])
        expect(marks['start'][1]<start.timestamp()*NS<end.timestamp()*NS<marks['input'][1],
               'Game log outside trace')
        expect(marks['post'][2]==main,'Post marker on wrong thread')
        lo,hi=[round(t.timestamp()*NS)-origin for t in (start,end)]
        queries=[q for q in queries if lo<=q[0]<hi]
    def span(a,b):
        return describe(rows,a,b,start,main,queries,origin)
    out=dict(label=meta['label'], post_to_d3d_s=round(duration,4),
             mo_to_menu_s=round((ev['menu']-datetime.fromisoformat(meta['mo'])).total_seconds(),3),
             max_sample_gap_ms=round(max((b['time']-a['time']).total_seconds()
                                       for a,b in zip(rows,rows[1:]))*1000,3),
             observed=span(0,len(rows)-1), before_flat=span(0,i), longest_flat=span(i,j),
             after_flat=span(j,len(rows)-1))
    if trace:
        out.update(window=classify(queries),trace_sha256=meta['trace'],usvfs_sha256=meta['usvfs_hash'])
    return out


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('folder',type=Path)
    parser.add_argument('--counters-only',action='store_true')
    parser.add_argument('--output',type=Path)
    args=parser.parse_args()
    rendered=json.dumps(report(args.folder,not args.counters_only),indent=2)+'\n'
    if args.output:
        args.output.write_text(rendered,encoding='utf-8')
    else:
        print(rendered)

