"""Account for elapsed time exactly once across the complete launcher-to-ready interval."""
from datetime import datetime
from pathlib import Path
from statistics import mean
from math import isfinite
import argparse,json
STAGES=('launcher','game_input','before_listeners','listeners','remaining')
ROOT=Path(__file__).resolve().parents[2]


def require(value,reason):
    if not value:raise ValueError(reason)


def time_of(raw):
    t=datetime.fromisoformat(raw)
    require(t.tzinfo is not None,'timezone')
    return t.timestamp()


def segment(run,event):
    rows=event['rows']
    require(len(rows)==event['count']>0 and run['label']==event['label'],'different launch')
    for index,row in enumerate(rows):
        value=row['observed_ms']
        require(0<=value and 0<=row['min_ms']<=row['max_ms'] and isfinite(value),'invalid observation')
        if index:
            older=rows[index-1]
            require(abs((row['utc_ns']-older['utc_ns'])/1e6-older['observed_ms'])<0.001,'gap or overlap')
    wall=event['elapsed']
    require(abs(sum(r['observed_ms'] for r in rows)*.001-wall)<1e-5,'timeline')
    t=run['timestamps']
    start,game,inp,logger,menu,close=[time_of(t[k]) for k in ('mo','game','input','data','menu','loading_closed')]
    first=rows[0]['utc_ns']/1e9
    ready=run['seconds']['mo_to_ready']
    require(abs(close-start-run['seconds']['mo_to_loading_closed'])<.00001 and
            ready>=close-start-.00001,'ready')
    if 'dispatch_elapsed' in run['seconds']:
        require(abs(run['seconds']['dispatch_elapsed']-wall)<1e-5,'dispatch')
    else:
        require(run['label'] in ('A1','A2'),'missing separate timing')
    require(start<game<inp<first<=logger<=first+wall and first+wall<=menu+.02 and
            menu<=close+.002,'events out of order')
    sections=dict(zip(STAGES,(game-start,inp-game,first-inp,wall,ready-(first-start)-wall)))
    require(abs(ready-sum(sections.values()))<.000001 and min(sections.values())>=0,'total')
    sections.update(ready=ready,inside_before_data_marker=logger-first,
         outside_launcher_listeners=ready-(game-start)-wall)
    return {k:round(n,6) for k,n in sections.items()}


def group(path):
    def read(name):
        return json.loads((path/(name+'.json')).read_text('utf-8-sig'))
    doc=read('comparison')
    calls=read('dispatch')
    require(len(doc['runs'])==len(calls),'incomplete data')
    rows={r['label']:segment(r,e) for r,e in zip(doc['runs'],calls)}
    require(len(rows)==len(calls),'duplicate')
    return rows


def summarize(data,labels):
    chosen=[data[label] for label in labels]
    return {key:round(mean(x[key] for x in chosen),6) for key in chosen[0]}


def combine(directory,extra=()):
    data=group(directory/'referencePages')
    baseline=summarize(data,('A1','A2'))
    optimized=summarize(data,('B3','B4','B5'))
    net={k:round(baseline[k]-optimized[k],6) for k in optimized}
    other={}
    for run in extra:
        profile=group(directory/run)
        other[run]={'all':profile,
                    'control':summarize(profile,('B3','B6','B7')),
                    'changed':summarize(profile,('B4','B5','B8'))}
    return dict(segments=STAGES,paired=data,reference=baseline,current=optimized,gain=net,others=other)


if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('extra',nargs='*',choices=('shareddirs','formPages','sharedstrings','buffers'))
    p.add_argument('--out',type=Path,required=True)
    args=p.parse_args()
    doc=combine(ROOT/'verification',args.extra)
    args.out.parent.mkdir(parents=True,exist_ok=True)
    args.out.write_text(json.dumps(doc,indent=1)+'\n','utf8')
    for label in ('reference','current','gain'):print(label,doc[label])
