"""Independently replay Bloom selection and classify records with trailing bytes.

The stored report is aggregate data. Never record source paths, payloads or
individual stream signatures. Does not write to the MO2 instance.
"""
from hashlib import sha256
import json
from pathlib import Path
import struct
import sys
import zlib
from collections import Counter
from sizes import files


def selected(bits,src,size):
    def word(pos):
        return struct.unpack_from('<I',src,pos)[0]
    k=(word(-4)<<32)^(size<<19)^len(src)^(word(2)<<17)
    m=(1<<64)-1
    k=(k^(k>>30))*0xbf58476d1ce4e5b9&m
    k=(k^(k>>27))*0x94d049bb133111eb&m
    k^=k>>31
    def test(x):
        i=x&1048575
        return (bits[i//8]>>(i%8))&1
    return bool(test(k) and test(k>>32))


def streams(raw):
    if raw[:4]!=b'TES4' or raw[24:28]!=b'HEDR':
        raise ValueError('plugin')
    i=0
    while i<len(raw):
        tag,n,flags=struct.unpack_from('<4sII',raw,i)
        if tag==b'GRUP':
            if n<24 or n>len(raw)-i:raise ValueError('group length')
            i+=24
            continue
        if n>len(raw)-i-24:raise ValueError('length')
        if flags&0x40000:
            if n<4:raise ValueError('size')
            size=struct.unpack_from('<I',raw,i+24)[0]
            if 8<=n-4<=4<<20 and 256<=size<=4<<20:
                yield raw[i+28:i+24+n],size
        i+=24+n


def inspect(paths,bits):
    if len(bits)!=131072:raise ValueError('filter')
    stats=Counter(dict.fromkeys(('files','bytes','eligible','candidates','unique','duplicate',
        'trailed','trailed_bytes','trailing_bytes','bad','in','out'),0))
    seen=set()
    for path in paths:
        raw=path.read_bytes()
        stats['files']+=1
        stats['bytes']+=len(raw)
        for src,size in streams(raw):
            hit=selected(bits,src,size)
            stats['eligible']+=1
            stats['candidates']+=hit
            decoder=zlib.decompressobj()
            data=decoder.decompress(src,size+1)
            if not decoder.eof or decoder.unconsumed_tail or len(data)!=size:
                raise ValueError('incomplete stream or length mismatch')
            if decoder.unused_data:
                stats['trailed']+=1
                stats['trailed_bytes']+=size
                stats['trailing_bytes']+=len(decoder.unused_data)
                stats['bad']+=hit
                continue
            if hit:
                key=sha256(src).digest(),size
                if key in seen:stats['duplicate']+=1
                else:
                    seen.add(key)
                    stats['unique']+=1
                    stats['in']+=len(src)
                    stats['out']+=size
    return dict(stats,filter_sha256=sha256(bits).hexdigest())


if __name__=='__main__':
    t=Path(sys.argv[3])
    stats=inspect(files(Path(sys.argv[1]).resolve(),sys.argv[2]),(t/'filter.bin').read_bytes())
    target=t/'trailers.json'
    if not target.exists():
        with target.open('x',encoding='utf8') as fp:
            json.dump(stats,fp,indent=2)
    if stats!=json.loads(target.read_text(encoding='utf8')):raise ValueError('changed data')
    print(stats)
