"""Read-only Qt experiment. Use one fresh Python process per observation."""
from pathlib import Path
import argparse
import hashlib
import json
import time
import sys
from PyQt6.QtCore import QCoreApplication, QSettings, qVersion
from ReadAhead import ReadAhead, folders, FORMAT, candidate


def probe(root, workers, head_start=0.0):
    paths=[p for p in folders(root) if candidate(p)]
    started=time.perf_counter()
    reader=ReadAhead(root, workers).begin() if workers else None
    if head_start:
        time.sleep(head_start)
    baseline=time.perf_counter()
    digest=hashlib.sha256()
    loaded=errors=0
    for path in paths:
        q=QSettings(path,FORMAT)
        # No variant deserialization by Python and no settings writes.
        mask=sum(int(q.contains(k)) << i for i,k in enumerate(
            ('version','comments','modid','installationFile','gameName','newestVersion')))
        if q.status()!=QSettings.Status.NoError:errors+=1
        digest.update(bytes((mask,)))
        loaded+=1
        del q
    read=time.perf_counter()
    stats=reader.finish() if reader else []
    end=time.perf_counter()
    return dict(qt=qVersion(), count=loaded, errors=errors, workers=workers, digest=digest.hexdigest(),
                main=round(read-baseline,6), total=round(end-started,6), release=round(end-read,6), details=stats)


if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument("root",type=Path)
    p.add_argument("workers",type=int)
    p.add_argument("--head-start",type=float,default=0)
    a=p.parse_args()
    app=QCoreApplication([sys.argv[0]])
    print(json.dumps(probe(a.root,a.workers,a.head_start)))
