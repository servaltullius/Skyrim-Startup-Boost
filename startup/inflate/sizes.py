"""Read-only plug-in input estimates. Caller validates the MO2 count and bytes separately."""
from pathlib import Path
import os
import json
import struct
import sys
import time
from collections import Counter


def lines(path):
    if not path.is_file() or path.is_symlink():raise ValueError('profile file')
    return [k for k in path.read_text('utf-8-sig').splitlines() if k and not k.startswith('#')]


def leaf(name):
    if not name or Path(name).name!=name or '/' in name or '\\' in name or ':' in name or name in ('.','..'):
        raise ValueError('single file name required')
    return name


def files(root,profile):
    pf=root/'profiles'/leaf(profile)
    order=lines(pf/'loadorder.txt')
    wanted={leaf(line).casefold():i for i,line in enumerate(order)}
    if len(wanted)!=len(order):raise ValueError('ambiguous order')
    bases=[root/'overwrite']
    bases.extend(root/'mods'/leaf(line[1:]) for line in lines(pf/'modlist.txt') if line.startswith('+'))
    bases.append(root/'Stock Game'/'Data')
    found={}
    for base in bases:
        if base.resolve()!=base:raise ValueError('linked folder')
        with os.scandir(base) as it:
            for p in it:
                k=p.name.casefold()
                if k not in wanted or k in found:continue
                if not p.is_file(follow_symlinks=False) or p.is_symlink():raise ValueError('plugin type')
                found[k]=Path(p.path)
    if len(found)!=len(order):raise ValueError(('missing files',len(order),len(found)))
    return [found[k] for k in wanted]


def summarize(file):
    length=file.stat().st_size
    if not 42<=length<=512<<20:raise ValueError('size')
    b=file.read_bytes()
    if len(b)!=length or b[:4]!=b'TES4' or b[24:28]!=b'HEDR':raise ValueError('plugin')
    pos=0
    total=Counter()
    sizes=Counter()
    costs=Counter()
    while pos<len(b):
        label,n,flags=struct.unpack_from('<4sII',b,pos)
        if label==b'GRUP':
            if not 24<=n<=length-pos:raise ValueError('group length')
            pos+=24
            continue
        if pos+24+n>len(b):raise ValueError('record')
        total['records']+=1
        if flags&0x40000:
            want=struct.unpack_from('<I',b,pos+24)[0]
            if n<5 or want>128<<20:raise ValueError('compressed length')
            total.update(compressed=1,want=want,source=n-4)
            size=1<<(max(want,1)-1).bit_length()
            sizes[size]+=1
            costs[size]+=want
        pos+=24+n
    return total,sizes,costs


if __name__=='__main__':
    before=time.monotonic()
    seq=files(Path(sys.argv[1]).resolve(),sys.argv[2])
    listed=time.monotonic()
    count=Counter()
    sizes=Counter()
    costs=Counter()
    total=0
    for x in seq:
        total+=x.stat().st_size
        t,k,c=summarize(x)
        count.update(t)
        sizes.update(k)
        costs.update(c)
    print(json.dumps(dict(files=len(seq),bytes=total,counts=count,
        list_s=round(listed-before,3),scan_s=round(time.monotonic()-listed,3),
        distribution=[(k,sizes[k],costs[k]) for k in sorted(sizes)])))
