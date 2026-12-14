"""Verify the interrupted comparison without salvaging the contaminated pair."""
import json
from pathlib import Path
from startup.moactivity.verify import ROOT, check, load, store, healthy, sha, signature, observations, MODES
from startup.earlyviews.verify import time_record


def incident(t):
    state=load(t/'verified.json')
    check(state['lease_released'] and state['rootbuilder'] and not state['running']
          and state['control']==load(t/'before.json')['control'],'restore failed')
    healthy(load(t/'health-final.json'),6,state['checked'])
    check(load(t/'participant-before.json')==load(t/'participant-after.json') and
          load(t/'metadata/meta.json')==load(t/'metadata/meta-after.json'),'local inputs changed')
    rows=[]
    for i in range(6):
        d=t/f'B{i+1}'
        r=time_record(d)
        session=load(d/'session.json')
        pid=session['mo_pid']
        def lines(name):
            return [json.loads(l) for l in (t/'state'/f'{name}-{pid}.jsonl').read_text('utf8').splitlines()]
        record=lines('mo')
        events=lines('roots')
        # The two colliding launches used different modes and their event sets
        # are ordered. Do not invent a new reuse file or derive a speed delta.
        collision=i in (0,5)
        check(len(record)==(6 if collision else 3) and len(events)==(4 if collision else 2),'log size')
        offset=1 if i==5 else 0
        block=record[3*offset:3*offset+3]
        check([x['event'] for x in block]==['request','mapping','finished'] and
              block[1]['mode']==('CACHE' if i<2 else 'LOAD') and block[-1]['code']==0,'invalid log')
        obj=observations(events[2*offset:2*offset+2],MODES[i],pid)
        if i==0:expected=signature(obj)
        check(signature(obj)==expected,'Root changed')
        stored=load(t/'state'/f'reuse-{pid}.json')
        check(stored['mode']==('check' if i<2 or i==5 else 'use'),'unexpected reuse mode')
        rows.append(dict(label=d.name,pid=pid,kind=MODES[i],intervals=r['intervals'],
                    mapping=block[1]['seconds'],diagnostic_mode=stored['mode'],diagnostic_shared=collision,
                    observed=sum(x.get('fast_s',x.get('original_s',0)) for x in obj['events'])))
    check(len({r['pid'] for r in rows})==5 and rows[0]['pid']==rows[-1]['pid'],'not the recorded reuse')
    return dict(runs=rows,paired_effect=None,reason='diagnostic PID reuse',restored=state['controls_verified'],
                absent=state['test_files_absent'],incidents=[],participant_restored=True,unlocked=True)


if __name__=='__main__':
    results=incident(ROOT/'.local/rootPresenceTrial')
    store(ROOT/'verification/moactivity/interrupted.json',results)
    print([(r['label'],r['intervals']['ready'],r['mapping'])for r in results['runs']])
