"""Produce a scoped, read-only trial plugin and hash physical metadata inputs."""
from pathlib import Path
import sys
import argparse
import hashlib
import json
import os
import stat
HERE=Path(__file__).resolve().parent


def digest(data):
    return hashlib.sha256(data).hexdigest()


def metadata(root):
    h=hashlib.sha256()
    count=size=0
    excluded=stat.FILE_ATTRIBUTE_REPARSE_POINT | stat.FILE_ATTRIBUTE_OFFLINE
    with os.scandir(root/'mods') as it:
        dirs=sorted((e.name for e in it if e.is_dir(follow_symlinks=False)
                     and not e.stat(follow_symlinks=False).st_file_attributes & excluded))
    for name in dirs:
        path=root/'mods'/name/'meta.ini'
        try:
            st=path.stat(follow_symlinks=False)
        except FileNotFoundError:
            continue
        if st.st_file_attributes & excluded or not stat.S_ISREG(st.st_mode):
            continue
        body=path.read_bytes()
        if st.st_size!=len(body) or path.stat().st_mtime_ns!=st.st_mtime_ns:
            raise ValueError('changed while reading metadata')
        h.update(json.dumps([name,digest(body),len(body),st.st_mtime_ns]).encode('ascii'))
        count+=1
        size+=len(body)
    return dict(files=count,bytes=size,digest=h.hexdigest())


def render(root,target,count):
    config=dict(instance=str(root),state=str(target/'state'),workers=count)
    plugin=(HERE/'TrialPlugin.py').read_text('utf-8')
    if plugin.count('TRIAL = None')!=1 or type(count)!=int or not 1<=count<=4:
        raise ValueError('plugin template')
    body=((HERE/'ReadAhead.py').read_text('utf-8')+'\n\n'+plugin.replace('TRIAL = None','TRIAL = '+ascii(config)))
    compile(body,'StartupMetadata.py','exec')
    return body.encode('utf-8')


def main():
    p=argparse.ArgumentParser()
    p.add_argument('instance',type=Path)
    p.add_argument('trial',type=Path)
    p.add_argument('--workers',type=int,default=4)
    p.add_argument('--verify',action='store_true')
    a=p.parse_args()
    root=a.instance.resolve(strict=True)
    t=a.trial.resolve(strict=True)
    report=t/'meta.json'
    code=t/'StartupMetadata.py'
    if not (root/'ModOrganizer.ini').is_file() or not (t/'state').is_dir():
        raise ValueError('folders')
    source=render(root,t,a.workers)
    stamp=dict(script=digest(source),workers=a.workers,source=metadata(root))
    if a.verify:
        if stamp!=json.loads(report.read_text('utf-8')) or code.read_bytes()!=source:
            raise ValueError('unexpected change to trial script or metadata')
    else:
        with code.open('xb') as f:f.write(source)
        with report.open('x',encoding='utf-8') as f:json.dump(stamp,f,indent=2)
    print(json.dumps(stamp))


if __name__=='__main__':main()
