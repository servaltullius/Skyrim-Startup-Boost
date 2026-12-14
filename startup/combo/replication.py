"""Independently compare both eight-run blocks. No game or mod directory reads."""
from datetime import datetime
from pathlib import Path
from statistics import mean,median
import sys

BASE=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(BASE))
from startup.combo.verify_unified import FAST,measures,check,store,load


def combine(baseline,unified,exclude=()):
    keep=[(a,b) for i,(a,b) in enumerate(zip(baseline,unified,strict=True)) if i not in exclude]
    a,b=([z[k] for z in keep] for k in (0,1))
    delta=[round(y-x,6) for x,y in keep]
    return dict(base=a,unified=b,pairs=delta,base_mean=round(mean(a),6),unified_mean=round(mean(b),6),
        base_median=round(median(a),6),unified_median=round(median(b),6),wins=sum(t<0 for t in delta),
        mean_change=round(mean(delta),6),median_change=round(median(delta),6))


def compare(first,second):
    for key in ('plugins','vfs','preparation'):
        check(first[key]==second[key],'different '+key)
    check(first['mapper']['inventory']==second['mapper']['inventory'],'inventory changed')
    check(first['meta']['source']==second['meta']['source'] and
          first['meta']['workers']==second['meta']['workers']==4,'different metadata')
    timing=[]
    prep=[]
    frames=[]
    latest=None
    fixed=first['runs'][0]
    def counts(row):
        return {project:{k:v for k,v in stats.items() if k!='fingerprint'}
                for project,stats in row['animations'].items()}
    fingerprints={p:set() for p in fixed['animations']}
    for doc in (first,second):
        restored=doc['restoration']
        check(restored['restored']['lease_released'] and restored['run_counter_delta']==8,'unfinished')
        items=doc['runs']
        check([r['unified']['fast'] for r in items]==FAST,'selection')
        check([r['mapper']['mode'] for r in items]==['CACHE']*2+['LOAD']*6,'generation')
        check(items[-1]['navigation']['indices']==[0,1,0] and items[-1]['save']['frames']>200,'save')
        frames.append(items[-1]['save']['frames'])
        for r in items:
            begin=datetime.fromisoformat(r['timestamps']['mo'])
            if latest:check(begin>latest,'overlap or duplicate')
            latest=datetime.fromisoformat(r['timestamps']['loading_closed'])
            check(begin<latest and abs((latest-begin).total_seconds()-r['seconds']['mo_to_loading_closed'])<.00002,
                  'time boundary')
            check(r['seconds']['mo_to_ready']>=r['seconds']['mo_to_loading_closed']-.00002,'early timer')
            check(r['metadata']['metadata']==fixed['metadata']['metadata'],'installed metadata changed')
            check(r['common']['skse_order_sha']==fixed['common']['skse_order_sha'],'changed load order')
            check(counts(r)==counts(fixed),'different animation counts')
            for p in fingerprints:fingerprints[p].add(r['animations'][p]['fingerprint'])
            check(not r['ties']['cumulative']['mismatches'],'animation order validation error')
            check(r['storage']['different']==0 and r['resolver']['mismatch']==0 and r['pixels']['image']['mismatch']==0,
                  'validation')
        prep.append([r['seconds']['mo_to_ready'] for r in items[:2]])
        timing.append(measures(items[2:]))
    results={}
    for phase in timing[0]:
        a,b=([v for t in timing for v in t[phase][k]] for k in ('base','unified'))
        results[phase]=dict(all_pairs=combine(a,b),without_first_pair=combine(a,b,[0]),
                            repeat_only=combine(a[3:],b[3:]))
    return dict(preparation=prep,save_frames=frames,phases=results,
                unique_animation_fingerprints={p:len(v) for p,v in fingerprints.items()})


if __name__=='__main__':
    main=BASE/'verification/unified'
    other=BASE/'verification/unifiedRepeat'
    obj=compare(load(main/'comparison.json'),load(other/'comparison.json'))
    store(main/'replication.json',obj)
    for phase in ('mo_to_ready','mo_to_game','game_to_input','input_to_data','data_to_menu'):
        r=obj['phases'][phase]
        print(phase,[(k,c['wins'],c['mean_change']) for k,c in r.items()])
