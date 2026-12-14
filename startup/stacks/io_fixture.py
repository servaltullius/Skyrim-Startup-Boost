"""Private workload to check which file operations a diagnostic tool can see."""
from pathlib import Path
import ctypes
import json
import os
import sys
import time


def test(d):
    root=d.resolve(strict=True)
    if root.parent.name!='study66' or (root/'fixture.json').exists():
        raise ValueError('Use a new scratch folder under study66')
    prefix=b'TEST-ONLY'*1024
    (root/'start.pid').write_text(str(os.getpid()),'ascii')
    stop=time.monotonic()+35
    while not (root/'go').exists():
        if time.monotonic()>stop:raise TimeoutError
        time.sleep(.05)
    file=root/'known-asset.bin'
    misses=reads=0
    with file.open('xb') as f:f.write(prefix)
    for i in range(80):
        with file.open('rb',buffering=0) as f:
            item=f.read(len(prefix))
            if item!=prefix:raise ValueError('bad bytes')
            reads+=len(item)
        try:
            with (root/('absent-%02d.esp'%i)).open('rb'):
                raise ValueError('unexpected input')
        except FileNotFoundError:
            misses+=1
    (root/'fixture.json').write_text(json.dumps(dict(pid=os.getpid(),tid=ctypes.windll.kernel32.GetCurrentThreadId(),
                                                    bytes=reads,missing=misses)))
    stop=time.monotonic()+40
    while not (root/'done').exists() and time.monotonic()<stop:
        time.sleep(.05)


if __name__=='__main__':test(Path(sys.argv[1]))
