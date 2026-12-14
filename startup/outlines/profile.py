"""Read local SWF tables into a process pipe. Save counts only, never a font."""
from pathlib import Path
from struct import unpack_from,pack
import argparse
import subprocess
import zlib
import json


def require(x):
    if not x:
        raise ValueError('unsupported SWF layout')


def glyphs(path):
    require(8 < path.stat().st_size < (128<<20))
    source=path.read_bytes()
    length=unpack_from('<I',source,4)[0]-8
    require(0<length<=128<<20)
    if source[:3]==b'CWS':
        decoder=zlib.decompressobj()
        body=decoder.decompress(source[8:],length+1)
        require(decoder.eof and not decoder.unused_data)
    else:
        require(source[:3]==b'FWS')
        body=source[8:]
    require(len(body)==length)
    pos=(5+(body[0]>>3)*4+7)//8+4
    while pos+2<=len(body):
        field=unpack_from('<H',body,pos)[0]
        pos+=2
        tag,n=field>>6,field&63
        if n==63:
            n=unpack_from('<I',body,pos)[0]
            pos+=4
        end=pos+n
        require(end<=len(body))
        if tag==0:return
        if tag in (48,75):
            require(n>=7)
            wide=bool(body[pos+2]&8)
            base=pos+5+body[pos+4]
            require(base+2<=end)
            count=unpack_from('<H',body,base)[0]
            base+=2
            if count:
                size=(count+1)*(4 if wide else 2)
                require(base+size<=end)
                table=unpack_from('<'+('I' if wide else 'H')*(count+1),body,base)
                for left,right in zip(table,table[1:]):
                    require(size<=left<=right<=end-base)
                    yield body[base+left:base+right]
        pos=end


def run(path,tool):
    with subprocess.Popen([str(tool.resolve(strict=True)),'--pipe'],stdin=subprocess.PIPE,stdout=subprocess.PIPE) as p:
        try:
            for raw in glyphs(path):
                p.stdin.write(pack('<I',len(raw))+raw)
            p.stdin.close()
            row=p.stdout.read(4096)
            require(p.wait()==0)
            return json.loads(row)
        finally:
            p.stdin.close()


if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('exe',type=Path)
    p.add_argument('inputs',type=Path,nargs='+')
    args=p.parse_args()
    print(json.dumps([run(path,args.exe) for path in args.inputs],indent=1))
