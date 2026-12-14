"""Verify the projected ties against actual pointer ranks, then compare redeliveries."""
from pathlib import Path
from statistics import mean
import re
import sys
root=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(root/"startup"))
from records.verify import fields,record,compare_record,detail,store
from combo.compare import check,read,load
from combo.full import verify_restore, delivery

def ties(d):
    log=read(d/"OpenAnimationReplacer.log")
    tid=load(d/"arrival.json")["tid"]
    # Save loading can add animation projects on worker threads after the menu.
    # Validate every trace. Attribute startup timings only to the data loader.
    entries=log.splitlines()
    traces=[fields(line,"OART1") for line in entries if "] OART1 " in line]
    loader=re.compile(r"^\[[^\]]+\] \[\s*"+str(tid)+r"\s*\]")
    log="\n".join(line for line in entries if loader.match(line))
    logs=[fields(line,"OART1") for line in log.splitlines() if "] OART1 " in line]
    ms=[int(x) for x in re.findall(r"Updating animations in submods: (\d+)ms",log)]
    check(logs and len(logs)==len(ms),'missing order trace')
    x=logs[-1]
    check(all(not r['mismatches'] and r['fast']==x['fast'] for r in traces),'different position')
    check(x['ties']==x['fixed']+x['cycles'] and not x['fallback'],'unmatched ties')
    check(0<x['audited']<=x['positions'] if x['fast'] else x['audited']==x['positions'],'audit coverage')
    check(len(traces)==len(logs) or (d/'save.json').exists(),"unexpected non-loader trace")
    result=dict(cumulative=x,update_ms=ms,both_ms=sum(ms),stages=logs)
    if len(traces)!=len(logs):
        result.update(additional=len(traces)-len(logs),final_trace=traces[-1])
    return result


def analyze(t,out,tags,audit_flag='ties',extra=None,diagnostics=(),*,expected_modes=None,vfs_by_tag=None):
    ref=load(root/"verification/prescan/comparison.json")['runs'][1]
    runs=detail(t,tags,diagnostics,vfs_by_tag=vfs_by_tag)
    diagnostic=[]
    for name,row in zip(tags,runs):
        path=t/name
        row["records"]=record(path)
        compare_record(ref['records'],row['records'])
        row['ties']=ties(path)
        if extra:
            extra(path,row)
        x=row['ties']['cumulative']
        for k in ('ties','predicted','positions','fixed','cycles'):
            check(x[k]==runs[0]['ties']['cumulative'][k],'tie coverage changed')
        d=delivery(path)
        row['listeners_ms']={entry['plugin']:round(entry['observed_ms'],4) for entry in d['rows']}
        diagnostic.append(d)
    def fast(r):
        return r['ties']['cumulative']['fast'] if audit_flag=='ties' else r[audit_flag]['fast']
    if expected_modes is not None:
        check([fast(r) for r in runs]==list(expected_modes),'experiment order')
    elif len(runs)==4:
        check([fast(r) for r in runs]==[0,1,0,1],'expected audit/fast/audit/fast')
    warm=runs[1:]
    by_mode={}
    for flag,key in ((0,'audit'),(1,'accel')):
        use=[r for r in warm if fast(r)==flag]
        if not use:
            continue
        stats={k:mean(r['seconds'][k] for r in use) for k in ('mo_to_menu','mo_to_ready','mo_to_game','game_to_input','input_to_data','data_to_menu')}
        stats['oar_ms']=mean(r['listeners_ms']['OpenAnimationReplacer.dll'] for r in use)
        stats['update_ms']=mean(r['ties']['both_ms'] for r in use)
        by_mode[key]=stats
    print(by_mode)
    before=load(t/'before.json')
    store(out/'comparison.json',dict(runs=runs,warm=by_mode,restoration=verify_restore(t),
          plugins=before['plugins'],vfs={k:v['sha'] for k,v in before['B'].items()}))
    store(out/'dispatch.json',diagnostic)


if __name__=='__main__':
    analyze(root/'.local/tiesTrial', root/'verification/ties', ('B1','B2','B3','B4'))
