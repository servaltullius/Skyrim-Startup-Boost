"""Create a private tree-insertion workload. No game contents are read or copied."""
from pathlib import Path
from collections import Counter
import argparse
import hashlib
import json
import os
import stat

def snapshot(root, profile, output):
    if not profile or Path(profile).name != profile or profile in ('.','..'):
        raise ValueError('Expected MO2 profile name')
    mods = root / 'mods'
    modlist = root / 'profiles' / profile / 'modlist.txt'
    before = modlist.read_bytes()
    enabled = [line[1:] for line in before.decode('utf-8-sig').splitlines()
               if line.startswith('+') and not line.lower().endswith('_separator')]
    if any(Path(n).name != n or n in ('', '.', '..') for n in enabled):
        raise ValueError('Unexpected mod path')
    stats = Counter()
    digest = hashlib.sha256()
    dest = str(root / 'Stock Game' / 'data')
    def record(kind, relative, source):
        fields = [kind, dest + relative, str(source) + ('\\' if kind=='D' else '')]
        if any(any(ch in s for ch in '\n\t\r\0') for s in fields):
            raise ValueError('Invalid path')
        line = ('\t'.join(fields) + '\n').encode()
        fp.write(line)
        digest.update(line)
        stats[kind] += 1
    def scan(source, relative=''):
        record('D', relative, source)
        with os.scandir(source) as entries:
            for entry in entries:
                name = entry.name
                path = relative + '\\' + name
                if entry.is_symlink() or (hasattr(entry,'is_junction') and entry.is_junction()):
                    stats['skipped_links'] += 1
                elif entry.is_dir(follow_symlinks=False):
                    if name.casefold() != '.git':
                        scan(entry.path, path)
                elif not name.casefold().endswith('.mohidden'):
                    record('F', path, entry.path)
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open('xb') as fp:
        for name in list(reversed(enabled))+[None]:
            source = mods / name if name else root / 'overwrite'
            if not source.is_dir():
                stats['missing'] += 1
                continue
            if source.stat(follow_symlinks=False).st_file_attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT:
                stats['skipped_links'] += 1
                continue
            scan(source)
    if before != modlist.read_bytes():
        raise RuntimeError('modlist.txt changed during snapshot')
    return dict(profile=profile, modlist=hashlib.sha256(before).hexdigest(), enabled=len(enabled),
                entries=dict(stats), manifest=digest.hexdigest())

if __name__ == '__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('root', type=Path)
    parser.add_argument('profile')
    parser.add_argument('output', type=Path)
    args=parser.parse_args()
    print(json.dumps(snapshot(args.root.resolve(), args.profile, args.output), indent=2))
