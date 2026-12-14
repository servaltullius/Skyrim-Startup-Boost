"""Replay the local AE1170 startup trace. No process control or game file changes."""
import argparse
import csv
from datetime import datetime
import hashlib
import json
from pathlib import Path
import re
from statistics import median

from profile_start import analyze, read, event, required
from stages import stages
from mo2.compare import attached

ROOT = Path(__file__).resolve().parents[1]
TRIAL = ROOT / '.local' / 'crcTrial'
REPORT = ROOT / 'verification' / 'early'
CRC_SHA = 'DF787A65C7C9B32B0608E8AD0A134EBA520C60501CBA974FB03D32CA9E56D8BE'
KID_SHA = '1EEEF028D404BC1D0DF93DEEEE2400E8F4A3EDF5E3211DD0F1144D829443CF52'
ORIGINAL_VFS = '46A8E02B9CBD61467B7838EA742AD8D8BA048CBAF50F03CAF867665A20790CC1'


def expect(condition, message):
    if not condition:
        raise ValueError(message)


def stamp(log, pattern, game, last=False):
    items = [line for line in log.splitlines() if pattern in line]
    expect(items, 'Missing boundary '+pattern)
    return event(game, items[-1 if last else 0])


def get_events(folder, record):
    stamps = {k: datetime.fromisoformat(v) for k,v in record['timestamps'].items()}
    game = stamps['game']
    def log(stem):
        return read(folder/(stem+'.log'))
    fcl = log('FasterCellLookup')
    up = log('SkyrimUpscaler')
    cs = log('CommunityShaders')
    post = required(r'^.*Phase: kPostPostLoad\s+@.*', fcl)[0]
    timeline = {
        'game': game,
        'preload': stamp(log('EngineFixes'), ' PreLoad', game),
        'skse_fcl': stamps['skse_fcl'],
        'postpost': event(game, post),
        'd3d': stamp(up, 'Calling original D3D11CreateDeviceAndSwapChain', game),
        'proxy': stamp(up, 'created proxy SwapChain', game),
        'pbr': stamp(cs, 'loading PBR texture set configs', game),
        'input': stamps['input'],
        'shader_marker': stamp(cs,'BSShader::LoadShaders called on ',game,last=True),
        'cache': stamp(cs,'Saved disk cache info',game),
        'data': stamps['data'],
        'menu': stamps['menu'],
    }
    # Not all startup events occur on the same thread. Do not silently sort
    # if this graphics stack stops following the timing sequence under study.
    for a,b in zip(timeline,list(timeline)[1:]):
        expect(timeline[b]>=timeline[a], f'Unexpected phase sequence: {a}, {b}')
    threads = {
        'main':required(r'main thread id = (\d+)',log('skse64_loader'))[1],
        'cache_writer':required(r'^\[.*?\]\s*\[\s*(\d+)\s*\].*?Saved disk cache info',cs)[1]
    }
    expect(re.search(r'\[\s*'+threads['main']+r'\s*\].*Calling original D3D11CreateDeviceAndSwapChain',up),
           'D3D marker not on launcher main thread')
    return timeline, threads


def samples(path, session):
    born = datetime.fromisoformat(session['game']).timestamp()
    items = []
    with path.open(encoding='utf-8', newline='') as stream:
        for row in csv.DictReader(stream):
            if row['label']!=session['label'] or row['kind']!='SkyrimSE':
                continue
            expect(int(row['pid'])==session['game_pid'] and abs(float(row['born'])-born)<.05,
                   'Wrong process sample')
            items.append(dict(time=datetime.fromisoformat(row['time']),cpu=float(row['cpu']),
                kernel=float(row['kernel']),reads=int(row['read_count']),
                size=int(row['read_bytes']), threads=json.loads(row['thread_cpu'])))
    expect(items and all(a['time']<b['time'] for a,b in zip(items,items[1:])),
           'Missing or non-monotonic samples')
    return items


