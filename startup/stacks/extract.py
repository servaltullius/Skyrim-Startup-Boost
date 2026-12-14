"""Extract CPU samples only for the locally launched benchmark process.

Input is a VSDiagnostics CpuUsageBase session. Discard other PIDs immediately.
Retain only the benchmark's thread numbers and image-relative offsets. Unknown
or kernel addresses have no mapping and are omitted. No symbol server requests.
"""
from collections import defaultdict, Counter
from bisect import bisect_right
from datetime import datetime, timezone
from pathlib import Path, PureWindowsPath
from zipfile import ZipFile
from tempfile import TemporaryDirectory
import argparse, csv, gzip, json, re, shutil, subprocess

def load(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))

def start_utc(path):
    raw = subprocess.check_output(["xperf", "-i", str(path), "-a", "tracestats"])
    times = re.findall(rb"Start time \(UTC\)\s*:\s*([0-9/:.]+)",raw)
    lost = re.findall(rb"# Lost (?:Buffers|Events)\s*:\s*(\d+)",raw)
    if not times or not lost or any(int(n) for n in lost):
        raise ValueError('Missing trace time or lost events')
    return datetime.strptime(times[0][:26].decode(),"%Y/%m/%d:%H:%M:%S.%f").replace(tzinfo=timezone.utc)


def images_for(line):
    parts=next(csv.reader([line.decode("utf-8","replace")],skipinitialspace=True))
    leaf=PureWindowsPath(parts[8]).name
    if not leaf or len(leaf)>220 or '\n' in leaf or '\t' in leaf:
        raise ValueError('Unexpected image')
    return int(parts[3],16),int(parts[4],16),leaf


class Maps:
    def __init__(self,images):
        self.images=sorted(set(images))
        self.start=[im[0] for im in self.images]
        self.end=[im[1] for im in self.images]
        self.names=[im[2] for im in self.images]
        self.alias=set()
        for i in range(1,len(self.images)):
            if self.end[i-1]>self.start[i]:
                self.alias.update([i-1,i])

    def frame(self,addr):
        i=bisect_right(self.start,addr)-1
        if i<0 or addr>=self.end[i] or i in self.alias:
            return None
        return i,addr-self.start[i]


def collect(stream, pid, leaf, processors=None):
    # -stacktimeshifting emits the sampled profile followed by its stack.
    # A sample must match the exact PID, process name, time and thread.
    filt=re.compile(re.escape(leaf.encode('ascii'))+rb"\s+\(\s*"+str(int(pid)).encode()+rb"\s*\)",re.I)
    stacks=[]
    images=set()
    current=None
    for line in stream:
        s=line.lstrip()
        if s.startswith(b'Stack,'):
            if current is None:
                continue
            p=s.split(b',',5)
            if len(p)<6 or (p[1].strip(),p[2].strip())!=current:
                continue
            if len(rec[3])<72:
                rec[3].append(int(p[4],16))
            continue
        current=None
        if not s.startswith((b'SampledProfile,',b'I-DCStart,',b'I-Start,',b'I-DCEnd,',b'I-End,')):
            continue
        parts=s.split(b',',5)
        if len(parts)<6 or not filt.fullmatch(parts[2].strip()):
            continue
        if parts[0]!=b'SampledProfile':
            images.add(images_for(s))
            continue
        current=parts[1].strip(),parts[3].strip()
        rec=(int(current[0]),int(current[1]),int(parts[4],16),[])
        if processors is not None:
            cpu=int(parts[5].split(b',',1)[0])
            if not 0<=cpu<=65535:raise ValueError('Invalid CPU number')
            processors.append(cpu)
        stacks.append(rec)
    if not stacks or not images:
        raise ValueError('No samples for the selected application')
    return Maps(images),stacks


def write_trace(etl,pid,leaf,dest,*,split_cpu=False):
    processors=[] if split_cpu else None
    utc=start_utc(etl)
    with subprocess.Popen(['xperf','-i',str(etl),'-a','dumper','-stacktimeshifting'],
                          stdout=subprocess.PIPE,bufsize=1024*512) as proc:
        try:
            maps,samples=collect(proc.stdout,pid,leaf,processors)
        finally:
            proc.stdout.close()
        if proc.wait():
            raise ValueError('xperf failed')
    count=Counter()
    if leaf.lower() not in (x.lower() for x in maps.names):
        raise ValueError('Target image absent')
    with gzip.open(dest,mode='wt',compresslevel=2,encoding='utf8') as f:
        f.write(json.dumps(dict(start=utc.isoformat(),modules=maps.names,process=leaf,pid=pid,
                                 samples=len(samples),ambiguous=len(maps.alias)))+'\n')
        for index,(us,tid,pc,frames) in enumerate(samples):
            if frames:
                count['unwound']+=1
            trace=[]
            for addr in frames if frames else [pc]:
                item=maps.frame(addr)
                if item is not None:
                    trace.append('%d:%x'%item)
            if not trace:
                count['unknown']+=1
                continue
            if len(trace)>2:
                count['depth3']+=1
            count['written']+=1
            cpu_field=(str(processors[index])+'\t') if split_cpu else ''
            f.write(f'{us}\t{tid}\t'+cpu_field+' '.join(trace)+'\n')
    print(dict(samples=len(samples),images=len(maps.names),ambiguous=len(maps.alias),**count))


def session(folder):
    launch=load(folder/'session.json')
    mark=load(folder/'collector.json')
    if not (launch['game_pid']==mark['pid'] and launch['mo_pid']==mark['mo_pid'] and
            launch['game']==mark['stamp'] and (folder/'cpu.diagsession').stat().st_size==mark['bytes']):
        raise ValueError('CPU profile does not match benchmark')
    with TemporaryDirectory(dir=folder) as temp, ZipFile(folder/'cpu.diagsession') as archive:
        entries=[e for e in archive.infolist() if e.filename.endswith('/sc.user_aux.etl')]
        if len(entries)!=1 or not 0 < entries[0].file_size < (8<<30):
            raise ValueError('Missing or unexpected trace')
        etl=Path(temp)/'input.etl'
        with archive.open(entries[0]) as src,etl.open('xb') as dst:
            shutil.copyfileobj(src,dst,1024*1024)
        write_trace(etl,mark['pid'],'SkyrimSE.exe',folder/'cost.tsv.gz')


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('folder',type=Path)
    session(parser.parse_args().folder)
