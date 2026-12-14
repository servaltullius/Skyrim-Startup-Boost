"""Summarize work during launcher startup, DLL initialization and game load.
Only count samples that belong to one of the two verified launch stamps.
"""
import sys, json, gzip, re, shutil
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile
from datetime import datetime
from collections import Counter, defaultdict
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'startup'))
from stacks.extract import write_trace
from combo.compare import load,read,check
from records.verify import store


def time(s):
    return datetime.fromisoformat(s).timestamp()


def validate_launch(path):
    s=load(path/'session.json')
    c=load(path/'collector.json')
    check(c['complete'] and c['bytes']==(path/'cpu.diagsession').stat().st_size and
          s['mo']==c['mo'] and s['mo_pid']==c['mo_pid'] and s['game']==c['stamp'] and
          s['game_pid']==c['pid'],'wrong launch')
    check(time(c['mo'])<=time(c['start'])<=time(c['began'])<time(c['stamp'])<=
          time(c['added'])<time(c['end'])<=time(c['flushed']),'late collection')
    return s


def extract(path):
    s=validate_launch(path)
    with TemporaryDirectory(dir=path) as temp, ZipFile(path/'cpu.diagsession') as archive:
        entries=[e for e in archive.infolist() if e.filename.endswith('/sc.user_aux.etl')]
        check(len(entries)==1 and 0<entries[0].file_size<(8<<30),'trace format')
        etl=Path(temp)/'input.etl'
        with archive.open(entries[0]) as src,etl.open('xb') as dst:
            shutil.copyfileobj(src,dst,1024*1024)
        for name,pid,leaf in (('launcher',s['mo_pid'],'ModOrganizer.exe'),('game',s['game_pid'],'SkyrimSE.exe')):
            out=path/(name+'.tsv.gz')
            if out.exists():raise ValueError('existing trace')
            write_trace(etl,pid,leaf,out,split_cpu=True)


def region(path,trace,pid,groups,main=None):
    phases=defaultdict(lambda:dict(top=Counter(),inclusive=Counter(),tids=Counter(),hot=Counter(),cpu=Counter()))
    with gzip.open(path/(trace+'.tsv.gz'),'rt',encoding='utf8') as f:
        head=json.loads(next(f))
        check(head['pid']==pid,'trace identity')
        mods=[n.lower() for n in head['modules']]
        start=time(head['start'])
        for line in f:
            stamp,tid,*extra,record=line.split('\t')
            check(len(extra) <= 1,'bad processor field')
            when=start+int(stamp)/1e6
            label=next((label for label,lo,hi in groups if lo<=when<hi),None)
            if not label:continue
            stack=[(mods[int(i)],int(addr,16)) for i,addr in (r.split(':') for r in record.split())]
            if not stack:continue
            if main is not None and int(tid)!=main:label+='-other'
            reg=phases[label]
            reg['first']=min(reg.get('first',when),when)
            reg['last']=max(reg.get('last',when),when)
            reg['top'][stack[0][0]]+=1
            reg['tids'][int(tid)]+=1
            if extra:reg['cpu'][int(extra[0])]+=1
            reg['inclusive'].update({x[0] for x in stack})
            reg['hot'][stack[0][0]+'+'+hex(stack[0][1])]+=1
    out={}
    for name,lo,hi in groups:
        for label in (name,name+'-other'):
            if label not in phases:continue
            reg=phases[label]
            out[label]=dict(whole_seconds=round(hi-lo,6),unobserved=round(max(0,min(start,hi)-lo),6),
                            until_first_sample=round(reg['first']-lo,6),
                            after_last_sample=round(hi-reg['last'],6),
                            busiest_thread=reg['tids'].most_common(1)[0][1],
                            cpu=reg['cpu'].most_common(),
                            samples=sum(reg['top'].values()),top=reg['top'].most_common(30),
                            inclusive=reg['inclusive'].most_common(30),threads=len(reg['tids']),
                            hot=reg['hot'].most_common(35))
    return out


def analyze(path):
    s=validate_launch(path)
    ts=load(path/'result.json')['timestamps']
    mo,game=map(time,(s['mo'],s['game']))
    skse,inp,data,menu=map(lambda t:time(ts[t]),('skse_fcl','input','data','menu'))
    owner=int(re.search(r'(?m)^\[.+?\]\s+\[\s*(\d+)\s*\].+SkyrimLoadTrace',read(path/'SkyrimLoadTrace.log'))[1])
    groups=[('game_to_skse_fcl',game,skse),('skse_fcl_to_input',skse,inp)]
    r=region(path,'launcher',s['mo_pid'],[('mo_to_game',mo,game)])
    r.update(region(path,'game',s['game_pid'],groups,owner))
    loader=load(path/'arrival.json')['tid']
    r.update(region(path,'game',s['game_pid'],[('data',inp,data),('menu',data,menu)],loader))
    for stage in ['mo_to_game','game_to_skse_fcl','skse_fcl_to_input','data','menu']:
        check(stage in r and r[stage]['samples']>0,'incomplete phase '+stage)
    return r


if __name__=='__main__':
    p=Path(sys.argv[1])
    if len(sys.argv)==2:extract(p)
    result=analyze(p)
    store(p/'cpu-summary.json',result)
    for k,g in result.items():
        print(k,g['samples'],g['top'][:3])