def segment(items, threads, begin, end):
    duration = (end-begin).total_seconds()
    result = dict(wall_s=round(duration, 3))
    if duration<.75:
        return result
    first,last = [min(items,key=lambda r: abs((r['time']-target).total_seconds()))
                  for target in (begin,end)]
    left = (first['time']-begin).total_seconds()
    right = (last['time']-end).total_seconds()
    # Probe only exposes the entitled PID once the current DevBench instance
    # has connected. Earlier periods have log timings but no process samples.
    if max(abs(left),abs(right))>.40 or first['time']>=last['time']:
        return result
    expect(all(last[k]>=first[k] for k in ('cpu','kernel','reads','size')), 'Counters reset')
    result.update(boundary_offsets_s=[round(left,3),round(right,3)],
                  cpu_s=round(last['cpu']-first['cpu'],3),
                  kernel_s=round(last['kernel']-first['kernel'],3),
                  reads=last['reads']-first['reads'],
                  read_mib=round((last['size']-first['size'])/2**20,2))
    cpu = {}
    for tid,value in last['threads'].items():
        if tid in first['threads'] and value>=first['threads'][tid]:
            cpu[tid] = value-first['threads'][tid]
    if cpu:
        result['top_continuous_thread_s'] = round(max(cpu.values()),3)
        for role,tid in threads.items():
            if tid in cpu:
                result[role+'_s'] = round(cpu[tid],3)
    return result


def check_crc(folder, record):
    meta = record['session']
    skse = read(folder/'skse64.log')
    for name in ('FasterCellLookup','FastDecompressSkyrim','EngineFixes','po3_KeywordItemDistributor','devbench'):
        expect(re.search(r'^plugin '+name+r'\.dll .*loaded correctly',skse,re.M|re.I), name+' missing')
    loaded = bool(re.search(r'^plugin SkyrimFastCRC\.dll .*loaded correctly',skse,re.M|re.I))
    path = folder/'SkyrimFastCRC.log'
    if meta['crc']=='absent':
        expect(not loaded and not path.exists() and not meta['crc_benchmark'],'CRC in baseline')
        return {'loaded':False}
    expect(meta['crc']==CRC_SHA and loaded and path.is_file(), 'Wrong or missing CRC')
    data = read(path)
    expect('32-bit disabled (opt-in)' in data and '64-bit active, ID=68221' in data and
           'DataLoaded: entry checks, 32-bit=false, 64-bit=true' in data, 'CRC not active at data load')
    outcome = dict(loaded=True, data_checked=True)
    if 'save' in record['devbench']:
        expect('PostLoadGame: entry checks, 32-bit=false, 64-bit=true' in data, 'CRC missing after save')
        outcome['save_checked']=True
    if meta['crc_benchmark']:
        for key in ('independent','dependent'):
            m=required('64-bit '+key+r' keys median ns/call, original=([\d.]+), patched=([\d.]+), ratio=([\d.]+)x', data)
            outcome[key] = dict(original_ns=float(m[1]),trial_ns=float(m[2]),speedup=float(m[3]))
    return outcome


def plugin_inventory(log):
    """Compare the successfully loaded names and versions, ignoring assigned handles."""
    matches=re.findall(r'^plugin (.+?\.dll) (.*?) loaded correctly',log,re.M|re.I)
    enabled=sorted((name.casefold(),version) for name,version in matches
                   if name.casefold()!='skyrimfastcrc.dll')
    expect(enabled and len({name for name,_ in enabled})==len(enabled),'Invalid SKSE inventory')
    return dict(count=len(enabled),digest=hashlib.sha256(json.dumps(enabled).encode()).hexdigest())


def report(folder):
    run = analyze(folder)
    meta = run['session']
    expect(meta['label']==folder.name and meta['kid']==KID_SHA,
           'Unexpected launch or control binaries')
    stock = meta['usvfs_hash']==ORIGINAL_VFS
    if not stock:
        expected=json.loads(read(ROOT/'verification/lookup/package.json'))['x64']
        expect(meta['usvfs_hash']==expected,'Wrong lookup build')
    expect(meta['usvfs']=='0.5.7.2-pr99-alpha.9'+('' if stock else '-tkl.2'),
           'Wrong USVFS version')
    log=read(folder/'usvfs.log')
    expect(attached(log,meta['mo_pid'])==(1, (4 if stock else 256)*2**20),
           'Wrong allocation')
    nodes,capacity=attached(log,meta['game_pid'])
    expect(capacity==256*2**20 and run['usvfs_tree']['growth_steps']==(6 if stock else 0),
           'Unexpected growth pattern')
    expect(run['devbench']['menu']['main'] and run['kid_mode']=='index' and
           run['kid_ini']>0 and run['kid_rows']>0,'Missing KID results or no menu')
    data,threads = get_events(folder,run)
    rows = samples(folder.parent/'process.csv',meta)
    spans = list(zip(data,list(data)[1:]))+[
        ('postpost','input'),('input','data'),('game','data'),('game','menu'),('input','cache')]
    values = {a+'_to_'+b:segment(rows,threads,data[a],data[b]) for a,b in spans}
    crc=check_crc(folder,run)
    expect(not (stock and crc['loaded']), 'Unexpected control variant')
    loaded=plugin_inventory(read(folder/'skse64.log'))
    return dict(label=folder.name, crc=crc, timing=values, nodes_at_game=nodes,
                unchanged_plugins=loaded,
                variant='original' if stock else ('lookup_crc' if crc['loaded'] else 'lookup'),
                mo_to_game=run['seconds']['mo_to_game'],
                mappings_to_game=run['seconds']['mappings_to_game'],
                clock={k:v.isoformat() for k,v in data.items()},
                plugin_timings=stages(folder)['oar'], cpu=run['system_cpu'],
                kid=run['kid_totals_sha256'],menu=run['devbench']['menu'],
                starting_mo_to_menu=run['seconds']['mo_to_menu'],
                save_s=run['seconds'].get('save_pre_to_post'))


