"""Validate the byte filter, audit and interleaved compressed-record runs."""
import hashlib
from pathlib import Path
import re
import sys
from statistics import mean
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'startup'))
from combo.compare import check,load,read
from catalog.verify_integrated import inspect as integrated
from records.verify import fields,store
from schedule.verify_placement import activity as placement
from ties.verify import analyze

ORDER=(1,2,0,3,3,0,0,3)


def hint(log):
    parts=re.findall(r'(?m)\] BlockBits1 (\d+) ([0-9a-f]+)\r?$',log)
    check([int(n) for n,x in parts]==list(range(128)) and all(len(x)==2048 for n,x in parts),'incomplete filter')
    data=bytes.fromhex(''.join(x for n,x in parts))
    check(len(data)==131072 and 0<sum(v.bit_count() for v in data)<1048576,'bad hints')
    return data


def check_trailers(x,w,proof,first):
    # Only an independently verified, *excluded* trailing-byte case is allowed.
    # An incomplete decode, output mismatch or an extra accepted candidate fails.
    check(proof is not None and first is not None and 0<w['bad']<=proof['trailed'] and
          proof['trailing_bytes']>=proof['trailed'] and proof['trailed_bytes']>0,
          'unexplained rejected deflate candidate')
    check(all(w[k]==proof[k] for k in ('files','bytes','unique','duplicate','in','out','candidates','bad')),
          'offline index differs')
    check(first['partial']==proof['trailed']==x['miss'] and not x['late'] and not x['other'] and
          first['eligible']==x['eligible']==x['candidates']+x['miss'] and
          first['bytes']==proof['trailed_bytes']+x['bytes'],'partial coverage changed')


