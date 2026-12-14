"""Preserve an incomplete CPU placement run. Do not produce treatment averages."""
import argparse
from datetime import datetime
from collections import Counter
from pathlib import Path
import gzip,json,re,sys
ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT/'startup'),str(ROOT/'startup/trace'),str(ROOT)]
from schedule.verify_phases import analyze,inspect,BUILDS,ORDER,load,read,check,store,fields
from stacks.report import Functions,checksum,GAME_SHA


def evidence(doc, main):
    sample=doc[str(main)]
    seq=sample['nodes']
    check(sample['cycle'] and len(seq)==5,'no closed wait chain')
    check([x[:2] for x in seq]==[[8,3],[6,6],[8,3],[1,6],[8,3]],'wrong wait types')
    check(seq[0][2]==seq[-1][2]==main and seq[2][2]!=main,'inconsistent wait chain')
    return seq[2][2]


def stacks(text):
    result={}
    for s in text.splitlines():
        if s.isdigit():
            tid=int(s)
            check(tid not in result,'duplicate stack')
            result[tid]=[]
        else:
            m=re.fullmatch(r' ([A-Za-z0-9_]+) \+([0-9a-f]+)',s)
            check(m is not None,'invalid frame')
            if m[1]=='SkyrimSE':result[tid].append(int(m[2],16))
    return result


def plugin_rows(before,after):
    def rows(p):
        return [line for line in p.read_bytes().decode('utf-8-sig').splitlines()
                if line and not line.startswith('#')]
    expected=rows(before)
    check(expected and rows(after)==expected,'plugin records changed')
    return dict(rows=len(expected),starred=sum(x.startswith('*') for x in expected),
                before=checksum(before),mo=checksum(after))


def incident(d,game):
    late=d/'late'
    l,c,end=[load(d/name) for name in ('launch.json','connected.json','aborted.json')]
    m=load(late/'summary.json')
    pid=c['pid']
    start=fields(read(d/'SkyrimStartupPlacement.log'),'Schedule0')
    cpu=fields(read(d/'ActiveStartup.log'),'EarlySet1')
    main=start['main']
    check(m['pid']==end['pid']==cpu['pid']==start['pid']==pid and
          end['mo']==l['mo_pid'] and end['start']==c['started'],'identity')
    check(not cpu['active'] and not cpu['assigned'] and cpu['restored'] and not cpu['err'],'early CPU sets')
    check(not any((d/(name+'.json')).exists() for name in ('menu','session','result','save')),'unexpected result')
    check('Loading Menu is Closed' not in read(d/'zzzz_TypeMode.log') and
          'kInputLoaded' in read(d/'FasterCellLookup.log') and
          'kDataLoaded' not in read(d/'FasterCellLookup.log'),'last stage')
    check('Clear complete!' in read(d/'mo_interface.log') and not load(d/'arrival.json')['closed'],'cleanup')
    waits=[evidence(load(late/('wait'+k+'.json')),main) for k in ('','2','3')]
    worker=waits[0]
    check(len(set(waits))==1,'changing wait chain')
    stack=stacks(read(late/'diagnose.txt'))
    check(stack==stacks(read(late/'diagnose2.txt')) and
          stack[main] and stack[worker],'different stacks')
    check(checksum(game)==GAME_SHA,'image version')
    bounds=Functions(game)
    def locations(tid):
        addresses=stack[tid]
        return [dict(ret=hex(x),begin=hex(bounds.resolve(x-1))) for x in addresses]
    busy=Counter()
    display=Counter()
    with gzip.open(late/'game.tsv.gz','rt') as log:
        hdr=json.loads(next(log))
        check(hdr['pid']==pid and hdr['process'].lower()=='skyrimse.exe','CPU sample identity')
        for line in log:
            _,tid,frames=line.split('\t')
            tid=int(tid)
            names={hdr['modules'][int(x.split(':')[0])].lower() for x in frames.split()}
            busy[tid]+=1
            if 'ssedisplaytweaks.dll' in names:display[tid]+=1
    top,n=busy.most_common(1)[0]
    check(top not in (main,worker),'CPU activity vs waiters')
    plugins=plugin_rows(d.parent/'backup/plugins.txt',d/'mo2-generated-plugins.txt')
    check(plugins['before']==l['plugins'] and plugins['mo']==load(d/'control.json')['plugins.txt'],'list format')
    fmt=datetime.fromisoformat
    check(fmt(l['mo'])<fmt(c['started'])<fmt(m['start'])<fmt(m['end'])<fmt(end['close'])<fmt(end['time']),
          'time order')
    return dict(pid=pid,started=c['started'],ended=end['time'],main=main,worker=worker,chain_observations=len(waits),
                main_frames=locations(main),worker_frames=locations(worker),stack_observations=2,
                cpu_thread=top,profiled=n,with_display=display[top],early_mode=cpu['active'],
                stage='after input event before data event',logs=len(list(d.glob('*.log'))),
                list_verified=plugins,wait_after_close=round((fmt(end['time'])-fmt(end['close'])).total_seconds(),2))


def verify(t,out,exe):
    tags=['B'+str(i+1) for i in range(5)]
    out.mkdir(exist_ok=True,parents=True)
    lost=incident(t/'B6',exe)
    check(not any((t/x).exists() for x in ('B7','B8')),'unexpected further run')
    analyze(t,out,tags,'sets',inspect,['SkyrimStartupWait.dll','SkyrimStartupBulk.dll',*BUILDS],expected_modes=ORDER[:5])
    doc=load(out/'comparison.json')
    doc.pop('warm')
    old=load(ROOT/'verification/formPages/comparison.json')
    check(doc['plugins']=={**old['plugins'],**BUILDS} and doc['vfs']==old['vfs'],'build')
    check(load(t/'metadata/meta.json')==load(t/'metadata/meta-after.json'),'metadata')
    check(doc['restoration']['run_counter_delta']==6 and
          doc['restoration']['restored']['control']['plugins.txt']==lost['list_verified']['before'],'counter/list')
    check([r['mapper']['mode'] for r in doc['runs']]==['CACHE','CACHE','LOAD','LOAD','LOAD'],'phase order')
    doc.update(status='incomplete',excluded='B6',preparation=tags[:2],unrun=['B7','B8'],incident=lost)
    store(out/'comparison.json',doc)
    print(lost)


if __name__=='__main__':
    p=argparse.ArgumentParser()
    for k in ['trial','output','game']:p.add_argument(k,type=Path)
    args=p.parse_args()
    verify(args.trial,args.output,args.game)
