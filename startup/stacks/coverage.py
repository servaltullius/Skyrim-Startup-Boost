"""Quantify missing primary-thread frames, without attributing gaps to idle time."""
from collections import Counter,defaultdict
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile
import argparse,sys,shutil,subprocess
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'startup'))
from stacks.extract import start_utc,collect
from stacks.critical import check,clock,load,validate_launch,store,PHASES,frames
from stacks.common_ops import Resolver,classify

EARLY=PHASES[1:6]


def summarize(maps,samples,tid,base,bounds):
    check(len(bounds)==len(EARLY)+1 and all(a<b for a,b in zip(bounds,bounds[1:])),'time order')
    dist={p:Counter() for p in EARLY}
    for us,owner,pc,stack in samples:
        if owner!=tid:continue
        t=base+us/1e6
        if not bounds[0]<=t<bounds[-1]:continue
        name=next(k for k,end in zip(EARLY,bounds[1:]) if t<end)
        c=dist[name]
        c['samples']+=1
        c['walk']+=int(bool(stack))
        c['kernel_pc']+=int(pc>=2**63)
        c['kernel_no_walk']+=int(pc>=2**63 and not stack)
        c['mapped_pc']+=int(maps.frame(pc) is not None)
        saved=sum(maps.frame(a) is not None for a in (stack or [pc]))
        c['omitted']+=int(not saved)
        c['deep']+=int(saved>=3)
    return dist


def raw_trace(d,summary):
    session=validate_launch(d)
    meta=load(d/'collector.json')
    header=load(summary)
    pid=session['game_pid']
    check(pid==header['pid'],'wrong game')
    bounds=[clock(session['game'])]
    for key in EARLY:bounds.append(bounds[-1]+header['times'][key])
    with TemporaryDirectory(dir=d) as tmp,ZipFile(d/'cpu.diagsession') as z:
        entry,=[i for i in z.infolist() if i.filename.endswith('/sc.user_aux.etl')]
        check(0<entry.file_size<8<<30,'ETL size')
        file=Path(tmp)/'input.etl'
        with z.open(entry) as src,file.open('xb') as dst:shutil.copyfileobj(src,dst,1024*1024)
        base=start_utc(file).timestamp()
        with subprocess.Popen(['xperf','-i',str(file),'-a','dumper','-stacktimeshifting'],
                              stdout=subprocess.PIPE,bufsize=1024*512) as proc:
            try:maps,samples=collect(proc.stdout,pid,'SkyrimSE.exe')
            finally:proc.stdout.close()
            check(proc.wait()==0,'ETL reader')
        report=summarize(maps,samples,header['main'],base,bounds)
    for k,c in report.items():
        check(c['samples']-c['omitted']==header['sections'][k]['samples'],'different trace '+k)
    proof=meta.get('proof','devbench')
    check(proof in ('parent','launch_log','devbench'),'unknown proof')
    if proof!='devbench':
        check(meta.get('loader') and meta['loader'] not in (pid,session['mo_pid']) and
              clock(meta['added'])<=clock(meta['confirmed'])<=clock(meta['end']),'launch identity')
    return dict(proof=proof,
                attach_returned=round(clock(meta['added'])-bounds[0],6),sections=report)


def callers(d,summary,resolver):
    h=load(summary)
    begin=clock(load(d/'session.json')['game'])
    t=begin
    ends={}
    for k in EARLY:
        t+=h['times'][k]
        ends[k]=t
    samples=defaultdict(Counter)
    owners=defaultdict(Counter)
    for t,tid,b in frames(d,'game',h['pid'],begin,ends[EARLY[-1]]):
        if tid!=h['main']:continue
        phase=next(k for k,end in ends.items() if t<end)
        op,caller=classify(b,resolver.match)
        samples[phase][op]+=1
        owners[phase,op][caller]+=1
    return {k:{op:dict(count=n,owners=owners[k,op].most_common(10))
            for op,n in counts.most_common()} for k,counts in samples.items()}


def analyze(files,out):
    resolver=Resolver()
    data={}
    for folder,crit in files:
        key=folder.parent.name+'/'+folder.name
        check(key not in data,'duplicate')
        result=raw_trace(folder,crit)
        source=callers(folder,crit,resolver)
        for k,c in result['sections'].items():
            check(sum(x['count'] for x in source[k].values())==c['samples']-c['omitted'],'tag count')
        result['operations']=source
        print(key,result['proof'],result['attach_returned'],
              [(k,c['samples'],c['walk'],c['omitted']) for k,c in result['sections'].items()])
        data[key]=result
    store(out,dict(runs=data,runtime=resolver.manifest))


if __name__=='__main__':
    cli=argparse.ArgumentParser()
    cli.add_argument('--pair',nargs=2,action='append',required=True,type=Path)
    cli.add_argument('--out',required=True,type=Path)
    args=cli.parse_args()
    analyze(args.pair,args.out)
