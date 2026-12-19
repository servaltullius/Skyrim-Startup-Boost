"""Estimate data-page touches during rsm-bsa's TES4 archive enumeration, without reading payloads."""
import argparse
import hashlib
import json
import os
from pathlib import Path
from collections import Counter
import struct
import sys
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from startup.inflate.sizes import leaf, lines

HEADER = struct.Struct("<4s8I")
FILE = struct.Struct("<QII")
MAX_TABLE = 128 * 1024 * 1024


def require(ok, message):
    if not ok:
        raise ValueError(message)


def candidates(data, pf):
    settings = {}
    for name in ('skyrim.ini', 'skyrimcustom.ini', 'initweaks.ini'):
        src = pf / name
        if not src.exists():
            continue
        require(src.is_file() and not src.is_symlink(), 'settings type')
        section = ''
        for line in src.read_bytes().decode('utf-8-sig', errors='replace').splitlines():
            entry = line.strip()
            if entry.startswith('['):
                section = entry.casefold()
            k, sep, v = entry.partition('=')
            if section == '[archive]' and sep:
                settings[k.strip().lower()] = v.partition(';')[0]
    names = []
    for suffix in ('', '2'):
        value = settings.get('sresourcearchivelist' + suffix, '')
        names.extend(leaf(v.strip()) for v in value.split(',') if v.strip())
    names.append('Update.bsa')
    builtin = ['Skyrim.esm', 'Update.esm', 'Dawnguard.esm', 'HearthFires.esm', 'Dragonborn.esm']
    ccc = data.parent / 'Skyrim.ccc'
    if ccc.is_file():
        require(not ccc.is_symlink(), 'creation list type')
        builtin.extend(k for k in ccc.read_bytes().decode('cp1252').splitlines() if k and k[0] != '#')
    mods = [line[1:] for line in lines(pf / 'plugins.txt') if line.startswith('*')]
    for name in builtin + mods:
        stem = Path(leaf(name)).stem
        names.extend((stem + '.bsa', stem + ' - Textures.bsa'))
    require(all(x.casefold().endswith('.bsa') and '\ufffd' not in x for x in names), 'archive name')
    return list(dict.fromkeys(leaf(x).casefold() for x in names))


def resolve(root, profile):
    root = root.resolve(strict=True)
    pf = root / 'profiles' / leaf(profile)
    require(pf.resolve(strict=True) == pf, 'linked profile')
    data = root / 'Stock Game' / 'Data'
    order = candidates(data, pf)
    wanted = set(order)
    bases = [root / 'overwrite']
    bases.extend(root / 'mods' / leaf(line[1:]) for line in lines(pf / 'modlist.txt') if line.startswith('+'))
    bases.append(data)
    found = {}
    for base in bases:
        require(base.resolve(strict=True) == base, 'linked folder')
        with os.scandir(base) as it:
            for item in it:
                name = item.name.casefold()
                if not name.endswith('.bsa') or name in found:
                    continue
                require(item.is_file(follow_symlinks=False) and not item.is_symlink(), 'archive type')
                found[name] = Path(item.path)
    return [found[k] for k in order if k in found], len(found.keys() - wanted)


def read_exact(stream, n):
    require(0 <= n <= MAX_TABLE, 'table length')
    data = stream.read(n)
    require(len(data) == n, 'short read')
    return data


def census(stream, length, *, compressed_pages=None):
    header = read_exact(stream, HEADER.size)
    magic, ver, start, flags, nd, nf, ld, lf, _ = HEADER.unpack(header)
    require(magic == b'BSA\0' and ver in (103, 104, 105), 'format')
    require(start >= HEADER.size and not flags & 0x40, 'offset or xbox')
    ds = 24 if ver == 105 else 16
    folders = start + nd * ds
    files_end = folders + (ld + nd if flags & 1 else 0) + nf * FILE.size
    end = files_end + (lf if flags & 2 else 0)
    require(end <= min(length, MAX_TABLE), 'table exceeds bounds')
    table = header + read_exact(stream, end - HEADER.size)
    # rsm-bsa consumes one zero-terminated name per entry. A few tools
    # reserve a longer area than the actual string list.
    trailing_names = 0
    if flags & 2:
        terminators = table.count(b'\0', files_end)
        require(terminators >= nf, 'name count')
        trailing_names = int(terminators > nf or bool(lf and table[-1]))
    has_embedded = bool(ver > 103 and flags & 0x100)
    counts = Counter(archives=1, directories=nd, files=nf, bytes=length, table_bytes=end,
                     archives_with_trailing_name_bytes=trailing_names)
    # Conservative lower bound for embedded names. One length byte per record.
    # 4 KiB pages are per archive, excluding the pages already used by the table.
    groups = {'payload': set(), 'embedded': set(), 'compressed_only': set()}
    pos = folders
    seen = 0
    for i in range(nd):
        n = struct.unpack_from('<I', table, start + ds * i + 8)[0]
        if flags & 1:
            require(pos < files_end and table[pos], 'folder length')
            pos += 1 + table[pos]
            require(pos <= files_end and not table[pos - 1], 'folder name')
        require(pos + n * FILE.size <= files_end, 'folder range')
        for _ in range(n):
            _, encoded, offset = FILE.unpack_from(table, pos)
            pos += FILE.size
            seen += 1
            offset &= 0x7fffffff
            size = encoded & 0x3fffffff
            compressed = bool(encoded & 0x40000000) ^ bool(flags & 4)
            require(offset + size <= length and size >= 4 * compressed + has_embedded, 'payload bounds')
            if compressed:
                counts['compressed'] += 1
            if not (compressed or has_embedded):
                continue
            group = 'embedded' if has_embedded else 'compressed_only'
            counts[group] += 1
            for page in range(offset // 4096, 1 + (offset + (0 if has_embedded else 3)) // 4096):
                if page * 4096 >= end:
                    groups[group].add(page)
                    groups['payload'].add(page)
    require(pos == files_end and seen == nf, 'inconsistent counts')
    for k, pages in groups.items():
        counts[k + '_extra_pages'] = len(pages)
    counts['table_pages'] = (end + 4095) // 4096
    # Expose only fully validated, exact SSE offsets. Embedded names have
    # variable lengths, so the census can only give a lower bound for them.
    if (compressed_pages is not None and ver == 105 and start == HEADER.size
            and (flags & 3) == 3 and not flags & ~0xbf and not has_embedded):
        compressed_pages.update(groups['compressed_only'])
    return f'{ver}/0x{flags:04X}', counts, hashlib.sha256(table).digest()


def summary(archives, others):
    aggregate = Counter()
    flags = {}
    sig = hashlib.sha256()
    for index, archive in enumerate(archives):
        before = archive.stat()
        try:
            with archive.open('rb', buffering=0) as stream:
                key, values, digest = census(stream, before.st_size)
        except ValueError as e:
            raise ValueError(f'archive #{index} {e}') from e
        after = archive.stat()
        require((before.st_size, before.st_mtime_ns) == (after.st_size, after.st_mtime_ns), 'changed input')
        sig.update(digest)
        flags.setdefault(key, Counter()).update(values)
        aggregate.update(values)
    return dict(total=aggregate, by_format=flags, other_visible_archives=others, table_digest=sig.hexdigest())


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('root', type=Path)
    parser.add_argument('profile')
    args = parser.parse_args()
    print(json.dumps(summary(*resolve(args.root, args.profile)), indent=2, sort_keys=True))
