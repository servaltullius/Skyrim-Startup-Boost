"""Replay the optional SkyrimLoadTrace Detail experiment. No live process access."""
from collections import Counter, defaultdict
from datetime import datetime, timedelta
from pathlib import Path
import argparse
import csv
import json

from metrics import require, MS
from report import compare, nanos, run, safe_cell
from profile_start import read
from early import samples, segment
from pulses import concentration

KINDS = dict(L='loose', A='archive', C='compressed')
SIZES = ('cells','persistent_groups','large_cells','large_forms','filtered_cells')


def delta(values):
    require(len(values) == 10, 'Invalid counters')
    change = [b-a for a,b in zip(values[:5],values[5:])]
    require(min(change) >= 0, 'Reversed counters')
    return change


def decode(trace, left, margin, world_index):
    """Times relative to the input marker, file data kept separate by thread."""
    v2 = 'DETAIL2\n' in trace
    header = trace.split(('DETAIL2' if v2 else 'DETAIL1')+'\n')
    require(len(header) == 2, 'One detail section required')
    lines = header[1].splitlines()
    fields = lines[0].split('\t')
    require(fields[0] == 'FIRST', 'Missing first form')
    tid, first, *counters = map(int, fields[1:])
    require(tid > 0 and first > left > 0 and len(counters)==10, 'Invalid start')
    # These two samples come from potentially different threads. Only compare
    # their process-wide read counters. Thread CPU is measured per world below.
    dr, db = (counters[k+5]-counters[k] for k in (2,3))
    require(dr >= 0 and db >= 0, 'Process counters reversed')
    worlds = {}
    children, cells = [], []
    extras,descendants = [],[]
    cell_order = Counter()
    lookup_size, names, seen, queries = None, {}, 0, []
    paths, readers, events = {}, set(), []
    reader, done = None, None
    for line in lines[1:]:
        kind, *fields = line.split('\t')
        if kind == 'DONE':
            done, = map(int, fields)
            break
        if kind == 'LOOKUP':
            require(lookup_size is None, 'Duplicate lookup section')
            lookup_size, = map(int, fields)
        elif kind == 'VNAME':
            key, raw = fields
            require(lookup_size is not None and key not in names, 'Invalid lookup name')
            names[key] = bytes.fromhex(raw).decode('utf-16-le', errors='backslashreplace').replace('\\','/')
        elif kind == 'Q':
            thread, key, a, b, hit = fields
            a, b = int(a), int(b)
            require(key in names and int(thread)>0 and 0 <= a <= b and hit in {'0','1'},
                    'Invalid lookup')
            seen += 1
            if a >= left+margin and b <= first:
                queries.append((int(thread),names[key],a,b,int(hit)))
        elif kind == 'WORLD':
            wid, begin, end, *values = map(int, fields)
            key = f'{wid:08X}'
            require(key in world_index and key not in worlds and first <= begin <= end
                    and len(values)==20, 'Missing or inconsistent world')
            parent = world_index[key]
            require(abs(parent['start_ms']-(begin-left)/MS) < 1 and
                    0 <= (end-begin) <= (parent['ms']+0.001)*MS, 'World span mismatch')
            kernel,user,reads,size,cycles = delta(values[:10])
            world = dict(form_id=key, wall_ms=round((end-begin)/MS,4),
                         cpu_ms=(kernel+user)/10000, user_ms=user/10000,
                         kernel_ms=kernel/10000, cycles=cycles,
                         process_reads=reads, process_bytes=size, child_calls=0, child_ns=0)
            for k,label in enumerate(SIZES):
                world[label+'_before'] = values[10+k]
                world[label+'_after'] = values[15+k]
            worlds[key] = world
        elif kind == 'CHILD':
            wid, tag, flag, count, ns = fields
            key = f'{int(wid):08X}'
            require(key in worlds and flag in ('0','1') and int(count)>0 and int(ns)>=0,
                    'Invalid child')
            worlds[key]['child_calls'] += int(count)
            worlds[key]['child_ns'] += int(ns)
            children.append(dict(form_id=key, type=tag, stage='init' if flag=='1' else 'load',
                                 calls=int(count), ms=round(int(ns)/MS,4)))
        elif kind == 'CELL':
            wid, cell, duration, persistent = map(int, fields)
            key = f'{wid:08X}'
            require(v2 and key in worlds and persistent in (0,1) and duration>=0,
                    'Invalid cell detail')
            cell_order[key] += 1
            cells.append(dict(form_id=key,order=cell_order[key],cell_id=f'{cell:08X}',persistent=persistent,
                              ns=duration,ms=round(duration/MS,4)))
        elif kind == 'EXTRA':
            wid,cid,refs,objects,a,b,calls,duration = map(int,fields)
            require(min(refs,objects,a,b,calls,duration)>=0, 'Invalid cell metrics')
            extras.append(dict(form_id=f'{wid:08X}',cell_id=f'{cid:08X}',references=refs,
                               objects=objects,large_before=a,large_after=b,
                               nested_calls=calls,nested_ns=duration))
        elif kind == 'DESC':
            wid, tag, flag, count, ns = fields
            require(flag in ('0','1') and int(count)>0 and int(ns)>=0,'Bad nested group')
            descendants.append(dict(form_id=f'{int(wid):08X}',type=tag,
                                    stage='init' if flag=='1' else 'load',
                                    calls=int(count),ns=int(ns)))
        elif kind == 'READER':
            reader, = map(int, fields)
            require(reader>0 and reader not in readers, 'Duplicate thread')
            readers.add(reader)
            paths = {}
        elif kind == 'PATH':
            key, raw = fields
            require(reader and key not in paths, 'Path without reader or duplicate path')
            s = bytes.fromhex(raw).decode('utf-8', errors='backslashreplace')
            paths[key] = s.replace('\\','/') or '<unnamed>'
        elif kind == 'IO':
            operation, label, key, *values = fields
            start,end,request,actual,status,*detail = map(int, values)
            if v2:
                calls,total,peak,tiny = detail
            else:
                require(not detail, 'Wrong stream schema')
                calls,total,peak,tiny=1,end-start,end-start,int(operation=='R' and request<=4)
            require(reader and key in paths and label in KINDS and operation in ('O','R')
                    and 0 <= start <= end and 0 <= actual <= request, 'Bad resource row')
            require(calls>0 and 0<=tiny<=calls and 0<=peak<=total<=end-start
                    and total<=calls*peak and (end-start<=2*MS or calls==1), 'Invalid IO batch')
            events.append((reader, KINDS[label], paths[key], operation, start, end,
                           request, actual, status,calls,total,peak,tiny))
        else:
            raise ValueError('Unknown detail row')
    require(done == len(events), 'Incomplete resource events')
    require(lookup_size is None or seen==lookup_size, 'Incomplete query rows')
    require(set(worlds) == set(world_index) and worlds, 'Missing world rows')
    if v2:
        if extras or descendants:
            require(len(cells)==len(extras),'Missing cell breakdown')
            by_world, by_type = Counter(),Counter()
            for c,extra in zip(cells,extras):
                require((c['form_id'],c['cell_id'])==(extra['form_id'],extra['cell_id']) and
                        extra['nested_ns']<=c['ns'],'Inconsistent cell timings')
                c.update(extra)
                for name in ('calls','ns'):
                    by_world[c['form_id'],name]+=extra['nested_'+name]
            for desc in descendants:
                for name in ('calls','ns'):
                    by_type[desc['form_id'],name]+=desc[name]
            require(by_world==by_type,'Incomplete nested group totals')
        counted = Counter(r['form_id'] for r in cells)
        times = Counter()
        for cell in cells:
            times[cell['form_id']]+=cell['ns']
        totals = {c['form_id']:c for c in children if c['type']=='CELL' and c['stage']=='init'}
        require(set(totals)==set(counted) and all(c['calls']==counted[k] and
                    abs(times[k]/MS-c['ms'])<.001 for k,c in totals.items()),
                'Missing or inconsistent CELL timing')
    for w in worlds.values():
        w['child_ms'] = round(w.pop('child_ns')/MS,4)
        require(w['child_ms'] <= w['wall_ms']+0.001, 'Nested time counted twice')
    early = [r for r in events if r[4] >= left+margin and r[5] <= first]
    return dict(first_ns=first, tid=tid, pre_ms=round((first-left)/MS,4),cells=cells,descendants=descendants,
                input_to_first_reads=dr, input_to_first_bytes=db, input_events=done,
                input_calls=sum(e[9] for e in events), after_shader_calls=sum(e[9] for e in early),
                after_shader_events=len(early), reader_threads=len(readers),
                lookup_rows=lookup_size), worlds, children, early, queries


