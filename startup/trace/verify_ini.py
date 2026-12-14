"""Check optional, profile-trained missing-key predictions in the startup suite."""
import sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT/'startup'),str(ROOT/'startup/trace')]
from combo.compare import check, load, read
from ini_compare import parse, fingerprint
from records.verify import fields


def validate(rows, counters, mode, pid, original):
    x=counters
    check(x['pid']==pid and x['mode']==mode and mode in (0,1,2) and not x['different'],'INI prediction or PID')
    check(all(v>=0 for v in x.values()),'counter sign')
    calls=sum(r['calls'] for r in rows)
    skipped=sum(r['skipped'] for r in rows)
    check(all(not r['skipped'] or r['prefix']==5 for r in rows),'outside Data')
    check(all(r['skipped']<=r['numeric']-r['numeric_changes'] for r in rows),'changed numeric')
    check(0<=x['learned']<=calls and 0<=x['candidates']<=calls and
          x['candidates']==x['checked']+x['used'] and skipped==original+x['used'],'reuse count')
    if mode==0:
        check(not any(x[k] for k in ('profile','expanded','learned','candidates')),'training active')
    else:
        check(0<x['profile']<=sum(r['prefix']!=5 for r in rows) and
              x['expanded']<=sum(r['prefix']==5 for r in rows) and x['learned'] and x['candidates'],'no prediction')
        check(x['checked' if mode==1 else 'used']==x['candidates'],'partial coverage')
    return dict(metrics=x,fast=int(mode==2),calls=calls,skipped=skipped,
                data_us=sum(r['us'] for r in rows if r['prefix']==5),
                global_us=sum(r['us'] for r in rows if r['prefix']!=5))


def activity(path,mode):
    src=read(path/'SkyrimLoadTrace.log')
    pid=load(path/'arrival.json')['pid']
    baseline=ROOT/'.local'/'verifiedTrial'/'B3'
    ref=parse(read(baseline/'SkyrimLoadTrace.log'),load(baseline/'arrival.json')['pid'])
    rows=parse(src,pid)
    check(fingerprint(ref)==fingerprint(rows),'changed ordered setting input, output or return values')
    x=fields(src,'IniLearn1')
    result=validate(rows,x,mode,pid,sum(r['skipped'] for r in ref))
    result['signature']=fingerprint(rows)
    return result


if __name__=='__main__':
    print(activity(Path(sys.argv[1]),int(sys.argv[2])))
