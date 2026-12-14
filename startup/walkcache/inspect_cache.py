"""Read a fresh CRDW 1.1.5 cache locally. Only save counts and hashes."""
from pathlib import Path
import hashlib
import re
import struct
import sys

ENTRY=struct.Struct('<260s4xQ')
MAX_BYTES=1<<30
NAME=re.compile(r'data_([a-z0-9_-]+)_\.cache',re.I)


def inspect(file):
    match=NAME.fullmatch(file.name)
    if not match or file.is_symlink() or not file.is_file():raise ValueError('unexpected cache file')
    group=match[1].lower()
    prefix=('data\\'+group+'\\').encode('ascii')
    n=file.stat().st_size
    if n<ENTRY.size or n>MAX_BYTES or n%ENTRY.size:raise ValueError('truncated or empty cache')
    raw=hashlib.sha256()
    payload=hashlib.sha256()
    complete=0
    with file.open('rb') as f:
        while chunk:=f.read(ENTRY.size*4096):
            raw.update(chunk)
            for item,size in ENTRY.iter_unpack(chunk):
                path,zero,_=item.partition(b'\0')
                if not zero or not path.lower().startswith(prefix) or len(path)<=len(prefix):
                    raise ValueError('not a terminated file in the declared root')
                if any(c in path for c in (b'/',b':')) or any(part in (b'',b'.',b'..') for part in path.split(b'\\')):
                    raise ValueError('non-local cache entry')
                payload.update(path+b'\0'+size.to_bytes(8,'little'))
                complete+=1
    if complete*ENTRY.size!=n or file.stat().st_size!=n:raise ValueError('cache changed size')
    return dict(items=complete,sequence=payload.hexdigest(),file_sha256=raw.hexdigest())


def scan(folder):
    if not folder.is_dir() or folder.is_symlink():raise ValueError('bad directory')
    caches=sorted(folder.iterdir())
    d={f.name.lower():inspect(f) for f in caches}
    if len(d)!=len(caches) or not d:raise ValueError('cache count')
    return d


def equivalent(x,y):
    return bool(x) and set(x)==set(y) and all(
        (x[n]['items'],x[n]['sequence'])==(y[n]['items'],y[n]['sequence']) for n in x)


if __name__=='__main__':
    import json
    d=scan(Path(sys.argv[1]))
    print(json.dumps(d,ensure_ascii=True))
