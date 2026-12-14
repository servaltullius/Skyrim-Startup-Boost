"""Count font definitions and byte coverage in loose SWFs without exporting glyphs."""
import argparse
import hashlib
import json
from pathlib import Path
import struct
import zlib

MAX_IMAGE = 96 * 1024 ** 2


def check(ok, message):
    if not ok:
        raise ValueError(message)


def analyze(block):
    check(12 <= len(block) <= MAX_IMAGE, 'file length')
    magic, version, expected = struct.unpack_from('<3sBI', block)
    check(12 <= expected <= MAX_IMAGE and magic in (b'CWS',b'FWS'), 'unsupported format')
    if magic == b'CWS':
        decoder = zlib.decompressobj()
        raw = decoder.decompress(memoryview(block)[8:],expected)
        check(decoder.eof and not decoder.unused_data and not decoder.unconsumed_tail, 'stream boundary')
    else:
        raw = block[8:]
    check(len(raw)==expected-8, 'declaration')
    pos = (5 + 4*(raw[0]>>3)+7)//8 + 4
    fonts = []
    finished = False
    while pos < len(raw):
        check(pos + 2 <= len(raw), 'header')
        word, = struct.unpack_from('<H',raw,pos)
        pos += 2
        kind, size = word>>6, word & 63
        if size == 63:
            check(pos + 4 <= len(raw), 'length')
            size, = struct.unpack_from('<I',raw,pos)
            pos += 4
        check(pos + size <= len(raw), 'payload')
        if kind in (48,75):
            check(size >= 7, 'font length')
            skip = 5 + raw[pos+4]
            check(skip+2 <= size, 'font name')
            glyphs, = struct.unpack_from('<H',raw,pos+skip)
            fonts.append(dict(tag=kind, bytes=size, glyphs=glyphs))
        pos += size
        if kind == 0:
            check(size == 0 and pos == len(raw), 'end tag')
            finished = True
            break
    check(finished, 'incomplete')
    return dict(encoding=magic.decode(), version=version, source_bytes=len(block),
                uncompressed_bytes=expected, font_bytes=sum(row['bytes'] for row in fonts),
                definitions=len(fonts), glyph_entries=sum(row['glyphs'] for row in fonts),
                sha256=hashlib.sha256(block).hexdigest())


def inventory(paths):
    names = {p.name.casefold() for p in paths}
    check(len(names)==len(paths) and names, 'repeated provider')
    result = {}
    for p in paths:
        check(p.suffix.casefold()=='.swf' and p.is_file() and not p.is_symlink()
              and p.stat().st_size <= MAX_IMAGE, 'unsupported input')
        result[p.name] = analyze(p.read_bytes())
    keys = ('source_bytes','uncompressed_bytes','font_bytes','definitions','glyph_entries')
    return dict(files=result, totals={k:sum(v[k] for v in result.values()) for k in keys})


if __name__ == '__main__':
    args = argparse.ArgumentParser()
    args.add_argument('paths',type=Path,nargs='+')
    print(json.dumps(inventory(args.parse_args().paths),indent=2))
