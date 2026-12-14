"""Read only the active loose-file metadata. This is a storage estimate, not an MO2 resolver."""
import argparse
from collections import Counter, defaultdict
from hashlib import sha256
import json
import os
from pathlib import Path
import shutil
import stat
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from startup.inflate.sizes import leaf, lines
from startup.bsaindex.census import resolve, require


def walk(base, skip_root=True):
    require(base == base.resolve(strict=True), 'linked provider')
    todo = [(base, '')]
    while todo:
        folder, prefix = todo.pop()
        with os.scandir(folder) as items:
            for item in items:
                k = item.name.casefold()
                if k.endswith('.mohidden') or not prefix and (k == 'meta.ini' or skip_root and k == 'root'):
                    continue
                info = item.stat(follow_symlinks=False)
                require(not item.is_symlink() and not getattr(info, 'st_file_attributes', 0)
                        & stat.FILE_ATTRIBUTE_REPARSE_POINT, 'linked item')
                if stat.S_ISDIR(info.st_mode):
                    todo.append((item.path, prefix + k + '/'))
                    continue
                require(stat.S_ISREG(info.st_mode), 'special file')
                yield prefix + k, info.st_size, info.st_mtime_ns


def estimate(roots, active):
    names = set()
    counts = Counter()
    groups = defaultdict(Counter)
    text = defaultdict(Counter)
    h = sha256()
    for n, base in enumerate(roots):
        counts['roots'] += 1
        for key, size, stamp in walk(base, 0 < n < len(roots) - 1):
            counts['examined'] += 1
            if key in names:
                counts['overrides'] += 1
                continue
            names.add(key)
            h.update(json.dumps([n, key, size, stamp], separators=(',',':')).encode('ascii'))
            h.update(b'\n')
            ext = key.rsplit('/', 1)[-1].rpartition('.')[2]
            if key in active:
                kind = 'active_bsa'
            elif ext in ('bsa', 'ba2'):
                kind = 'other_archive'
            elif ext in ('esp','esl','esm'):
                kind = 'plugins'
            elif ext in ('dds','nif','hkx','tri','fuz','xwm','wav','pex','swf','bik'):
                kind = ext
            elif ext in ('ini','toml','yaml','yml','xml','json','jsonc','txt','cfg','log'):
                kind = 'configuration_or_text'
                k = 'other'
                if '/' not in key:
                    for suffix, label in (('_distr.ini','spid'),('_kid.ini','kid'),('_swap.ini','bos'),
                                          ('_flm.ini','flm'),('_skypatcher.ini','skypatcher')):
                        if key.endswith(suffix):
                            k = label
                            break
                elif key.startswith('skse/plugins/skypatcher/') and ext == 'ini':
                    k = 'skypatcher'
                elif key.startswith('meshes/') and '/openanimationreplacer/' in key and ext == 'json':
                    k = 'oar'
                text[k].update(files=1, bytes=size)
            else:
                kind = 'other'
            groups[kind].update(files=1, bytes=size)
            counts.update(files=1, bytes=size)
            if n == 0:
                counts.update(overwrite_files=1, overwrite_bytes=size)
    counts['without_active_bsa'] = counts['bytes'] - groups['active_bsa']['bytes']
    require(counts['examined'] == counts['overrides'] + counts['files'] == counts['overrides'] + len(names),
            'accounting')
    require(groups['active_bsa']['files'] == len(active), 'unresolved active archive')
    return dict(counts=counts, groups=groups, possible_rules=text, traversal_digest=h.hexdigest())


def volume(path):
    import ctypes as c
    from ctypes.wintypes import DWORD
    drive = path.resolve(strict=True).anchor
    flags = DWORD()
    fs = c.create_unicode_buffer(64)
    kernel = c.WinDLL('kernel32', use_last_error=True)
    if not kernel.GetVolumeInformationW(drive, None, 0, None, None, c.byref(flags), fs, len(fs)):
        raise c.WinError(c.get_last_error())
    return dict(file_system=fs.value, flags=flags.value, block_reference_counting=bool(flags.value & 0x08000000),
                free=shutil.disk_usage(path).free)


def audit(root, profile):
    start = time.perf_counter()
    root = root.resolve(strict=True)
    pf = root/'profiles'/leaf(profile)
    active, _ = resolve(root, profile)
    a = [p.name.casefold() for p in active]
    source = [pf/x for x in ('plugins.txt','modlist.txt','loadorder.txt')]
    hashes = [sha256(p.read_bytes()).digest() for p in source]
    mods = [root/'mods'/leaf(n[1:]) for n in lines(pf/'modlist.txt') if n.startswith('+')]
    data = estimate([root/'overwrite', *mods, root/'Stock Game'/'Data'], set(a))
    require(hashes == [sha256(p.read_bytes()).digest() for p in source], 'profile changed')
    separators = sum(p.name.casefold().endswith('_separator') and not any(walk(p)) for p in mods)
    data.update(positive_lines=len(mods), empty_separators=separators, enabled_mods=len(mods)-separators,
                volume=volume(root), seconds=round(time.perf_counter()-start, 3))
    require(data['groups']['active_bsa']['bytes'] == sum(p.stat().st_size for p in active), 'archive size')
    return data


if __name__ == '__main__':
    arg = argparse.ArgumentParser()
    arg.add_argument('root', type=Path)
    arg.add_argument('profile')
    args = arg.parse_args()
    print(json.dumps(audit(args.root, args.profile), sort_keys=True, indent=2))
