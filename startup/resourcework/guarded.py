"""Direct launches without the separate Qt metadata reader. Validate Windows events."""
from pathlib import Path
from datetime import datetime
import argparse,sys
ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/'startup'),str(ROOT/'startup/trace')]
from resourcework import direct as prior
from resourcework.direct import AUDIT, TAGS, profile, check, load, store, sha
from meta.verify import trace
from startup.shareddirs.key_parts import script as traced, FIELDS

OBSERVE_METADATA=True


def healthy(doc, runs, last):
    check(doc['sessions']==runs and doc['processes']==2*runs and
          doc['incidents']==[] and datetime.fromisoformat(doc['checked'])>datetime.fromisoformat(last),
          'Windows event coverage or application failure')


def validate_reader(events):
    check([r['event'] for r in events]==['init','about','finished'] and events[0]['active'] is False and
          events[-1]['code']==0 and events[-1]['meta']['count']>0, 'unexpected metadata warmup')


def disabled(t):
    flag=t/'metadata/state/disabled'
    check(flag.is_file() and not flag.is_symlink() and sha(flag)==sha(t/'mode-fast'),'missing disabled setting')


def event(t, tag):
    last=load(t/tag/'result.json')['timestamps']['loading_closed']
    healthy(load(t/('health-'+tag+'.json')),1,last)


def payload(t,base):
    disabled(t)
    proof=prior.payload(t,base,mapper=traced)
    return dict(proof,metadata_reader=False)


def features(d):
    disabled(d.parent)
    validate_reader(trace(d,d.parent/'metadata'))
    return prior.features(d)


def one(t,tag):
    event(t,tag)
    prior.previous.one(t,tag,audited=AUDIT,observe_metadata=True)
    if tag in TAGS:
        disabled(t)
        validate_reader(trace(t/tag,t/'metadata'))
    print(tag,prior.clients(t/tag)['mode'],'event check passed')


def verify(t,out):
    tags=['A1',*TAGS,'A2']
    for tag in tags:
        event(t,tag)
    health=load(t/'health-final.json')
    healthy(health,len(tags),load(t/'verified.json')['checked'])
    prior.verify(t,out,suite=sys.modules[__name__])
    record=load(out/'comparison.json')
    check(record['package']['metadata_reader'] is False and
          all(r['metadata']['fast']==0 and r['metadata']['cleanup']==0
              and 'lookups' not in r['metadata'] for r in record['runs'][1:-1]),'reader activity')
    parts=[r['shared']['parts'] for r in record['runs'][1:-1]]
    import re
    check(set(parts[0])==set(FIELDS) and all(re.fullmatch('[a-f0-9]{64}',v) for v in parts[0].values())
          and all(p==parts[0] for p in parts[1:]),'inconsistent inputs')
    record['health']=health
    store(out/'comparison.json',record)


if __name__=='__main__':
    cli=argparse.ArgumentParser()
    cli.add_argument('trial',type=Path)
    action=cli.add_mutually_exclusive_group(required=True)
    action.add_argument('--run',choices=['A1','A2',*TAGS])
    action.add_argument('--out',type=Path)
    args=cli.parse_args()
    if args.run:one(args.trial,args.run)
    else:verify(args.trial,args.out)