def summarize_queries(queries, selector):
    stats = defaultdict(Counter)
    for tid, path, a, b, hit in queries:
        s = stats[selector(tid,path)]
        s['queries'] += 1
        s['hits'] += hit
        s['ns'] += b-a
        s['peak'] = max(s['peak'],b-a)
    return sorted([dict(key=k, queries=v['queries'], hits=v['hits'], misses=v['queries']-v['hits'],
                        sum_ms=round(v['ns']/MS,4), peak_ms=round(v['peak']/MS,4))
                   for k,v in stats.items()], key=lambda r:-r['queries'])


def aggregate(events, key_fn):
    stats = defaultdict(Counter)
    files = defaultdict(set)
    for tid,kind,name,action,begin,end,want,got,status,n,total,peak,tiny in events:
        key = key_fn(kind,name)
        s = stats[key]
        files[key].add(name)
        s['read_calls' if action=='R' else 'open_calls'] += n
        s['errors'] += int(status != 0)*n
        s['tiny'] += tiny
        s['bytes'] += got
        s['ns'] += total
        s['peak_ns'] = max(s['peak_ns'],peak)
    rows = []
    for key,s in stats.items():
        rows.append(dict(key=key, files=len(files[key]), opens=s['open_calls'],
                         reads=s['read_calls'], errors=s['errors'], bytes=s['bytes'], tiny=s['tiny'],
                         sum_ms=round(s['ns']/MS,4), peak_ms=round(s['peak_ns']/MS,4)))
    return sorted(rows,key=lambda r:(-r['sum_ms'],-r['reads'],r['key']))