def validate(x,w,mode,proof=None,first=None):
    check(x['mode']==mode and x['armed']==int(mode>0) and x['error']==0 and
          w['error']==0 and not x['mismatch'],'activation or drift')
    check(all(v>=0 for v in (*x.values(),*w.values())) and x['calls']>=x['eligible'] and
          x['eligible']==sum(x[k] for k in ('other','late','miss','candidates')),'read coverage')
    check(x['candidates']==x['checked']+x['reused'] and
          x['bytes']==x['compared']+x['delivered'] and
          x['partial']+x['changed']<=x['checked'],'accounting')
    if not mode:
        check(x['calls']==w['files']==0,'work while off')
        return
    check(x['checked']>0 and x['first_us']>0,'no checks')
    if mode==1:
        check(w['files']==x['reused']==0,'unexpected early use')
        return
    check(x['partial']==x['changed']==0 and w['files']>0 and w['us']>0 and w['unique']>0 and
          w['limited']==w['skipped']==0,'incomplete index or mismatch')
    if w['bad']:check_trailers(x,w,proof,first)
    check(w['candidates']==sum(w[k] for k in ('unique','duplicate','ignored','bad','limited')) and
          0<w['in']+w['out']<=w['slabs']<=768*2**20,'storage')
    if mode==2:
        check(x['reused']==0 and x['checked']==x['candidates'],'incomplete audit')
    else:
        n=x['candidates']
        samples=min(1024,n)+max(0,(n-1)//127-1023//127)
        check(x['reused']>0 and x['checked']==samples and x['copy_ns']>0,'replay coverage')


def lifecycle(x,e):
    n=x['candidates']
    expected=min(n,4)+max(0,(n-1)//4096)
    check(e['tests']==expected and all(e[k]==0 for k in ('failed','errors','pending','stale')),
          'unconsumed stream release or stale request')
    check(e['normal']+x['partial']==x['checked'] and e['unused']==x['reused'] and not x['changed'],
          'reader status or stream cleanup count')


def activity(d,mode):
    src=read(d/'SkyrimStartupBlocks.log')
    a=load(d/'arrival.json')
    start=fields(src,'BlockSetup1')
    x=fields(src,'BlockRead1')
    w=fields(src,'BlockWork1')
    e=fields(src,'BlockEnd1')
    check(not start['err'] and x['pid']==a['pid']==start['pid'] and
          x['armed']==start['armed'] and x['mode']==start['mode'],'identity')
    if mode:
        check(x['tid']==a['tid'] and x['main']!=x['tid'] and
              src.count('RecordReader1 head=a5a4af6ac27f6ba2 stream=d3e8f64f0b74a5fe')==1,'reader or build')
    if mode==1:hint(src)
    proof=first=None
    if mode>=2 and w['bad']:
        proof=load(d.parent/'trailers.json')
        base=read(d.parent/'B1'/'SkyrimStartupBlocks.log')
        first=fields(base,'BlockRead1')
        check(proof['filter_sha256']==hashlib.sha256(hint(base)).hexdigest()==
              hashlib.sha256((d.parent/'filter.bin').read_bytes()).hexdigest(),'different selection')
    validate(x,w,mode,proof,first)
    lifecycle(x,e)
    return dict(read=x,work=w,end=e,fast=int(mode==3))


def inspect(path,row):
    integrated(path,row)
    check(row['catalog']['mode']==(1 if path.name=='B1' else 2),'mode')
    row['placement']=placement(path)
    check(row['placement']['fast']==1,'placement disabled')
    mode=ORDER[int(path.name[1:])-1]
    result=activity(path,mode)
    row['blocks']=result
    x,w=result['read'],result['work']
    row['seconds'].update(index=w['us']/1e6,reader_first=x['first_us']/1e6,
            block_check=x['test_ns']/1e9,block_native=x['native_ns']/1e9,
            block_copy=x['copy_ns']/1e9,block_release=w['release_us']/1e6)


def verify(t,out):
    tags=[p.name for p in sorted(t.glob('B?')) if (p/'result.json').exists()]
    check(2<=len(tags)<=len(ORDER) and len(tags)%2==0 and tags==['B'+str(i+1) for i in range(len(tags))],'pairs')
    seq=ORDER[:len(tags)]
    out.mkdir(parents=True,exist_ok=True)
    bits=hint(read(t/'B1/SkyrimStartupBlocks.log'))
    check(bits==(t/'filter.bin').read_bytes()==(t/'held/SkyrimStartupBlocks.hint').read_bytes(),'changed filter')
    analyze(t,out,tags,'blocks',inspect,('SkyrimStartupWait.dll','SkyrimStartupBulk.dll',
                                         'SkyrimStartupPlacement.dll','SkyrimStartupBlocks.dll'),
            expected_modes=[int(k==3) for k in seq])
    obj=load(out/'comparison.json')
    obj.pop('warm',None)
    obj.update(preparation=tags[:2])
    runs=obj['runs']
    base=runs[1]['blocks']
    for r in runs[2:]:
        if not r['blocks']['fast']:continue
        for k in ['candidates','unique','duplicate','in','out','bytes','files']:
            check(r['blocks']['work'][k]==base['work'][k],'input changed')
        for k in ('candidates','bytes'):
            check(r['blocks']['read'][k]==base['read'][k],'consumed set')
    if len(tags)==8:
        check(runs[-1]['navigation']['indices']==[0,1,0] and runs[-1]['save']['frames']>200,'interaction check')
    store(out/'comparison.json',obj)
    if (t/'trailers.json').exists():store(out/'trailers.json',load(t/'trailers.json'))
    if len(tags)==2:return
    stats={'filter_sha256':hashlib.sha256(bits).hexdigest()}
    for k in ('mo_to_ready','mo_to_game','game_to_input','input_to_data','data_to_menu',
              'input_to_menu','dispatch_elapsed','dispatch_cpu','index','block_release'):
        a,b=([round(x['seconds'][k],6) for x in runs[2:] if x['blocks']['fast']==i] for i in (0,1))
        stats[k]=dict(base=a,reuse=b,mean_change=round(mean(b)-mean(a),6))
    store(out/'effect.json',stats)
    print(stats['mo_to_ready'],stats['input_to_menu'])


if __name__=='__main__':
    if len(sys.argv)==3:
        d=Path(sys.argv[1])
        mode=int(sys.argv[2])
        v=activity(d,mode)
        if mode==1:
            h=hint(read(d/'SkyrimStartupBlocks.log'))
            p=d.parent/'filter.bin'
            if not p.exists():
                with p.open('xb') as fp:fp.write(h)
            check(p.read_bytes()==h,'existing filter differs')
        print(v)
    else:
        name=sys.argv[1] if len(sys.argv)>1 else 'closeBlocksTrial'
        check(re.fullmatch(r'\w+Trial',name),'trial')
        verify(ROOT/'.local'/name,ROOT/'verification/inflate')
