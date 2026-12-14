"""Validate MO2 metadata access and the actual values observed by MO2."""
import argparse
import json
import hashlib
from pathlib import Path
from statistics import mean
import sys
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'startup'))
from combo.compare import check,read,load
from combo.disk_report import report
from records.verify import store
from ties.verify import analyze
from schedule.verify_early import inspect as shared

ORDER=[1,0,1,1,0,0,1]


def trace(d,folder=None):
    pid=load(d/'session.json')['mo_pid']
    path=(folder or d.parent)/'state'/('mo-'+str(pid)+'.jsonl')
    lines=[json.loads(x) for x in read(path).splitlines() if x]
    check(all(x['pid']==pid for x in lines),'process identity')
    return lines


def activity(d,active,folder=None):
    folder=folder or d.parent
    lines=trace(d,folder)
    order=['init','about']+(['released'] if active else [])+['finished']
    check([x['event'] for x in lines]==order,'unexpected event list '+str(lines)[:300])
    init,about=lines[:2]
    end=lines[-1]
    check(int(init['active'])==active and end['code']==0,'mode or exit status')
    check(all(a['time']<=b['time'] for a,b in zip(lines,lines[1:])),'time order')
    check(about['executable'].lower()=='skse64_loader.exe','unexpected launcher')
    check(end['meta']['count']>0 and end['meta']==trace(d.parent/'B1',folder)[-1]['meta'],'different mod metadata')
    stats=lines[2]['stats'] if active else []
    val=dict(fast=active,qt=init['qt'],metadata=end['meta'],duration=about['time'],
             cleanup=round(lines[2]['time']-about['time'],6) if active else 0)
    if active:
        before=load(folder/'meta.json')
        check(len(stats)==before['workers'] and all(not x['expired'] and not x['errors'] for x in stats),
              'Qt diagnostics')
        check(all(s['lookups']+s['skipped']==s['seen'] for s in stats),'worker totals')
        lookups=sum(x['lookups'] for x in stats)
        check(0<lookups<=before['source']['files'],'unexpected metadata count')
        val.update(lookups=lookups,ready=max(x['ready'] for x in stats),complete=all(x['complete'] for x in stats))
    return val


def inspect(d,row):
    shared(d,row)
    check(row['early']['fast']==1,'thread assignment')
    proof=activity(d,ORDER[int(d.name[1:])-1])
    row['metadata']=proof
    row['seconds'].update(metadata_duration=proof['duration'],release=proof['cleanup'])


def verify(t,out):
    tags=[p.name for p in sorted(t.glob('B?')) if (p/'result.json').is_file()]
    check(len(tags) in (5,7) and tags==[f'B{i+1}' for i in range(len(tags))],'incomplete order')
    meta=load(t/'meta.json')
    check(hashlib.sha256((t/'held/StartupMetadata.py').read_bytes()).hexdigest()==meta['script'],'removed script')
    check(meta==load(t/'meta-after.json'),'physical metadata changed')
    out.mkdir(exist_ok=True,parents=True)
    analyze(t,out,tags,'metadata',inspect,('SkyrimStartupWait.dll','SkyrimStartupBulk.dll',
            'SkyrimStartupPlacement.dll','ActiveStartup.dll'),expected_modes=ORDER[:len(tags)])
    rows=load(out/'comparison.json')['runs'][1:]
    store(out/'source.json',meta)
    store(out/'drives.json',report(t))
    effect={}
    for k in ('mo_to_ready','mo_to_game','metadata_duration','release','mo_before_root',
              'game_to_input','input_to_data','data_to_menu'):
        a,b=([round(r['seconds'][k],6) for r in rows if r['metadata']['fast']==f] for f in (0,1))
        effect[k]=dict(base=a,prefetch=b,mean_change=round(mean(b)-mean(a),6))
    store(out/'effect.json',effect)
    print(effect['mo_to_ready'],effect['mo_to_game'],effect['metadata_duration'])


if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('path',type=Path)
    p.add_argument('mode',type=int,nargs='?')
    p.add_argument('--out',type=Path)
    args=p.parse_args()
    if args.out:verify(args.path,args.out)
    else:print(activity(args.path,args.mode))
