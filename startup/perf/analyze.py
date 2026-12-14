"""Startup statistical samples by phase, thread and function, not wall-clock seconds."""
from collections import Counter
from pathlib import Path
import json
import sys
import re

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'startup'))
from early import expect, read, get_events, analyze

TRIAL=ROOT/'.local/perfTrial'
OUT=ROOT/'verification/perf'


def parse(text,pid):
    expect(text.count('PERF1\t')==1,'Missing profile')
    rows=text.split('PERF1\t')[1].splitlines()
    process,n=map(int,rows[0].split('\t'))
    expect(process==pid and n>0, 'Wrong PID or sample count')
    bins={}
    for row in rows[1:]:
        fields=row.split('\t')
        if fields[0]=='ENDPERF':
            expect(len(bins)==int(fields[1]) and 0<sum(bins.values())<=n,'Incomplete profile')
            return bins,n
        stage,epoch,tid,module,addr,count=fields
        key=(int(stage),int(epoch),int(tid),module,int(addr))
        expect(key not in bins and key[0] in (0,1,2) and min(key[:3])>=0 and int(count)>0,
               'Bad profile entry')
        bins[key]=int(count)
    raise ValueError('Incomplete sample data')


def report(d):
    rec=analyze(d)
    meta=rec['session']
    events,threads=get_events(d,rec)
    bins,count=parse(read(d/'SkyrimStartupProfile.log'),meta['game_pid'])
    expect('menu' in rec['devbench'] and meta['prof']!='absent','Unverified run')
    result=dict(samples=count,identified=sum(bins.values()),threads=threads,stages=[])
    for i in range(3):
        whos=Counter()
        for (stage,epoch,tid,module,func),n in bins.items():
            if stage==i:
                whos[tid]+=n
        top=[]
        for tid,total in whos.most_common(5):
            functions=Counter()
            modules=Counter()
            for (stage,epoch,t,module,func),n in bins.items():
                if stage==i and tid==t:
                    functions[(module,func)]+=n
                    modules[module]+=n
            top.append(dict(thread=tid,count=total,modules=modules.most_common(12),
                            functions=[(mod,hex(f),n) for (mod,f),n in functions.most_common(38)]))
        result['stages'].append(top)
    return result


if __name__=='__main__':
    obj=report(TRIAL/'profile1')
    (OUT/'samples.json').write_text(json.dumps(obj,indent=2)+'\n',encoding='utf-8')
    print(obj['threads'],obj['samples'],obj['identified'])
    for i,rows in enumerate(obj['stages']):
        for row in rows[:3]:
            print(i,row['thread'], row['count'],row['modules'][:4],row['functions'][:7])
