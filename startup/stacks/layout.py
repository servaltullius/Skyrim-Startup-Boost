"""Summarize separation of the two cooperating game plugins in an archived profiler run.
Retain no process addresses, other module identities, paths or samples.
"""
from pathlib import Path
import json,sys,re,shutil,subprocess, tempfile
from zipfile import ZipFile
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'startup'))
from stacks.extract import images_for,start_utc
from stacks.early import validate_launch
from combo.compare import check,read,load

NAMES=('skypatcher.dll','skyrimstartupforms.dll')

def classify(images):
    regions=[]
    for name in NAMES:
        regions.append({(lo,hi) for lo,hi,leaf in images if leaf.casefold()==name})
    check(all(len(s)==1 for s in regions),'need both verified images, each loaded once')
    (a,b),(c,d)=(next(iter(s)) for s in regions)
    check(0<a<b and 0<c<d and (b<=c or d<=a),'overlapping module information')
    threshold=2**31-1
    low=max(c-b+1,a-d+1)
    high=max(d-a-1,b-c-1)
    return dict(distance_mib=abs(a-c)//(1024*1024),
                category=('near' if high<=threshold else 'far' if low>threshold else 'boundary'))

def measure(folder):
    s=validate_launch(folder)
    pid=s['game_pid']
    raw=read(folder/'SkyrimStartupForms.log')
    matches=re.findall(r'\bSTARTUPLINK1 (\d+) (true|false) (\d+)',raw)
    fallback='StartupForms idle: no compatible SKSE storage.' in raw
    check(len(matches)==int(not fallback) and 'SkyrimStartupForms v0-1-2-0' in raw,'incompatible records')
    if not fallback:
        ident,local,size=matches[0]
        check(int(ident)==pid and int(size)==(0 if local=='true' else 14),'session')
    selected='inactive' if fallback else 'local' if local=='true' else 'optional'
    check((folder/'cpu.diagsession').is_file(),'trace')
    filt=re.compile(rb'SkyrimSE\.exe\s+\(\s*'+str(pid).encode()+rb'\s*\)',re.I)
    images=set()
    with tempfile.TemporaryDirectory() as tmp,ZipFile(folder/'cpu.diagsession') as z:
        entries=[r for r in z.infolist() if r.filename.lower().endswith('.etl')]
        check(len(entries)==1 and 0<entries[0].file_size<1<<30,'trace')
        path=Path(tmp)/'input.etl'
        with z.open(entries[0]) as src,path.open('xb') as out:shutil.copyfileobj(src,out,1024*1024)
        start_utc(path)
        with subprocess.Popen(['xperf','-i',str(path),'-a','dumper'],stdout=subprocess.PIPE,bufsize=524288) as p:
            for line in p.stdout:
                zline=line.lstrip()
                if not zline.startswith((b'I-Start,',b'I-DCStart,',b'I-End,',b'I-DCEnd,')):continue
                parts=zline.split(b',',3)
                if len(parts)<4 or not filt.fullmatch(parts[2].strip()):continue
                m=images_for(zline)
                if m[2].casefold() in NAMES:images.add(m)
            check(not p.wait(),'profiler conversion failed')
    observed=classify(images)
    check(not (observed['category']=='near' and selected!='local') and
          not (observed['category']=='far' and selected=='local'),'inconsistent result')
    return dict(run=folder.name,route=selected,**observed)

if __name__=='__main__':
    print(json.dumps([measure(Path(p)) for p in sys.argv[1:]],indent=2))
