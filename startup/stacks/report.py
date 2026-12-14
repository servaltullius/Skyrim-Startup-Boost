"""Profile the two previous CPU traces. Inclusive counts may overlap.
No symbol downloads, process attachment or collection at report time.
"""
from pathlib import Path
from collections import Counter,defaultdict
from datetime import datetime
from bisect import bisect_right
from functools import lru_cache
from hashlib import sha256
import sys,os,gzip,json,struct,re,subprocess
import pefile
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'startup'))
from combo.compare import check,load,read
from combo.full import delivery
from records.verify import store

GAME='skyrimse.exe'
VFS='usvfs_x64.dll'
BASE=ROOT/'.local/nativeTrial'
OUT=ROOT/'verification/native'
ORIGINAL=ROOT/'.local/validated21/lib'/VFS
CALIB=ROOT/'.local/calibrate37/lib'/VFS
GAME_SHA='C434208894F07F604B852F29B8EDC3A58C4DE63DE783373733E72B2B73F33BE9'
def checksum(p):
    return sha256(p.read_bytes()).hexdigest().upper()

class Functions:
    def __init__(self,path):
        self.pe=pefile.PE(str(path),fast_load=True)
        pd=self.pe.OPTIONAL_HEADER.DATA_DIRECTORY[3]
        data=self.pe.get_data(pd.VirtualAddress,pd.Size)
        self.ranges={a:b for a,b,u in struct.iter_unpack('<III',data) if a<b}
        self.begins=sorted(self.ranges)

    @lru_cache(maxsize=200000)
    def resolve(self,addr):
        pos=bisect_right(self.begins,addr)-1
        if pos<0:return None
        a=self.begins[pos]
        return a if addr<self.ranges[a] else None

    def matches(self,other):
        check(self.ranges==other.ranges,'pdb calibration mismatch')
        return {a for a,b in self.ranges.items() if
                self.pe.get_data(a,b-a)==other.pe.get_data(a,b-a)}


def symbols(addrs):
    if not addrs:return {}
    lines=''.join(hex(a)+'\n' for a in addrs)
    llvm=Path(os.environ['ProgramFiles'])/'LLVM/bin/llvm-symbolizer.exe'
    names=subprocess.check_output([str(llvm),'--relative-address','--no-inlines',
        '--functions=short','--obj',str(CALIB)],input=lines.encode()).decode('utf8','replace')
    names=names.replace('\r','').strip().split('\n\n')
    check(len(names)==len(addrs),'unknown symbolizer response')
    return {f'0x{a:x}':v.splitlines()[0][:180] for a,v in zip(addrs,names)}


def summarize(folder,game,vfs):
    rec=load(folder/'result.json')
    s=load(folder/'session.json')
    pid=s['game_pid']
    a=load(folder/'arrival.json')
    check(pid==a['pid']==load(folder/'collector.json')['pid'],'wrong trace')
    check(s['usvfs_hash']==checksum(ORIGINAL),'wrong VFS')
    main=int(re.search(r'(?m)^\[.+?\]\s+\[\s*(\d+)\s*\].+SkyrimLoadTrace',read(folder/'SkyrimLoadTrace.log'))[1])
    loader=a['tid']
    check(main!=loader,'missing worker')
    dispatch=delivery(folder)
    counts=defaultdict(Counter)
    inc=defaultdict(Counter)
    top=defaultdict(Counter)
    funcs=defaultdict(Counter)
    own=defaultdict(Counter)
    with gzip.open(folder/'cost.tsv.gz','rt',encoding='utf8') as f:
        h=json.loads(next(f))
        check(h['pid']==pid and h['process'].lower()==GAME,'wrong process')
        start=datetime.fromisoformat(h['start']).timestamp()
        modules=[x.lower() for x in h['modules']]
        def stamp(k):
            return round((datetime.fromisoformat(rec['timestamps'][k]).timestamp()-start)*1e6)
        first=round((dispatch['rows'][0]['utc_ns']/1e9-start)*1e6)
        times=[0,stamp('input'),first,stamp('menu')]
        check(times==sorted(times),'missing timeline')
        phases=['init_tail','load','listeners']
        scope={}
        for i,stage in enumerate(phases):
            scope[stage]=round((times[i+1]-times[i])/1e6,6)
        for line in f:
            us,tid,row=line.split('\t')
            i=bisect_right(times,int(us))-1
            if not 0<=i<3:continue
            k=phases[i]+'_'+('main' if int(tid)==main else 'loader' if int(tid)==loader else 'other')
            frames=[e.split(':') for e in row.split()]
            names=[modules[int(m)] for m,r in frames]
            counts[k]['all']+=1
            counts[k]['depth3']+=len(frames)>2
            inc[k].update(set(names))
            top[k][names[0]]+=1
            for module,image in ((GAME,game),(VFS,vfs)):
                if module not in names:continue
                used=set()
                for j,name in enumerate(names):
                    if name!=module:continue
                    begin=image.resolve(int(frames[j][1],16)-int(j!=0))
                    if begin is None:continue
                    key=f'0x{begin:x}'
                    if not used:own[k,module][key]+=1
                    used.add(key)
                funcs[k,module].update(used)
    def most(c,n=20):
        return dict(c.most_common(n))
    results={}
    for k in sorted(counts):
        results[k]=dict(samples=dict(counts[k]),innermost=most(top[k]),
                        inclusive=most(inc[k]),functions={
            x:dict(inclusive=most(funcs[k,x],32),nearest=most(own[k,x],32)) for x in (GAME,VFS)})
    return dict(label=folder.name,elapsed=scope,raw_samples=h['samples'],ambiguous=h['ambiguous'],groups=results)


def report(binary):
    check(checksum(binary)==GAME_SHA,'uncalibrated Skyrim build')
    game=Functions(binary)
    vfs=Functions(ORIGINAL)
    allow=vfs.matches(Functions(CALIB))
    runs=[summarize(BASE/p,game,vfs) for p in ('B2','B3')]
    selected={int(k,16) for r in runs for g in r['groups'].values()
              for bucket in g['functions'][VFS].values() for k in bucket}
    mapped=symbols(sorted(allow & selected))
    data=dict(game=GAME_SHA,vfs=checksum(ORIGINAL),reference_build=checksum(CALIB),
              functions=len(vfs.begins),equivalent=len(allow),vfs_symbols=mapped,runs=runs)
    for r in runs:
        print(r['label'],r['elapsed'])
        for k in ('init_tail_main','load_loader','listeners_loader','load_main','listeners_main'):
            g=r['groups'][k]
            print(k,g['samples']['all'],list(g['innermost'].items())[:3],
                  g['inclusive'].get(VFS,0))
    store(OUT/'samples.json',data)


if __name__=='__main__':
    report(Path(sys.argv[1]))