def write_csv(path, rows, headings):
    with path.open('w',encoding='utf-8-sig',newline='') as stream:
        writer = csv.DictWriter(stream,fieldnames=list(headings))
        writer.writeheader()
        for row in rows:
            writer.writerow({k:safe_cell(v) if isinstance(v,str) else v for k,v in row.items()})


def analyze_detail(folder, out, catalog):
    result, groups = run(folder)
    meta = result['trace_data']
    start = datetime.fromisoformat(result['begin'])
    left = nanos(start)-meta['epoch_ns']
    index = {r['form_id']:r for r in meta['worlds']}
    info,worlds,children,events,queries = decode(read(folder/'SkyrimLoadTrace.log'),left,
                                        2*MS+abs(meta['drift_ns']),index)
    require(set(index)==set(catalog) and len(index)==len(meta['worlds']), 'Catalog mismatch')
    require(info['tid']==meta['thread_ids'][meta['focus']] and
            any(a==0 and abs(info['pre_ms']-b)<5 for a,b in meta['gap_bounds_ms']),
            'First call mismatch')
    session = json.loads(read(folder/'session.json'))
    activity = segment(samples(folder.parent/'process.csv',session),
                       {k:str(v) for k,v in meta['thread_ids'].items()},
                       start,start+timedelta(milliseconds=info['pre_ms']))
    info['process_sample'] = activity
    pulse = folder.parent/'pulse.csv'
    if pulse.exists():
        burst = concentration(samples(pulse, session),start,
                              start+timedelta(milliseconds=info['pre_ms']))
        lo = left+round(burst['start_s']*1000*MS)
        hi = left+round(burst['stop_s']*1000*MS)
        activity = [e for e in events if lo<=e[4] and e[5]<=hi]
        burst['stream_activity'] = aggregate(activity,lambda k,p:k+' '+Path(p).suffix.lower())
        if info['lookup_rows'] is not None:
            burst['path_activity'] = summarize_queries([q for q in queries if lo<=q[2]<hi],
                lambda tid,p:Path(p).suffix.lower() or '<no suffix>')
        info['read_concentration'] = burst
    for wid, w in worlds.items():
        w['editor_id'] = catalog[wid].get('editorid') or ''
    ranked = sorted(worlds.values(), key=lambda w:-w['wall_ms'])
    families = aggregate(events,lambda k,p:k)
    extensions = aggregate(events,lambda k,p:k+' '+(Path(p).suffix.lower() or '<no extension>'))
    files = aggregate(events,lambda k,p:k+' '+p)
    out.mkdir(exist_ok=True,parents=True)
    cells=sorted(info.pop('cells'),key=lambda c:-c['ns'])
    write_csv(out/'cells.csv',cells,cells[0] if cells else ('form_id','order','cell_id','persistent','ns','ms'))
    desc=info.pop('descendants')
    if desc:
        write_csv(out/'cell_children.csv',sorted(desc,key=lambda c:-c['ns']),desc[0])
    info['cell_count']=len(cells)
    require(('tkl.2-io' in session['usvfs']) == (info['lookup_rows'] is not None),
            'Lookup build and captured events disagree')
    if info['lookup_rows'] is not None:
        require(queries, 'No directory tree events in the selected window')
        by_path = summarize_queries(queries,lambda _,p:p or '<Data>')
        by_kind = summarize_queries(queries,lambda _,p:Path(p).suffix.lower() or '<no suffix>')
        by_thread = summarize_queries(queries,lambda tid,_:str(tid))
        for key, rows in [('queries',by_path),('query_types',by_kind),('query_threads',by_thread)]:
            write_csv(out/(key+'.csv'),rows,rows[0])
        info['lookup_summary'] = summarize_queries(queries,lambda *_:'all')[0]
        info['lookup_paths'] = len(by_path)
        info['max_thread_lookup_ms'] = max(r['sum_ms'] for r in by_thread)
    write_csv(out/'worlds.csv', ranked, ranked[0])
    write_csv(out/'children.csv', sorted(children,key=lambda r:-r['ms']),
              ('form_id','type','stage','calls','ms'))
    for name,table in [('files',files),('extensions',extensions)]:
        write_csv(out/(name+'.csv'),table,('key','files','opens','reads','errors','bytes','tiny','sum_ms','peak_ms'))
    data = dict(label=folder.name, seconds=result['seconds'], window=result['window'],
                cpu=result['cpu'], measurements=info, families=families, top_worlds=ranked[:4],
                trace=session['trace'], config=result['config'], devbench=result['devbench'],
                kid=result['kid'], detail_rows=len(groups['detail']), log_write_ms=meta['serialize_ms'])
    return result, data


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('folder',nargs='+',type=Path)
    parser.add_argument('--worlds',type=Path,required=True)
    parser.add_argument('--out',type=Path,required=True)
    args = parser.parse_args()
    source = json.loads(read(args.worlds))
    catalog = {r['runtime_formid'].upper():r for r in source['matches'] if r['type']=='Worldspace'}
    require(len(catalog)==source['total'] and not source['truncated'] and not source['capped'],
            'Incomplete houseCARL inventory')
    records, detail = [], []
    for folder in args.folder:
        rec, data = analyze_detail(folder, args.out/folder.name, catalog)
        records.append(rec)
        detail.append(data)
        print(folder.name, data['measurements'],data['families'],data['top_worlds'][0])
    report = dict(epoch=source['epoch'], summary=compare(records), runs=detail)
    (args.out/'breakdown.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf8')


if __name__=='__main__':
    main()
