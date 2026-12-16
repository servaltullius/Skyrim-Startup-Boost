"""Check an isolated launcher's status and its changed SKSE files after restore."""

import json
from pathlib import Path
import sys


def check_exit(run: Path):
    logs = run / 'result' / 'logs'
    if not (logs / 'skse64.log').is_file():
        raise ValueError('Missing SKSE evidence')
    status = (run / 'status.txt').read_text(encoding='utf-8-sig').splitlines()
    faults = [p.name for p in logs.iterdir()
              if p.name.lower().startswith('crash-') and p.suffix.lower() in ('.log', '.dmp')]
    if faults:
        raise ValueError(f'New crash evidence: {sorted(faults)}')
    if not status or status[-1] != 'exit code=0':
        raise ValueError('Missing or nonzero exit code')
    before, after = (json.loads((run / name).read_bytes())
                     for name in ('before.json', 'restored.json'))
    if not before or before != after:
        raise ValueError('Restore mismatch')


if __name__ == '__main__':
    for name in sys.argv[1:]:
        check_exit(Path(name))
        print('Clean exit and restore:', Path(name).name)
