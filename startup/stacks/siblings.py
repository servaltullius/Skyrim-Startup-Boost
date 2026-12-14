"""Compare paired logical processors during the previous three placement phases."""
import argparse
from datetime import datetime, timedelta
from pathlib import Path
import sys,re
from statistics import mean
ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT/'startup'),str(ROOT)]
from combo.compare import load,read,check
from records.verify import store
from schedule.verify_early import activity as early
from schedule.verify_placement import activity as placement


def summary(data,cpu,begin,end):
    cores=data['cores']
    check(begin<end and 0<=cpu<len(cores),'phase')
    neighbors=[i for i,c in enumerate(cores) if c==cores[cpu] and i!=cpu]
    others=[i for i,c in enumerate(cores) if c!=cores[cpu]]
    check(len(neighbors)==1 and others,'requires paired processors')
    peer=neighbors[0]
    samples=[]
    last=0
    for a,b,row in data['samples']:
        check(a>=last and 0<b-a<2 and len(row)==len(cores) and all(0<=v<=100 for v in row),
              'CPU capture')
        if begin<=a and b<=end:samples.append((b-a,row))
        last=b
    seconds=sum(t for t,row in samples)
    check(seconds>0 and seconds>0.6*(end-begin),'short capture')
    activity=[sum(t*row[i] for t,row in samples)/seconds for i in range(len(cores))]
    return dict(cpu=cpu,sibling=peer,measurements=len(samples),sample_time=round(seconds,3),
                selected_percent=round(activity[cpu],2),sibling_percent=round(activity[peer],2),
                others_percent=round(mean(activity[i] for i in others),2))


def stamp(text,key,game):
    ms=re.findall(r'(?m)^\[(\d\d:\d\d:\d\d\.\d+)\][^\n]*?\b'+key+r'\b',text)
    check(len(ms)==1,'missing phase or duplicate')
    ref=datetime.fromisoformat(game)
    value=datetime.combine(ref.date(),datetime.strptime(ms[0],'%H:%M:%S.%f').time(),ref.tzinfo)
    if value<ref:value+=timedelta(days=1)
    check(0<=(value-ref).total_seconds()<300,'phase day')
    return value.timestamp()


def calculate(folder):
    ticks=load(folder/'percpu.json')
    ts=load(folder/'result.json')['timestamps']
    e=early(folder)
    p=placement(folder)
    main,loader=p['main'],p['worker']
    check(e['fast']==p['fast']==1,'inactive placement')
    game=ts['game']
    early_end=stamp(read(folder/'ActiveStartup.log'),'EarlyPlace1',game)
    log=read(folder/'SkyrimStartupPlacement.log')
    graphics_end=stamp(log,'Schedule0',game)
    load_begin=stamp(log,'Schedule1',game)-loader['wall']/1e6
    load_end=load_begin+loader['life']/1e6
    check(datetime.fromisoformat(game).timestamp()<early_end<graphics_end<load_begin<load_end and
          load_end<=datetime.fromisoformat(ts['menu']).timestamp()+.2,'phase order')
    return dict(pid=e['pid'],cores=ticks['cores'],
                early=summary(ticks,e['choice'],early_end-e['us']/1e6,early_end),
                graphics=summary(ticks,main['first'],graphics_end-main['us']/1e6,graphics_end),
                data=summary(ticks,main['second'],load_begin,load_end))


if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('folder',type=Path)
    p.add_argument('json',type=Path)
    args=p.parse_args()
    data={label:calculate(args.folder/label) for label in ('B6','B7')}
    store(args.json,data)
    for k,d in data.items():
        print(k,[(j,d[j]['selected_percent'],d[j]['sibling_percent'],d[j]['others_percent'])
                 for j in ('early','graphics','data')])
