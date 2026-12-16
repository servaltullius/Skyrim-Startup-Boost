"""Summarize every changed, created and removed file without publishing private paths."""
from collections import Counter
import json
from pathlib import Path
from startup.suite.compare_trials import load, require
from startup.usvfsOptional2a.compare import ORDER, restored
from startup.usvfsOptional2a.identity import sha


def audit(folder):
    checks = restored(folder)
    after = load(folder/'restored.json')
    observed = load(folder/'natural.json')
    require(not after['added'] and not after['changed'], 'Unrestored files')
    scopes = Counter()
    rows = []
    for path, (before, current) in sorted(observed['changed'].items()):
        require(len(before)==3, 'No backup for change')
        scope = path.split('/')[0]
        scopes[scope] += 1
        rows.append(dict(scope=scope,name=Path(path).name,path_sha256=sha(path.encode()),
                         before=before[:2],after=current,action='restored'))
    for path, current in sorted(observed['added'].items()):
        scope = path.split('/')[0]
        scopes[scope] += 1
        rows.append(dict(scope=scope,name=Path(path).name,path_sha256=sha(path.encode()),
                         before=None,after=current,action='archived and recycled'))
    require(len(rows)==sum(scopes.values()),'Incomplete audit')
    new = load(folder/'newlogs.json')
    require(len(new)==len(observed['added']) and all(Path(x['backup']).is_file() for x in new),
            'Missing new log archive')
    require(after['total']==observed['total']-len(new)+sum(x['after'] is None for x in rows),
            'Missing entries')
    return dict(verified=checks,total_files=after['total'],content_checked=after['protected'],
                natural_delta=scopes,files=rows,remaining=0,
                manifest_sha256=sha((folder/'before.gz').read_bytes()),
                observed_sha256=sha((folder/'natural.json').read_bytes()))


if __name__=='__main__':
    print(json.dumps({tag:audit(Path('.local/opt2a'+tag)) for tag in ('Smoke',*ORDER)},
                     indent=2,ensure_ascii=False))