def comparison(records):
    expect(len({r['label'] for r in records})==len(records) and
           len({r['clock']['game'] for r in records})==len(records),'Duplicate run')
    expect(len([r for r in records if 'independent' in r['crc']])==1,'One benchmark required')
    result={}
    for group in ('original','lookup','lookup_crc'):
        trials=[r for r in records if r['variant']==group and
                'independent' not in r['crc']]
        expect(len(trials)>=2, 'Insufficient launches')
        summary={'count':len(trials)}
        for stage in trials[0]['timing']:
            summary[stage] = {}
            for field in ('wall_s','cpu_s','kernel_s','reads','read_mib','main_s','cache_writer_s'):
                numbers=[r['timing'][stage][field] for r in trials if field in r['timing'][stage]]
                if len(numbers)==len(trials):
                    summary[stage][field]=round(median(numbers),4)
        summary['mo_to_menu']=round(median(t['starting_mo_to_menu'] for t in trials),4)
        for key in ('mo_to_game','mappings_to_game'):
            summary[key]=round(median(t[key] for t in trials),4)
        result[group]=summary
    return result


def paired(folders):
    sessions=[analyze(path) for path in folders]
    for key in ('modlist','plugins_idle','profile','mo2','kid'):
        expect(len({s['session'][key] for s in sessions})==1,'Changed '+key)
    expect(len({(s['kid_ini'],s['kid_rows']) for s in sessions})==1,'Changed KID inputs or rows')
    # Compare this profile against its own controls, matching KID dependency order.
    # Prior controls may document a second legitimate ordering, but never use a
    # historical result to override a mismatch in this experiment.
    def order(item):
        return tuple(sorted(item['kid_order']['ordinal'],key=item['kid_order']['ordinal'].get))
    controls={}
    for s in sessions:
        if s['session']['usvfs_hash']==ORIGINAL_VFS and s['session']['crc']=='absent':
            controls.setdefault(order(s),set()).add(s['kid_totals_sha256'])
    expect(controls and all(len(v)==1 for v in controls.values()), 'Inconsistent controls')
    historic={}
    for path in (ROOT/'verification/startup').glob('index*.json'):
        old=json.loads(read(path))
        if all(old['session'][k]==sessions[0]['session'][k] for k in ('profile','plugins_idle','kid')) and (
                old['kid_ini'],old['kid_rows'])==(sessions[0]['kid_ini'],sessions[0]['kid_rows']):
            historic.setdefault(order(old),set()).add(old['kid_totals_sha256'])
    sources={}
    for s in sessions:
        same_order=order(s) in controls
        known=(controls if same_order else historic).get(order(s),set())
        expect(known=={s['kid_totals_sha256']},'Unexpected KID result or no comparable order')
        sources[s['session']['label']]='current' if same_order else 'historical'
    records=[report(path) for path in folders]
    expect(len({r['unchanged_plugins']['digest'] for r in records})==1,
           'Loaded plugin set or versions changed')
    # Ignore the extra DLL and opt-in benchmark file only for this count.
    counts={r['nodes_at_game'] - int(r['crc']['loaded']) -
            int('independent' in r['crc']) for r in records}
    expect(len(counts)==1,'Unexplained difference in tree sizes at game attach')
    expect(any(r['crc'].get('save_checked') for r in records) and
           any(not r['crc']['loaded'] and r['save_s'] is not None for r in records),
           'Both save checks required')
    return dict(medians=comparison(records),keyword_control=sources,trials=records)


if __name__=='__main__':
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('labels',nargs='+')
    args=cli.parse_args()
    folders=[TRIAL/label for label in args.labels]
    result=report(folders[0]) if len(folders)==1 else paired(folders)
    if len(folders)>1:
        (REPORT/'comparison.json').write_text(json.dumps(result,indent=2)+'\n',encoding='utf8')
    print(json.dumps(result.get('medians',result), indent=2))
