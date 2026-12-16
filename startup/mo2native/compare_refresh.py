"""Verify the same MO2 build in polling and completion-notification modes."""
import hashlib
from datetime import datetime
import json
from pathlib import Path
import re

from startup.usvfsOptional2p.audit import audit
from startup.usvfsOptional2p.compare import (
    FIELDS, KID, check_content, delivery_bounds, kid_input_order, kid_precedence,
    distribution, load, log, observe_run, read_run, require, verify_kid)
from startup.usvfsOptional2p.launcher_profile import analyze

RESULTS = Path('verification/mo2native')


def counters(raw, event):
    # MO2 refreshes again on exit. Native counters are process lifetime totals.
    raw, _ = raw.split('[RootBuilder] Generating root mod build data.')
    begin, = re.findall(r'REFRESH_BEGIN event=(\d+) entries=(\d+)', raw)
    duration, = re.findall(r'REFRESH_END us=(\d+)', raw)
    values = re.findall(r'REFRESH_TOTAL (\w+) calls=(\d+) us=(\d+)', raw)
    require(len(values)==6 and {k for k,_,_ in values}==
            {'modSlots','drain','opens','queries','closes','handles'}, 'Missing counters')
    data = {k:dict(calls=int(n), us=int(t)) for k,n,t in values}
    require(int(begin[0])==int(event) and int(begin[1])==data['modSlots']['calls']>0,
            'Refresh mode or population drift')
    require(data['drain']['calls']==1 and
            data['modSlots']['us']+data['drain']['us'] <= int(duration),
            'Serial time exceeds total')
    require(0 < data['closes']['calls'] <= data['opens']['calls'] <= data['queries']['calls'],
            'Unexpected directory operation counts')
    return dict(event=event, entries=int(begin[1]), elapsed_us=int(duration), **data)


def measure(root, tag, event, ids, graphics=False):
    folder = root/('opt2p1'+tag)
    p = folder/'B1'
    row = observe_run(folder, tag, factorial=True, graphics=graphics)
    counts = distribution(log(p,KID))
    high, = [n for key,n,total in counts.elements() if key.startswith('HighHeel [') and total==24607]
    try:
        verify_kid(row['live'], counts)
        gate = 'pass'
    except ValueError as error:
        if str(error) != 'Unknown KID distribution or index':
            raise
        gate = 'FAIL: '+str(error)
    trial = folder/'launcher'
    initial = load(trial/'initial.json')
    installed = load(trial/'B1-done.json')
    restored = load(trial/'restore-done.json')
    require(initial['original']==restored['done'] and
            initial['original']['sha']==ids['stock_sha256']==installed['prior'] and
            initial['trial']==installed['done']['sha']==restored['prior']==ids['built_sha256'],
            'Launcher identity or restoration mismatch')
    raw = (folder/'held'/hashlib.sha256(b'logs/mo_interface.log').hexdigest()).read_text('utf8')
    result = analyze(folder, row)
    if graphics:
        result['graphics'] = row['live']['graphics']
    result.update({k:row[k] for k in FIELDS}, refresh=counters(raw,event),
                  remaining=audit(folder)['remaining'], high_heel=high,
                  kid_gate=gate, kid_index=row['live']['index'],
                  order=kid_precedence(log(p,KID),high),
                  background_cores=row['background_cores'])
    return row, result, delivery_bounds(p)


def compare(root):
    ids = load(RESULTS/'refresh-build.json')
    series = ('C5','C6','C7','C8','C9','C10')
    runs, windows = {}, []
    ref = read_run(root/'opt2p1C1','C1',factorial=True)
    for tag in series:
        build = ids if tag in ('C5','C6') else load(RESULTS/'refresh-marker.json')
        graphics = tag in ('C9','C10')
        row, runs[tag], dispatch = measure(root, tag, tag=='C7' or graphics, build, graphics)
        require(row['world']==ref['world'] and row['restoration']==ref['restoration'],
                'World or baseline drift')
        check_content(ref['live'],row['live'])
        require(kid_input_order(log(root/('opt2p1'+tag)/'B1', KID))==
                kid_input_order(log(root/'opt2p1C1/B1', KID)), 'KID input drift')
        windows.append(dispatch)
        if graphics:
            for name in ('AsyncShaderStartup.dll','SkyrimStartupPixels.dll'):
                runs[tag].setdefault('extra_dispatch',{})[name] = dispatch.pop(name)
    require(all(len({runs[t]['refresh'][k]['calls'] for t in series})==1
                for k in ('modSlots','opens','queries','handles')),
            'Observed workload changed')
    require(all(w.keys()==windows[0].keys() for w in windows), 'Listener drift')
    top = sorted(windows[2], key=lambda n:windows[2][n]['observed_ms'], reverse=True)[:12]
    require(runs['C9']['graphics']==runs['C10']['graphics'], 'Graphics coverage drift')
    p = root/'opt2p1C10/B1'
    bg = load(p/'bgload-launch.json')
    end = datetime.fromisoformat(bg['time']).timestamp()
    samples = load(p/'system-load.json')
    # Select by midpoint. The independent one-second samples and the old
    # three-second process measurement have slightly different boundaries.
    overlap = [x for x in samples if end-bg['seconds'] <= x['start']+.5 < end]
    require(len(overlap)==3 and all(0<=x['total']<=100 for x in overlap)
            and all(.95<b['start']-a['start']<1.05 for a,b in zip(overlap,overlap[1:])),
            'CPU coverage drift')
    system = sum(x['total'] for x in overlap)*bg['logical_cores']/300
    preflight = dict(process_cores=bg['background_cores'], system_cores=round(system,3),
                     percent=[x['total'] for x in overlap], logical=bg['logical_cores'],
                     within_two_cores=system<=2)
    return dict(runs=runs, C10_preflight=preflight,
                delta_s={k:round(runs['C7'][k]-runs['C8'][k],6) for k in FIELDS},
                graphics_mean_s={k:round((runs['C9'][k]+runs['C10'][k])/2,6) for k in FIELDS},
                dispatch={n:dict(zip(series,[w[n] for w in windows])) for n in top})


if __name__ == '__main__':
    print(json.dumps(compare(Path('.local')), indent=2))
