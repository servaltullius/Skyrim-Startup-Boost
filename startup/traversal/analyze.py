"""Inspect nested timing counters and correlate with the SKSE directory digest."""
import re
import sys
from pathlib import Path

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'startup'))
from pixels.verify import check_one
from combo.compare import check, load, read
from combo.full import save_json
from scan.summary import parse, totals, timings

KEYS=('open_dir open_other inner_open create_dir create_other listing close_file '
      'first_file regular_open mapped_open folder_snapshot ready_stat disabled_stat '
      'synthesized read_record expired no_layout bad_stat dirty_target').split()


def costs(text, pid, tid):
    matches=re.findall(r'\bSTARTUPCOST1 ([^\r\n]+)',text)
    check(len(matches)==1,'missing or duplicate counters')
    process,thread,elapsed,*fields=matches[0].split()
    check((int(process),int(thread))==(pid,tid),'wrong process or thread')
    check(int(elapsed)>0 and len(fields)==len(KEYS),'invalid shape')
    out={}
    for key, field in zip(KEYS,fields,strict=True):
        n,ns,high=map(int,field.split(','))
        check(n>=0 and ns>=high>=0 and ns<=int(elapsed) and (n or not ns),'invalid counter')
        out[key]=dict(n=n,ms=round(ns/1e6,6),max_ms=round(high/1e6,6))
    check(out['folder_snapshot']['n']==out['ready_stat']['n']+out['disabled_stat']['n'],'snapshot mismatch')
    check(out['read_record']['n']==sum(out[k]['n'] for k in KEYS[-4:]),'fallback mismatch')
    return dict(ms=int(elapsed)/1e6,counters=out)


def extract(d,mode=17):
    meta=load(d/'arrival.json')
    # DataLoaded can be dispatched by a worker. The menu event identifies the UI thread.
    matches=re.findall(r'\[(\d+) *\] \[I\] Event of Menu: Main Menu is Opened',read(d/'zzzz_TypeMode.log'))
    check(len(matches)==1,'missing or duplicate UI thread')
    pid,tid=meta['pid'],int(matches[0])
    out=costs(read(d/'usvfs.log'),pid,tid)
    _,groups=parse(read(d/'SkyrimLoadTrace.log'),pid,tid,modes=(mode,))
    check(not any(g['failures'] for g in groups.values()),'directory error')
    out['folders']=groups
    out['assets']=totals(groups)
    out['timings']=timings(out['assets'])
    return out


def brief(out):
    for name, row in out['counters'].items():
        print(f"{name:18} {row['n']:>8} {row['ms']:>9.2f} ms  max {row['max_ms']:.3f}")
    print(out['timings'])
    print({k:v for k,v in out['assets'].items() if not k.endswith('Ns')})


if __name__=='__main__':
    t=ROOT/'.local/traversalTrial'
    out=ROOT/'verification/traversal'
    runs=[]
    for d in sorted(t.glob('B[1-9]')):
        data=extract(d)
        brief(data)
        run=check_one(t,d.name,'fast')
        print(d.name,run['seconds']['mo_to_ready'])
        runs.append(dict(details=run,observations=data))
    check(runs,'no trials')
    save_json(out/'counter.json',dict(runs=runs))
